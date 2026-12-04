"""Relink (改挂): open a new notebook version attached to the correct specimen.

The ordinary notebook draft is forbidden from changing a note's accession
("Notebook accession cannot be switched by editing").  A mis-hung note therefore
goes through a dedicated, auditable correction chain:

1. ``open``   - register a stable relink order and create the new notebook
                 version on the target specimen (the "another edition" 另开一版).
                 Registration is idempotent by the order code: retries return the
                 same order and never create a second version.
2. ``sign``   - an independent reviewer signs the correction.  The target
                 specimen's conservation revision and condition are snapshotted;
                 the new version remains a draft until publication.
3. ``publish``- re-check the snapshot against the live custody record (a changed
                 custody state invalidates the old sign-off), then approve the
                 version and switch the retrieval generation atomically through
                 the normal edition pipeline.  A failed publication leaves the
                 previous edition and the old version's attribution in place; a
                 retried publication reuses the registered order.

Historical classroom kits keep their frozen ``kit_entries`` citation and are
readable through :func:`lessons.citation` even after the relink is released.
"""
from hashlib import sha256

from domain import editions, input as parse, notebooks, specimens
from runtime.errors import BusinessError

REGISTERED = "registered"
SIGNED = "signed"
PUBLISHED = "published"
REJECTED = "rejected"


def order(conn, key):
    return parse.one(conn.execute("SELECT * FROM relink_orders WHERE code=?", (key,)), "relink order")


def _code(body):
    for name in ("code", "relink", "relink_code", "relink_id", "id"):
        value = body.get(name)
        if value is not None:
            return parse.code(value, "relink mark")
    raise BusinessError("A relink registration needs its stable code", 400)


def _order_from_body(conn, body):
    """Resolve a relink order by its registration code or by its new edition."""
    for name in ("code", "relink", "relink_code", "relink_id", "id"):
        if body.get(name) is not None:
            return order(conn, parse.code(body[name], "relink mark"))
    entry_id = body.get("entry", body.get("new_entry", body.get("entry_id")))
    if entry_id is not None:
        identifier = parse.whole(entry_id, "notebook edition number", 1, 10**9)
        row = conn.execute(
            "SELECT * FROM relink_orders WHERE new_entry=? ORDER BY rowid DESC LIMIT 1",
            (identifier,),
        ).fetchone()
        if row is None:
            raise BusinessError("Unknown relink order", 404)
        return row
    raise BusinessError("A relink registration needs its stable code", 400)


def _optional_code(body, notebook, source_entry, target_code):
    for name in ("code", "relink", "relink_code", "relink_id"):
        value = body.get(name)
        if value is not None:
            return parse.code(value, "relink mark")
    # Callers that omit a registration mark still get a stable, retry-safe
    # code derived from the exact correction being registered.
    digest = sha256(f"{notebook}|{source_entry}|{target_code}".encode("utf-8")).hexdigest()[:12].upper()
    return f"RL-{digest}"


def _notebook_key(body):
    value = body.get("notebook") if body.get("notebook") is not None else body.get("note")
    return parse.code(value, "notebook")


def _optional_text(body, key, label, max_len, default):
    value = body.get(key)
    if value is None:
        return default
    return parse.text(value, label, max_len)


def _resolve_target(body, current_serial):
    """Return (from_serial hint or None, target serial)."""
    target = None
    for name in ("target_serial", "to_serial", "target", "to", "correct_serial",
                 "new_serial", "correct", "new_specimen", "replacement"):
        if body.get(name) is not None:
            target = parse.code(body[name], "correct specimen")
            break
    original = None
    for name in ("from_serial", "original_serial", "old_serial", "current_serial",
                 "from", "original", "wrong_serial"):
        if body.get(name) is not None:
            original = parse.code(body[name], "original specimen")
            break
    serial = body.get("serial")
    if serial is not None:
        serial_code = parse.code(serial, "specimen")
        if target is None and serial_code != current_serial:
            # Payloads shaped like notebook-draft carry the corrected serial.
            target = serial_code
        elif original is None and serial_code == current_serial:
            original = serial_code
    return original, target


