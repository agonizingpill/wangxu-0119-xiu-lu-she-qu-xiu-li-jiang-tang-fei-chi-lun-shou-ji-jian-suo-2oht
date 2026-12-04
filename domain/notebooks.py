"""Record witnessed notebook edits and trace immutable citeable versions."""
from domain import input as parse, specimens
from runtime.errors import BusinessError


def row(conn,key):
    return parse.one(conn.execute("SELECT * FROM notebook_entries WHERE id=?",(key,)),"notebook edition")


def head(conn,key):
    return conn.execute(
        "SELECT * FROM notebook_entries WHERE notebook=? ORDER BY version DESC LIMIT 1",(key,),
    ).fetchone()


def latest_approval(conn,notebook):
    return conn.execute(
        "SELECT * FROM notebook_entries WHERE notebook=? AND status IN('approved','withdrawn') "
        "ORDER BY version DESC LIMIT 1",(notebook,),
    ).fetchone()


def draft(conn,body,_role):
    key=parse.code(body["notebook"],"notebook")
    serial=parse.code(body["serial"],"specimen")
    evidence=specimens.get(conn,serial)
    if evidence["condition"]=="retired":
        raise BusinessError("A retired accession cannot receive a new teaching note")
    current=head(conn,key)
    old=parse.whole(body.get("previous",0),"old revision",0,10**6)
    if old!=(current["version"] if current else 0):
        raise BusinessError("Notebook draft is based on an older version")
    if current and current["specimen"]!=serial:
        raise BusinessError("Notebook accession cannot be switched by editing")
    title=parse.text(body["title"],"note title",105)
    excerpt=parse.text(body["excerpt"],"citable excerpt",400)
    theme=parse.code(body["theme"],"workshop theme")
    minutes=parse.whole(body["minutes"],"classroom duration",1,40)
    line=parse.whole(body["line"],"notebook line",1,5000)
    author=parse.text(body["author"],"note author",65)
    if current and (title,excerpt,line,theme,minutes)==(
        current["title"],current["excerpt"],current["source_line"],current["theme"],current["minutes"],
    ):
        raise BusinessError("An unchanged note cannot be opened as a new edition")
    number=conn.execute(
        "INSERT INTO notebook_entries(notebook,version,specimen,theme,title,excerpt,source_line,minutes,author,status)"
        " VALUES(?,?,?,?,?,?,?,?,?,'draft')",(key,old+1,serial,theme,title,excerpt,line,minutes,author),
    ).lastrowid
    return row(conn,number)


def review(conn,body,_role):
    entry=row(conn,parse.whole(body["entry"],"notebook edition number",1,10**9))
    code=body["decision"]
    reviewer=parse.text(body["reviewer"],"archive reviewer",65)
    if reviewer.casefold()==entry["author"].casefold():
        raise BusinessError("Notebook author cannot serve as independent reviewer")
    if (entry["status"],code) not in {("draft","approved"),("approved","withdrawn")}:
        raise BusinessError("Unsupported notebook editorial state")
    if code=="approved" and head(conn,entry["notebook"])["id"]!=entry["id"]:
        raise BusinessError("Only the last submitted revision may gain approval")
    if code=="approved" and specimens.get(conn,entry["specimen"])["condition"]=="retired":
        raise BusinessError("Retired specimens cannot supply new approved excerpts")
    conn.execute("UPDATE notebook_entries SET status=?,reviewer=? WHERE id=?",(code,reviewer,entry["id"]))
    if code=="approved":
        # A relink's new version is signed through the same independent review;
        # stamp the target custody baseline so later drift voids the sign-off.
        from domain import relink
        relink.mark_signed_for_entry(conn, entry["id"], reviewer)
    return row(conn,entry["id"])


def indexable(conn,item):
    current=latest_approval(conn,item["notebook"])
    return item["status"]=="approved" and current is not None and current["id"]==item["id"]


def history(conn,body,_role):
    key=parse.code(body["notebook"],"notebook")
    if head(conn,key) is None:
        raise BusinessError("Unknown notebook",404)
    records=conn.execute(
        "SELECT id,version,specimen,theme,status,source_line,author,reviewer FROM notebook_entries "
        "WHERE notebook=? ORDER BY version",(key,),
    ).fetchall()
    active=latest_approval(conn,key)
    return {"notebook":key,"timeline":records,
            "eligible_edition":active["id"] if active and active["status"]=="approved" else None}


def eligible(conn,_body,_role):
    codes=conn.execute("SELECT DISTINCT notebook FROM notebook_entries ORDER BY notebook").fetchall()
    entries=[]
    for code in codes:
        row=latest_approval(conn,code["notebook"])
        if row and indexable(conn,row) and specimens.allows(specimens.get(conn,row["specimen"]),False):
            entries.append({"entry":row["id"],"notebook":row["notebook"],"specimen":row["specimen"],
                            "theme":row["theme"],"line":row["source_line"],"version":row["version"]})
    return {"eligible_entries":entries}


def compare(conn,body,_role):
    from difflib import SequenceMatcher

    old=row(conn,parse.whole(body["old"],"prior entry",1,10**9))
    new=row(conn,parse.whole(body["new"],"new entry",1,10**9))
    if old["notebook"]!=new["notebook"] or old["version"]>=new["version"]:
        raise BusinessError("Revision comparison requires one notebook in chronological order")
    before,after=old["excerpt"].split(),new["excerpt"].split()
    findings=[]
    for tag,a,b,c,d in SequenceMatcher(a=before,b=after,autojunk=False).get_opcodes():
        if tag!="equal":
            findings.append({"operation":tag,"old_word_start":a+1,"new_word_start":c+1,
                             "earlier":" ".join(before[a:b]),"revised":" ".join(after[c:d])})
    metadata={}
    for name in ("title","theme","source_line","minutes"):
        if old[name]!=new[name]:
            metadata[name]={"prior":old[name],"current":new[name]}
    return {"notebook":new["notebook"],"from_version":old["version"],"to_version":new["version"],
            "published_line":new["source_line"] if indexable(conn,new) else None,
            "changes":findings,"citation_metadata":metadata}


def sources_of_specimen(conn,body,_role):
    physical=specimens.get(conn,body["serial"])
    names=conn.execute("SELECT DISTINCT notebook FROM notebook_entries WHERE specimen=? ORDER BY notebook",
                       (physical["serial"],)).fetchall()
    return {"serial":physical["serial"],"conservation_revision":physical["revision"],"notes":[
        {"notebook":record["notebook"],"history":history(conn,{"notebook":record["notebook"]},_role)}
        for record in names
    ]}
