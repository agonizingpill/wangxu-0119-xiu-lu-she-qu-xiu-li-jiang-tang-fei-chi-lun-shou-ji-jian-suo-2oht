"""Acceptance coverage for the mis-hung notebook relink (改挂) workflow.

These tests replay the archive narrative: a notebook is attached to the wrong
gear, a new version is re-hung on the correct displayable specimen and signed
by an independent reviewer, publication is failure-safe and idempotent, search
moves to the new serial, a staged index cannot revert the attachment, a later
custody change voids the sign-off, and confirmed classrooms keep their frozen
citation.
"""
from domain import seed
from runtime.errors import BusinessError
from tests.workshop import WorkshopCase


class RelinkWorkflowTests(WorkshopCase):
    def relink_open(self, code="RL-1", notebook="NOTE-MILL", target="GEAR-FAN", **fields):
        body = {"code": code, "notebook": notebook, "target": target}
        body.update(fields)
        return self.call("relink-open", body)

    def relink_sign(self, code="RL-1", reviewer="Editorial office", op="relink-sign", **fields):
        body = {"code": code, "reviewer": reviewer}
        body.update(fields)
        return self.call(op, body, "admin")

    def relink_publish(self, code="RL-1", op="relink-publish", role="admin", key=None, **fields):
        body = {"code": code}
        body.update(fields)
        return self.call(op, body, role, key)

    def test_open_creates_new_version_on_target_and_requires_independent_signer(self):
        opened = self.relink_open(code="RL-OPEN")
        self.assertEqual(opened["state"], "registered")
        self.assertEqual((opened["from_specimen"], opened["to_specimen"]),
                         ("GEAR-MILL", "GEAR-FAN"))
        self.assertEqual(opened["entry"]["version"], 2)
        self.assertEqual(opened["entry"]["specimen"], "GEAR-FAN")
        self.assertEqual(opened["entry"]["status"], "draft")
        # The ordinary editorial review still forbids the author as signer.
        with self.assertRaisesRegex(BusinessError, "independent reviewer"):
            self.relink_sign("RL-OPEN", reviewer=opened["entry"]["author"])
        signed = self.relink_sign("RL-OPEN")
        self.assertEqual(signed["state"], "signed")
        self.assertEqual(signed["reviewer"], "Editorial office")
        self.assertEqual((signed["signoff_revision"], signed["signoff_condition"]),
                         (1, "display"))
        # Sign-off attests the correction; the version stays unpublished draft.
        self.assertEqual(signed["entry"]["status"], "draft")

    def test_target_must_be_displayable_at_open_and_at_signoff(self):
        self.preserve("retired", revision=1, serial="GEAR-SAW")
        with self.assertRaisesRegex(BusinessError, "displayable"):
            self.relink_open(code="RL-RETIRED", target="GEAR-SAW")

        self.relink_open(code="RL-ISOLATE", target="GEAR-FAN")
        self.preserve("isolated", revision=1, serial="GEAR-FAN")
        with self.assertRaisesRegex(BusinessError, "displayable"):
            self.relink_sign("RL-ISOLATE")

    def test_failed_publication_keeps_old_attribution_and_retries_without_duplicate(self):
        opened = self.relink_open(code="RL-DUP")
        new_entry = opened["entry"]["id"]

        # Publishing without sign-off fails; the live index still serves v1.
        with self.assertRaisesRegex(BusinessError, "sign-off"):
            self.relink_publish("RL-DUP")
        old = self.query("GEAR-MILL")
        self.assertEqual([(m["notebook"], m["version"], m["line"]) for m in old["matches"]],
                         [("NOTE-MILL", 1, 7)])
        self.assertNotIn("NOTE-MILL", [m["notebook"] for m in self.query("GEAR-FAN")["matches"]])

        # Retrying the same registration body returns the same order/version.
        again = self.relink_open(code="RL-DUP")
        self.assertEqual(again["entry"]["id"], new_entry)
        self.assertEqual(self.call("relink-list")["count"], 1)

        self.relink_sign("RL-DUP")
        published = self.relink_publish("RL-DUP")
        self.assertEqual(published["state"], "published")
        edition_code = published["publication"]["edition"]

        # A repeated publish is a replay: no second version, no second release.
        replay = self.relink_publish("RL-DUP")
        self.assertTrue(replay["publication"]["idempotent_replay"])
        self.assertEqual(replay["published_edition"], edition_code)
        timeline = self.call("notebook-timeline", {"notebook": "NOTE-MILL"})["timeline"]
        self.assertEqual([(r["version"], r["status"]) for r in timeline],
                         [(1, "approved"), (2, "approved")])
        self.assertEqual([r["code"] for r in self.call("relink-list")["relinks"]], ["RL-DUP"])

        # Dispatch-level idempotency key replay likewise returns one outcome.
        self.relink_open(code="RL-KEY", notebook="NOTE-FAN", target="GEAR-MILL")
        self.relink_sign("RL-KEY", reviewer="Key Reviewer")
        first = self.relink_publish("RL-KEY", key="pub-key-1")
        second = self.relink_publish("RL-KEY", key="pub-key-1")
        self.assertEqual(first["publication"]["edition"], second["publication"]["edition"])

    def test_publish_cutover_moves_search_from_old_serial_to_correct_serial(self):
        self.relink_open(code="RL-MOVE")
        self.relink_sign("RL-MOVE")
        result = self.relink_publish("RL-MOVE")
        self.assertEqual(result["edition"]["state"], "active")
        self.assertEqual(self.call("edition-report", {"edition": "ED-FIRST"})["edition"]["state"],
                         "obsolete")

        old_search = self.query("GEAR-MILL")
        self.assertEqual(old_search["matches"], [])
        new_search = self.query("GEAR-FAN")
        mine = [m for m in new_search["matches"] if m["notebook"] == "NOTE-MILL"]
        self.assertEqual(len(mine), 1)
        hit = mine[0]
        self.assertEqual((hit["serial"], hit["version"], hit["line"]),
                         ("GEAR-FAN", 2, 7))
        self.assertIn("ash profile card", hit["excerpt"])
        # The released generation is the relink publication edition.
        self.assertEqual(self.query("GEAR-FAN")["edition"], result["publication"]["edition"])

    def test_pending_shadow_index_cannot_rehang_note_to_original_specimen(self):
        # A staged (pending-release) index still carries the old entry/attachment.
        pending = self.draft_edition(code="ED-PENDING")
        self.assertEqual(pending["state"], "shadow")
        self.relink_open(code="RL-GUARD")
        self.relink_sign("RL-GUARD")
        self.relink_publish("RL-GUARD")

        # The stale pending generation cannot be activated to restore the hang.
        with self.assertRaises(BusinessError):
            self.call("edition-activate", {"edition": "ED-PENDING"}, "admin")
        pending_after = self.call("edition-report", {"edition": "ED-PENDING"})["edition"]
        self.assertEqual(pending_after["state"], "shadow")

        self.assertEqual(self.query("GEAR-MILL")["matches"], [])
        moved = [m for m in self.query("GEAR-FAN")["matches"] if m["notebook"] == "NOTE-MILL"]
        self.assertEqual((moved[0]["serial"], moved[0]["version"]), ("GEAR-FAN", 2))

    def test_custody_change_after_signoff_voids_signoff_and_refuses_relink(self):
        self.relink_open(code="RL-STALE", target="GEAR-FAN")
        signed = self.relink_sign("RL-STALE")
        self.assertEqual(signed["signoff_revision"], 1)

        # Target custody moves after the independent sign-off.
        self.preserve("isolated", revision=1, serial="GEAR-FAN",
                      conservator="Bench Steward", reason="Burr found after sign-off")

        with self.assertRaisesRegex(BusinessError, "stale|sign-off|revision"):
            self.relink_publish("RL-STALE")

        status = self.call("relink-status", {"code": "RL-STALE"})
        self.assertEqual(status["state"], "signed")
        self.assertFalse(status["signoff_valid"])
        # The old sign-off can never be reused once the baseline drifted.
        with self.assertRaisesRegex(BusinessError, "stale|sign-off|revision"):
            self.relink_publish("RL-STALE")

        # Old attribution remains live because the correction never published.
        old = self.query("GEAR-MILL")
        self.assertEqual([(m["notebook"], m["version"], m["line"]) for m in old["matches"]],
                         [("NOTE-MILL", 1, 7)])
        timeline = self.call("notebook-timeline", {"notebook": "NOTE-MILL"})["timeline"]
        self.assertEqual([(r["version"], r["status"]) for r in timeline],
                         [(1, "approved"), (2, "draft")])

    def test_relink_to_newly_registered_displayable_specimen_is_searchable(self):
        correct = self.call("accession", {**seed.read("specimens")[0],
                                          "serial": "GEAR-CORRECT",
                                          "labels": ["correct", "mount"]})
        self.assertEqual(correct["accession"]["condition"], "display")
        self.relink_open(code="RL-NEW", target="GEAR-CORRECT")
        self.relink_sign("RL-NEW", reviewer="Fresh Reviewer")
        published = self.relink_publish("RL-NEW")
        self.assertEqual(published["state"], "published")
        hit = self.query("GEAR-CORRECT")["matches"][0]
        self.assertEqual((hit["notebook"], hit["serial"], hit["version"]),
                         ("NOTE-MILL", "GEAR-CORRECT", 2))
        self.assertEqual(self.query("GEAR-MILL")["matches"], [])

    def test_confirmed_classroom_still_reads_cited_specimen_and_original_text(self):
        found = self.query("GEAR-MILL")
        cited_entry = found["matches"][0]["entry"]
        kit = self.make_kit(found, code="KIT-HIST", entries=[cited_entry])
        self.assertEqual(kit["kit"]["state"], "assembled")
        confirmed = self.call("kit-confirm",
                              {"kit": "KIT-HIST", "teacher": "Song Local", "witness": "WIT-HIST"},
                              "operator")
        self.assertEqual(confirmed["kit"]["state"], "used")

        # The relink is released afterwards and moves the live search generation.
        self.relink_open(code="RL-CLASS")
        self.relink_sign("RL-CLASS", reviewer="Classroom Reviewer")
        self.relink_publish("RL-CLASS")

        record = self.call("kit-record", {"kit": "KIT-HIST"})
        self.assertEqual(record["kit"]["code"], "KIT-HIST")
        self.assertEqual(len(record["citations"]), 1)
        citation = record["citations"][0]
        self.assertEqual(citation["serial"], "GEAR-MILL")
        self.assertEqual(citation["specimen_label"], "Mill spur gear")
        self.assertEqual((citation["notebook"], citation["version"], citation["line"]),
                         ("NOTE-MILL", 1, 7))
        self.assertIn("An ash profile card", citation["excerpt"])
        self.assertEqual(citation["cited_revision"], 2)
        self.assertEqual(citation["cited_condition"], "desktop")
        self.assertEqual(citation["recorded_rank"], 1)
        self.assertEqual(citation["search_edition"], "ED-FIRST")

        # Inspection of the confirmed kit reports the live drift but still
        # carries the frozen citation block.
        inspected = self.call("kit-inspect", {"kit": "KIT-HIST"})
        self.assertIn("blocked", inspected["evidence"][0])
        self.assertEqual(inspected["citations"][0]["serial"], "GEAR-MILL")
        self.assertIn("ash profile card", inspected["citations"][0]["excerpt"])
        # Observations attached to the confirmed class remain available.
        self.call("kit-observe", {"kit": "KIT-HIST", "entry": cited_entry,
                                  "reaction": "clear", "note": "Learners traced the tooth"})
        log = self.call("kit-observations", {"kit": "KIT-HIST"})
        self.assertEqual(log["observations"][0]["reaction"], "clear")

    def test_alias_command_names_and_notebook_draft_shaped_payload(self):
        opened = self.call("notebook-relink", {
            "relink": "RL-ALIAS", "notebook": "NOTE-MILL", "serial": "GEAR-FAN",
            "title": "Hobbing on a watermill spur, corrected mount",
            "excerpt": "The same profile card citation now hangs on the fan spur rack.",
            "line": 9, "minutes": 8, "author": "Ming Field", "previous": 1,
        }, "operator")
        self.assertEqual(opened["code"], "RL-ALIAS")
        self.assertEqual(opened["id"], opened["entry"]["id"])
        self.assertEqual(opened["entry"]["specimen"], "GEAR-FAN")
        self.assertEqual(opened["entry"]["source_line"], 9)
        signed = self.call("notebook-relink-review",
                           {"code": "RL-ALIAS", "reviewer": "Alias Reviewer"}, "admin")
        self.assertEqual(signed["state"], "signed")
        published = self.call("relink-activate", {"code": "RL-ALIAS"}, "admin")
        self.assertEqual(published["state"], "published")
        moved = [m for m in self.query("GEAR-FAN")["matches"] if m["notebook"] == "NOTE-MILL"]
        self.assertEqual((moved[0]["version"], moved[0]["line"]), (2, 9))

    def test_registration_code_is_optional_and_retry_stays_one_registration(self):
        opened = self.call("notebook-relink",
                           {"notebook": "NOTE-MILL", "target": "GEAR-FAN"}, "operator")
        code = opened["code"]
        self.assertTrue(code.startswith("RL-"))
        self.assertEqual(opened["id"], opened["entry"]["id"])
        # Same correction re-registered without a mark resolves to the same order.
        retry = self.call("relink-open", {"notebook": "NOTE-MILL", "target": "GEAR-FAN"})
        self.assertEqual(retry["code"], code)
        self.assertEqual(retry["entry"]["id"], opened["entry"]["id"])
        self.assertEqual(self.call("relink-list")["count"], 1)
        self.relink_sign(code, reviewer="Generated Code Reviewer")
        published = self.relink_publish(code)
        self.assertEqual(published["state"], "published")

    def test_relink_can_be_addressed_by_new_entry_id(self):
        opened = self.relink_open(code="RL-BYENTRY", target="GEAR-FAN")
        entry_id = opened["entry"]["id"]
        signed = self.call("relink-sign", {"entry": entry_id, "reviewer_name": "Entry Reviewer"}, "admin")
        self.assertEqual(signed["state"], "signed")
        status = self.call("relink-status", {"new_entry": entry_id})
        self.assertEqual(status["code"], "RL-BYENTRY")
        published = self.call("relink-publish", {"entry": entry_id}, "admin")
        self.assertEqual(published["state"], "published")
        self.assertEqual(self.query("GEAR-FAN")["matches"][1]["notebook"], "NOTE-MILL")

    def test_existing_notebook_review_acts_as_independent_relink_signoff(self):
        opened = self.relink_open(code="RL-REVIEW", target="GEAR-FAN")
        # The workshop's ordinary independent review approves the new version;
        # the relink ledger inherits the target custody baseline.
        signed_entry = self.review(opened["entry"]["id"], reviewer="Editorial office")
        self.assertEqual(signed_entry["status"], "approved")
        status = self.call("relink-status", {"code": "RL-REVIEW"})
        self.assertEqual(status["state"], "signed")
        self.assertEqual((status["signoff_revision"], status["signoff_condition"]), (1, "display"))

        self.preserve("isolated", revision=1, serial="GEAR-FAN",
                      conservator="Bench Steward", reason="Drift after editorial sign-off")
        with self.assertRaisesRegex(BusinessError, "stale|sign-off|revision"):
            self.relink_publish("RL-REVIEW")
        # The refused publication leaves the current retrieval generation intact.
        self.assertEqual(self.query("GEAR-MILL")["edition"], "ED-FIRST")
        self.assertEqual(self.call("relink-status", {"code": "RL-REVIEW"})["state"], "signed")