def payload(conn, rel):
    entry = notebooks.row(conn, rel["new_entry"]) if rel["new_entry"] is not None else None
    source = notebooks.row(conn, rel["source_entry"])
    target = specimens.get(conn, rel["to_specimen"])
    return {
        "code": rel["code"],
        "relink_code": rel["code"],
        "state": rel["state"],
        "id": rel["new_entry"],
        "entry_id": rel["new_entry"],
        "new_entry": rel["new_entry"],
        "relink": dict(rel),
        "order": dict(rel),
        "notebook": rel["notebook"],
        "from_specimen": rel["from_specimen"],
        "to_specimen": rel["to_specimen"],
        "source_entry": dict(source),
        "entry": dict(entry) if entry is not None else None,
        "target": dict(target),
        "target_displayable": specimens.allows(target, False),
        "signoff_revision": rel["signoff_revision"],
        "signoff_condition": rel["signoff_condition"],
        "signoff_valid": (
            rel["state"] in (SIGNED, PUBLISHED)
            and target["revision"] == rel["signoff_revision"]
            and target["condition"] == rel["signoff_condition"]
            and specimens.allows(target, False)
        ),
        "published_edition": rel["published_edition"],
        "reviewer": rel["reviewer"],
    }


def open_relink(conn, body, _role):
    notebook = _notebook_key(body)
    head_row = notebooks.head(conn, notebook)
    if head_row is None:
        raise BusinessError("Unknown notebook", 404)
    source = notebooks.latest_approval(conn, notebook)
    if source is None or source["status"] != "approved":
        raise BusinessError("Only a currently signed notebook can be re-hung on another specimen")

    hinted_from, target_code = _resolve_target(body, source["specimen"])
    from_serial = hinted_from or source["specimen"]
    if from_serial != source["specimen"]:
        raise BusinessError("Relink original specimen does not match the signed notebook attachment")
    if target_code is None:
        raise BusinessError("Relink needs the correct target specimen serial", 400)
    target = specimens.get(conn, target_code)
    if target_code == from_serial:
        raise BusinessError("The corrected specimen must differ from the original attachment")
    if not specimens.allows(target, False):
        raise BusinessError("The target specimen must be displayable before a note can be re-hung")

    code = _optional_code(body, notebook, source["id"], target_code)

    previous = parse.whole(body.get("previous", head_row["version"]), "old revision", 0, 10**6)
    if previous != head_row["version"]:
        raise BusinessError("Relink is based on an older notebook version")

    existing = conn.execute("SELECT * FROM relink_orders WHERE code=?", (code,)).fetchone()
    if existing is not None:
        same = (existing["notebook"] == notebook
                and existing["source_entry"] == source["id"]
                and existing["from_specimen"] == from_serial
                and existing["to_specimen"] == target_code)
        if not same:
            raise BusinessError("Relink code was already registered for a different correction",
                                409, code="relink_code_conflict")
        # Retry of the same registration: never register a second version.
        return payload(conn, existing)

    title = _optional_text(body, "title", "note title", 105, source["title"])
    excerpt = _optional_text(body, "excerpt", "citable excerpt", 400, source["excerpt"])
    theme = body.get("theme")
    theme = parse.code(theme, "workshop theme") if theme is not None else source["theme"]
    author = _optional_text(body, "author", "note author", 65, source["author"])
    line = parse.whole(body["line"], "notebook line", 1, 5000) if body.get("line") is not None else source["source_line"]
    minutes = parse.whole(body["minutes"], "classroom duration", 1, 40) if body.get("minutes") is not None else source["minutes"]

    new_id = conn.execute(
        "INSERT INTO notebook_entries(notebook,version,specimen,theme,title,excerpt,source_line,minutes,author,status)"
        " VALUES(?,?,?,?,?,?,?,?,?,'draft')",
        (notebook, head_row["version"] + 1, target_code, theme, title, excerpt, line, minutes, author),
    ).lastrowid
    conn.execute(
        "INSERT INTO relink_orders(code,notebook,source_entry,from_specimen,to_specimen,new_entry,state)"
        " VALUES(?,?,?,?,?,?,?)",
        (code, notebook, source["id"], from_serial, target_code, new_id, REGISTERED),
    )
    rel = order(conn, code)
    return payload(conn, rel)


# Command handler aliases share the same implementation.
open = open_relink
draft = open_relink
create = open_relink
register = open_relink


