"""Evaluate shadow search generations against repeatable gold queries before release."""
from hashlib import sha256
import json

from domain import discovery, input as parse, notebooks, specimens
from runtime.errors import BusinessError


def get(conn,key):
    return parse.one(conn.execute("SELECT * FROM editions WHERE code=?",(key,)),"search edition")


def lexicon(note,physical,labels):
    index={word:1.15 for word in parse.terms(note["excerpt"])}
    index.update({word:1.35 for word in parse.terms(physical["material"])})
    index.update({word:1.75 for word in labels})
    index.update({word:1.9 for word in parse.terms(physical["label"])})
    index.update({word:2.4 for word in parse.terms(note["title"])})
    return sorted(index.items())


def stage(conn,body,_role):
    key=parse.code(body["code"],"edition")
    selected=body["entries"]
    if not isinstance(selected,list) or not 3<=len(selected)<=80:
        raise BusinessError("Stage requires between three and eighty approved entries",400)
    clean=[parse.whole(value,"entry ID",1,10**9) for value in selected]
    if len(set(clean))!=len(clean):
        raise BusinessError("Duplicate entry in edition declaration")
    old=conn.execute("SELECT code FROM editions WHERE state='active'").fetchone()
    conn.execute("INSERT INTO editions(code,state,previous) VALUES(?,'shadow',?)",(key,old["code"] if old else None))
    for identifier in sorted(clean):
        item=notebooks.row(conn,identifier)
        physical=specimens.get(conn,item["specimen"])
        if not notebooks.indexable(conn,item) or not specimens.allows(physical,False):
            raise BusinessError("Only currently approved notes on accessible specimens can be indexed")
        conn.execute("INSERT INTO edition_entries VALUES(?,?,?)",(key,item["id"],physical["revision"]))
        conn.executemany(
            "INSERT INTO edition_terms VALUES(?,?,?,?)",
            [(key,item["id"],term,weight) for term,weight in lexicon(item,physical,specimens.labels(conn,physical["serial"]))],
        )
    return get(conn,key)


def gold(conn,body,_role):
    identifier=parse.code(body["id"],"gold query")
    query=discovery.Query.read(body)
    specimen=specimens.get(conn,body["expected"])
    conn.execute("INSERT INTO gold_questions VALUES(?,?,?,?)",(identifier,query.text,query.contact,specimen["serial"]))
    return {"gold":identifier,"expected":specimen["serial"],"contact":query.contact}


def grade(conn,key):
    questions=conn.execute("SELECT * FROM gold_questions ORDER BY id").fetchall()
    if len(questions)<3:
        raise BusinessError("A shadow edition requires three or more labelled gold queries")
    details=[]
    for row in questions:
        query=discovery.Query.read({"query":row["query"],"contact":bool(row["contact"]),"limit":3})
        hits=[r["serial"] for r in discovery.rank(conn,key,query)]
        position=hits.index(row["expected"])+1 if row["expected"] in hits else None
        details.append((row["id"],position,hits))
    mrr=round(sum(1/rank for _,rank,_ in details if rank)/len(details),7)
    digest=sha256(json.dumps(details,separators=(",",":")).encode()).hexdigest()
    return mrr,digest,details


def evaluate(conn,body,_role):
    value=get(conn,body["edition"])
    if value["state"]!="shadow":
        raise BusinessError("Only a shadow edition can receive a fresh benchmark")
    key=value["code"]
    mrr,digest,details=grade(conn,key)
    conn.execute("DELETE FROM grade_details WHERE edition=?",(key,))
    conn.executemany("INSERT INTO grade_details VALUES(?,?,?,?)",
                     [(key,identifier,position,json.dumps(rows)) for identifier,position,rows in details])
    conn.execute("UPDATE editions SET mean_rr=?,benchmark_digest=? WHERE code=?",(mrr,digest,key))
    return report(conn,{"edition":key},_role)


def activate(conn,body,_role):
    built=get(conn,body["edition"])
    old=conn.execute("SELECT code,generation FROM editions WHERE state='active'").fetchone()
    if built["state"]!="shadow" or built["previous"]!=(old["code"] if old else None):
        raise BusinessError("Shadow edition no longer follows the current generation")
    if built["benchmark_digest"] is None or built["mean_rr"]<.75:
        raise BusinessError("Publication requires a passing shadow benchmark")
    mrr,digest,_=grade(conn,built["code"])
    if digest!=built["benchmark_digest"] or mrr!=built["mean_rr"]:
        raise BusinessError("Benchmark evidence has changed since grading")
    for row in conn.execute("SELECT * FROM edition_entries WHERE edition=?",(built["code"],)):
        note=notebooks.row(conn,row["entry"])
        physical=specimens.get(conn,note["specimen"])
        if physical["revision"]!=row["specimen_revision"] or not notebooks.indexable(conn,note):
            raise BusinessError("Source notes or conservation versions changed during release")
    if old:
        conn.execute("UPDATE editions SET state='obsolete' WHERE code=?",(old["code"],))
    conn.execute("UPDATE editions SET state='active',generation=? WHERE code=?",
                 (old["generation"]+1 if old else 1,built["code"]))
    return get(conn,built["code"])


def report(conn,body,_role):
    value=get(conn,body["edition"])
    rows=conn.execute("SELECT question,position,hitset FROM grade_details WHERE edition=? ORDER BY question",
                      (value["code"],)).fetchall()
    return {"edition":value,"benchmark":[{"question":row["question"],"position":row["position"],
                                          "hits":json.loads(row["hitset"])} for row in rows]}


def impacts(conn,body,_role):
    index=get(conn,body["edition"])
    membership=conn.execute("SELECT * FROM edition_entries WHERE edition=? ORDER BY entry",(index["code"],))
    changes=[]
    for slot in membership:
        item=notebooks.row(conn,slot["entry"])
        physical=specimens.get(conn,item["specimen"])
        reasons=[]
        if physical["revision"]!=slot["specimen_revision"]:
            reasons.append("conservation revision changed")
        if not specimens.allows(physical,False):
            reasons.append("specimen removed from display")
        if not notebooks.indexable(conn,item):
            reasons.append("source edition is no longer signed and current")
        if reasons:
            changes.append({"entry":item["id"],"serial":item["specimen"],"blocked_because":reasons})
    return {"edition":index["code"],"generation":index["generation"],"drifted":changes}
