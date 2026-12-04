"""Assemble evidence for a lesson and revalidate it before physical use."""
from domain import discovery, input as parse, notebooks, specimens
from runtime.errors import BusinessError


def kit(conn,key):
    return parse.one(conn.execute("SELECT * FROM lesson_kits WHERE code=?",(key,)),"teaching kit")


def search(conn,key):
    return parse.one(conn.execute("SELECT * FROM searches WHERE id=?",(key,)),"discovery receipt")


def current_entry(conn,search_id,entry,contact):
    record=search(conn,search_id)
    active=discovery.current(conn)
    if record["edition"]!=active["code"] or (contact and not record["contact"]):
        raise BusinessError("Teaching proof needs the currently released search and required handling mode")
    selected=conn.execute("SELECT * FROM search_hits WHERE search=? AND entry=?",(search_id,entry)).fetchone()
    if not selected:
        raise BusinessError("Notebook evidence was absent from this discovery receipt")
    note=notebooks.row(conn,entry)
    physical=specimens.get(conn,note["specimen"])
    if physical["revision"]!=selected["specimen_revision"] or not specimens.allows(physical,contact):
        raise BusinessError("Physical handling or conservation revision changed")
    if not notebooks.indexable(conn,note):
        raise BusinessError("Notebook excerpt was superseded or withdrawn")
    return note,physical


def assemble(conn,body,_role):
    code=parse.code(body["kit"],"teaching kit")
    receipt=parse.whole(body["search"],"discovery receipt",1,10**9)
    room=parse.text(body["room"],"classroom",80)
    audience=parse.text(body["audience"],"intended learners",80)
    mode=body["mode"]
    if mode not in ("view","touch"):
        raise BusinessError("Unknown classroom handling mode",400)
    limit=parse.whole(body["minutes"],"lesson time",1,100)
    fields=body["entries"]
    if not isinstance(fields,list) or not 1<=len(fields)<=6:
        raise BusinessError("Select one to six notebook entries for a kit",400)
    ids=[parse.whole(value,"notebook edition number",1,10**9) for value in fields]
    if len(set(ids))!=len(ids):
        raise BusinessError("Duplicate evidence in teaching kit")
    combined=[current_entry(conn,receipt,item,mode=="touch") for item in ids]
    if len({item["serial"] for _,item in combined})!=len(ids):
        raise BusinessError("Only one excerpt per physical specimen can be used in a classroom kit")
    if sum(row["minutes"] for row,_ in combined)>limit:
        raise BusinessError("Notebook activities exceed the lesson time")
    conn.execute("INSERT INTO lesson_kits VALUES(?,?,?,?,?,?,'assembled',NULL,NULL)",
                 (code,receipt,room,audience,mode,limit))
    conn.executemany("INSERT INTO kit_entries VALUES(?,?,?)",
                     [(code,row["id"],specimen["revision"]) for row,specimen in combined])
    return inspect(conn,{"kit":code},_role)


def entries(conn,identifier):
    return conn.execute("SELECT * FROM kit_entries WHERE kit=? ORDER BY entry",(identifier,)).fetchall()


def inspect(conn,body,_role):
    current=kit(conn,body["kit"])
    evidence=[]
    for item in entries(conn,current["code"]):
        try:
            note,physical=current_entry(conn,current["search"],item["entry"],current["mode"]=="touch")
        except BusinessError as error:
            evidence.append({"entry":item["entry"],"blocked":str(error)})
        else:
            evidence.append({"entry":note["id"],"serial":physical["serial"],"notebook":note["notebook"],
                             "version":note["version"],"line":note["source_line"],"excerpt":note["excerpt"]})
    return {"kit":current,"evidence":evidence}


def close(conn,body,_role):
    record=kit(conn,body["kit"])
    if record["state"]!="assembled":
        raise BusinessError("Only assembled kits can be confirmed in a classroom")
    ready=inspect(conn,body,_role)
    if any("blocked" in item for item in ready["evidence"]):
        raise BusinessError("Teaching kit includes invalidated research evidence")
    teacher=parse.text(body["teacher"],"teacher",60)
    signature=parse.code(body["witness"],"classroom witness")
    conn.execute("UPDATE lesson_kits SET state='used',teacher=?,witness=? WHERE code=?",
                 (teacher,signature,record["code"]))
    return inspect(conn,body,_role)


def cancel(conn,body,_role):
    record=kit(conn,body["kit"])
    if record["state"]!="assembled":
        raise BusinessError("Used teaching evidence cannot be cancelled")
    conn.execute("UPDATE lesson_kits SET state='cancelled' WHERE code=?",(record["code"],))
    conn.execute("INSERT INTO teaching_observations(kit,entry,reaction,note) "
                 "SELECT kit,entry,'skipped',? FROM kit_entries WHERE kit=?",
                 (parse.text(body["reason"],"cancellation record",140),record["code"]))
    return kit(conn,record["code"])


def observe(conn,body,_role):
    record=kit(conn,body["kit"])
    if record["state"]!="used":
        raise BusinessError("Observations require classroom confirmation")
    entry=parse.whole(body["entry"],"entry",1,10**9)
    reaction=body["reaction"]
    if reaction not in ("clear","confusing","skipped"):
        raise BusinessError("Unknown workshop reaction",400)
    if entry not in {value["entry"] for value in entries(conn,record["code"])}:
        raise BusinessError("Observation is not part of the confirmed kit")
    conn.execute("INSERT INTO teaching_observations VALUES(?,?,?,?)",
                 (record["code"],entry,reaction,parse.text(body["note"],"workshop note",140)))
    return observation_log(conn,{"kit":record["code"]},_role)


def observation_log(conn,body,_role):
    record=kit(conn,body["kit"])
    return {"kit":record["code"],"state":record["state"],"observations":conn.execute(
        "SELECT entry,reaction,note FROM teaching_observations WHERE kit=? ORDER BY entry",(record["code"],),
    ).fetchall()}