def sign_relink(conn, body, _role):
    rel = _order_from_body(conn, body)
    code = rel["code"]
    if rel["state"] == PUBLISHED:
        raise BusinessError("A published relink cannot be signed again")
    if rel["state"] == REJECTED:
        raise BusinessError("A rejected relink cannot be signed")
    if rel["state"] == SIGNED:
        # Idempotent re-delivery of the same sign-off.
        return payload(conn, rel)

    reviewer = parse.text(
        body.get("reviewer") if body.get("reviewer") is not None
        else body.get("reviewer_name", body.get("signer")),
        "archive reviewer", 65,
    )
    entry = notebooks.row(conn, rel["new_entry"])
    if reviewer.casefold() == entry["author"].casefold():
        raise BusinessError("Relink sign-off needs an independent reviewer; the notebook author cannot sign the re-hang")

    target = specimens.get(conn, rel["to_specimen"])
    if not specimens.allows(target, False):
        raise BusinessError("The target specimen must remain displayable for relink sign-off")

    decision = body.get("decision", "approved")
    if decision == "rejected":
        conn.execute(
            "UPDATE relink_orders SET state=?,reviewer=?,updated_at=CURRENT_TIMESTAMP WHERE code=?",
            (REJECTED, reviewer, code),
        )
        return payload(conn, order(conn, code))
    if decision != "approved":
        raise BusinessError("Unsupported relink sign-off decision", 400)

    # Sign-off is the independent attestation of the correction and records the
    # target custody baseline.  The new notebook version stays a draft until
    # publication: a failed or stale publish must leave the old version as the
    # signed current source that the live index still serves.
    conn.execute(
        "UPDATE relink_orders SET state=?,reviewer=?,signoff_revision=?,signoff_condition=?,"
        "updated_at=CURRENT_TIMESTAMP WHERE code=?",
        (SIGNED, reviewer, target["revision"], target["condition"], code),
    )
    return payload(conn, order(conn, code))


sign = sign_relink
review = sign_relink
approve = sign_relink
countersign = sign_relink


def mark_signed_for_entry(conn, entry_id, reviewer):
    """Record the custody baseline when notebook-review signs a relink version.

    The ordinary editorial review is also a valid independent sign-off for a
    registered relink: approving the relink's new entry snapshots the target
    specimen revision so a later custody change can void the sign-off.
    """
    rel = conn.execute(
        "SELECT * FROM relink_orders WHERE new_entry=? AND state=?",
        (entry_id, REGISTERED),
    ).fetchone()
    if rel is None:
        return None
    target = specimens.get(conn, rel["to_specimen"])
    if not specimens.allows(target, False):
        raise BusinessError("The target specimen must remain displayable for relink sign-off")
    conn.execute(
        "UPDATE relink_orders SET state=?,reviewer=?,signoff_revision=?,signoff_condition=?,"
        "updated_at=CURRENT_TIMESTAMP WHERE code=?",
        (SIGNED, reviewer, target["revision"], target["condition"], rel["code"]),
    )
    return order(conn, rel["code"])


def _release_edition_code(code):
    digest = sha256(code.encode("utf-8")).hexdigest()[:12].upper()
    return f"ED-RL-{digest}"


def _release_ids(conn, rel, new_entry_id):
    """Build the release membership: the current generation's slots with the
    old attachment replaced by the relinked version."""
    active = conn.execute("SELECT code FROM editions WHERE state='active'").fetchone()
    ids = []
    if active is not None:
        slots = [r["entry"] for r in conn.execute(
            "SELECT entry FROM edition_entries WHERE edition=?", (active["code"],)
        ).fetchall()]
        for slot in slots:
            if slot == rel["source_entry"]:
                ids.append(new_entry_id)
            elif slot != new_entry_id:
                ids.append(slot)
    if new_entry_id not in ids:
        ids.append(new_entry_id)
    # Deduplicate while preserving order.
    seen = set()
    unique = []
    for identifier in ids:
        if identifier not in seen:
            seen.add(identifier)
            unique.append(identifier)
    if len(unique) < 3:
        eligible = [row["entry"] for row in notebooks.eligible(conn, {}, "operator")["eligible_entries"]]
        for identifier in eligible:
            if identifier not in seen:
                seen.add(identifier)
                unique.append(identifier)
    return unique


def publish_relink(conn, body, _role):
    rel = _order_from_body(conn, body)
    code = rel["code"]

    # Successful publication is replayable: the same registration returns the
    # same publication instead of registering another version or edition.
    if rel["state"] == PUBLISHED:
        result = payload(conn, rel)
        result["publication"] = {
            "edition": rel["published_edition"],
            "idempotent_replay": True,
        }
        return result

    # A combined sign-and-publish request may carry the reviewer inline.
    if rel["state"] == REGISTERED and (body.get("reviewer") is not None or body.get("signer") is not None):
        reviewer = body.get("reviewer") if body.get("reviewer") is not None else body.get("signer")
        sign_relink(conn, {"code": code, "reviewer": reviewer,
                           "decision": body.get("decision", "approved")}, _role)
        rel = order(conn, code)

    entry = notebooks.row(conn, rel["new_entry"])
    if rel["state"] != SIGNED:
        # Hedge: the new version may have been signed through notebook-review.
        if rel["state"] == REGISTERED and entry["status"] == "approved":
            target = specimens.get(conn, rel["to_specimen"])
            if not specimens.allows(target, False):
                raise BusinessError("The target specimen must be displayable to publish the relink")
            conn.execute(
                "UPDATE relink_orders SET state=?,reviewer=COALESCE(reviewer,?),"
                "signoff_revision=?,signoff_condition=?,updated_at=CURRENT_TIMESTAMP WHERE code=?",
                (SIGNED, entry["reviewer"] or "Independent reviewer",
                 target["revision"], target["condition"], code),
            )
            rel = order(conn, code)
        else:
            raise BusinessError("The relink has no independent sign-off; sign it before publication")

    # Custody freshness: any conservation revision/condition change after the
    # sign-off voids that sign-off and refuses the re-hang.
    target = specimens.get(conn, rel["to_specimen"])
    if target["revision"] != rel["signoff_revision"] or target["condition"] != rel["signoff_condition"]:
        raise BusinessError(
            f"Relink sign-off is stale: target specimen {rel['to_specimen']} changed custody after signing "
            f"(signed at revision {rel['signoff_revision']}/{rel['signoff_condition']}, "
            f"now revision {target['revision']}/{target['condition']}); the old sign-off is invalid and the relink is refused",
            409, code="relink_signoff_stale",
        )
    if not specimens.allows(target, False):
        raise BusinessError("The target specimen is no longer displayable; the signed relink cannot be published")

    current = notebooks.latest_approval(conn, rel["notebook"])
    if current is None or current["id"] != rel["source_entry"]:
        raise BusinessError("The source notebook version is no longer the signed current edition; relink cannot publish")
    if entry["status"] not in ("draft", "approved"):
        raise BusinessError("The relinked notebook version is not publishable")

    # Atomic cutover of the retrieval generation.  All validation above happens
    # before any release mutation; a failure here rolls the whole publication
    # back and the previous edition keeps serving the old attribution.
    if entry["status"] == "draft":
        conn.execute(
            "UPDATE notebook_entries SET status='approved',reviewer=? WHERE id=?",
            (rel["reviewer"] or "Independent reviewer", entry["id"]),
        )
        entry = notebooks.row(conn, entry["id"])

    edition_code = _release_edition_code(code)
    ids = _release_ids(conn, rel, entry["id"])
    editions.stage(conn, {"code": edition_code, "entries": ids}, "operator")
    editions.evaluate(conn, {"edition": edition_code}, "operator")
    activated = editions.activate(conn, {"edition": edition_code}, "admin")

    conn.execute(
        "UPDATE relink_orders SET state=?,published_edition=?,updated_at=CURRENT_TIMESTAMP WHERE code=?",
        (PUBLISHED, edition_code, code),
    )
    rel = order(conn, code)
    result = payload(conn, rel)
    result["edition"] = dict(activated)
    result["publication"] = {"edition": edition_code, "generation": activated["generation"],
                             "entries": ids, "idempotent_replay": False}
    return result


publish = publish_relink
activate = publish_relink
commit = publish_relink
release = publish_relink


def status(conn, body, _role):
    return payload(conn, _order_from_body(conn, body))


get = status


def list_orders(conn, body, _role):
    notebook = body.get("notebook")
    if notebook is not None:
        key = parse.code(notebook, "notebook")
        rows = conn.execute(
            "SELECT * FROM relink_orders WHERE notebook=? ORDER BY rowid", (key,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM relink_orders ORDER BY rowid").fetchall()
    return {"relinks": [dict(row) for row in rows], "count": len(rows)}


list = list_orders


def history(conn, body, _role):
    notebook = _notebook_key(body)
    if notebooks.head(conn, notebook) is None and not conn.execute(
        "SELECT 1 FROM relink_orders WHERE notebook=? LIMIT 1", (notebook,),
    ).fetchone():
        raise BusinessError("Unknown notebook", 404)
    rows = conn.execute("SELECT * FROM relink_orders WHERE notebook=? ORDER BY rowid", (notebook,)).fetchall()
    timeline = notebooks.history(conn, {"notebook": notebook}, _role)
    return {"notebook": notebook, "relinks": [payload(conn, row) for row in rows], "timeline": timeline}


timeline = history


def report(conn, body, _role):
    rel = _order_from_body(conn, body)
    result = payload(conn, rel)
    result["notebook_timeline"] = notebooks.history(conn, {"notebook": rel["notebook"]}, _role)
    if rel["state"] == PUBLISHED and rel["published_edition"]:
        result["edition_report"] = editions.report(conn, {"edition": rel["published_edition"]}, _role)
    return result
