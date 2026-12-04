"""Track the physical accession, shared names, and current handling permission."""
from dataclasses import dataclass

from domain import input as parse
from runtime.errors import BusinessError

ACTIVE=("desktop","display")
TRANSITIONS={"desktop":{"display","isolated","retired"},"display":{"desktop","isolated","retired"},
             "isolated":{"desktop","display","retired"},"retired":set()}


@dataclass(frozen=True)
class Accession:
    serial:str
    label:str
    material:str
    provenance:str
    sponsor:str
    labels:tuple

    @classmethod
    def read(cls,body):
        included=body["labels"]
        if not isinstance(included,list) or not 1<=len(included)<=15:
            raise BusinessError("Accession requires one to fifteen alternate labels",400)
        spread={}
        for term in included:
            words=parse.terms(parse.text(term,"alternate label",55))
            if len(words)!=1:
                raise BusinessError("Alternate label occupies one index token",400)
            if words[0] in spread:
                raise BusinessError("Repeated normalized accession label")
            spread[words[0]]=term
        return cls(parse.code(body["serial"],"accession"),parse.text(body["label"],"physical label",80),
                   parse.text(body["material"],"material",35),parse.text(body["provenance"],"provenance",150),
                   parse.text(body["sponsor"],"collection steward",55),tuple(sorted(spread)))


def get(conn,key):
    return parse.one(conn.execute("SELECT * FROM specimens WHERE serial=?",(key,)),"physical accession")


def labels(conn,key):
    return tuple(r[0] for r in conn.execute("SELECT word FROM specimen_labels WHERE specimen=? ORDER BY word",(key,)))


def log(conn,serial,conservator,reason):
    reference=get(conn,serial)
    conn.execute(
        "INSERT INTO conservation_log(specimen,revision,verdict,conservator,reason) VALUES(?,?,?,?,?)",
        (serial,reference["revision"],reference["condition"],conservator,reason),
    )


def register(conn,body,_role):
    value=Accession.read(body)
    conn.execute("INSERT INTO specimens VALUES(?,?,?,?,?,'display',1)",
                 (value.serial,value.label,value.provenance,value.material,value.sponsor))
    conn.executemany("INSERT INTO specimen_labels VALUES(?,?)",[(value.serial,label) for label in value.labels])
    log(conn,value.serial,value.sponsor,"New objects receive display-only status")
    return describe(conn,{"serial":value.serial},"operator")


def rules(conn,body,_role):
    row=get(conn,body["serial"])
    state=body["condition"]
    version=parse.whole(body["revision"],"conservation revision",1,10**6)
    if row["revision"]!=version:
        raise BusinessError("Conservation revision changed")
    if state not in TRANSITIONS[row["condition"]]:
        raise BusinessError("Invalid physical access transition")
    inspector=parse.text(body["conservator"],"conservator",55)
    reason=parse.text(body["reason"],"condition report",160)
    if state=="desktop" and inspector.casefold()==row["sponsor"].casefold():
        raise BusinessError("Contact clearance needs an independent conservator")
    if row["condition"]=="isolated" and state=="desktop":
        raise BusinessError("An isolated object must return to display before touch clearance")
    if state=="desktop":
        validate_contact(conn,row,body.get("report"),inspector)
    conn.execute("UPDATE specimens SET condition=?,revision=revision+1 WHERE serial=?",(state,row["serial"]))
    log(conn,row["serial"],inspector,reason)
    return get(conn,row["serial"])


def allows(record,contact):
    return record["condition"]=="desktop" if contact else record["condition"] in ACTIVE


def describe(conn,body,_role):
    row=get(conn,body["serial"])
    return {"accession":row,"other_names":labels(conn,row["serial"]),
            "conservation":conn.execute(
                "SELECT revision,verdict,conservator,reason FROM conservation_log WHERE specimen=? ORDER BY revision",
                (row["serial"],),
            ).fetchall()}


def present(conn,body,_role):
    mode=parse.flag(body.get("contact",False))
    material=body.get("material")
    if material is not None:
        material=parse.text(material,"material",35)
    rows=conn.execute("SELECT serial,label,material,condition,revision FROM specimens "
                      "WHERE (? IS NULL OR material=?) ORDER BY serial",(material,material)).fetchall()
    return {"contact":mode,"accessions":[dict(r) for r in rows if allows(r,mode)]}


def handling_check(conn,body,_role):
    physical=get(conn,body["serial"])
    version=parse.whole(body["revision"],"physical revision",1,10**6)
    if version!=physical["revision"]:
        raise BusinessError("Inspection applies to an earlier conservation revision")
    if physical["condition"]=="retired":
        raise BusinessError("Retired accessions cannot regain handling testimony")
    ident=parse.code(body["report"],"physical check")
    burr=parse.whole(body["burr_um"],"burr height (micrometres)",0,5000)
    mounted=parse.flag(body["holder_secure"])
    inspector=parse.text(body["examiner"],"condition examiner",55)
    note=parse.text(body["note"],"inspection note",140)
    conn.execute("INSERT INTO handling_checks VALUES(?,?,?,?,?,?,?)",
                 (ident,physical["serial"],version,burr,mounted,inspector,note))
    return {"report":ident,"specimen":physical["serial"],"revision":version,
            "bench_contact_ok":bool(burr<=80 and mounted),"burr_um":burr}


def validate_contact(conn,physical,report,approver):
    if not isinstance(report,str):
        raise BusinessError("Touch clearance requires a matching physical inspection")
    source=parse.one(conn.execute("SELECT * FROM handling_checks WHERE code=?",(report,)),"physical check")
    if (source["specimen"],source["revision"]) != (physical["serial"],physical["revision"]):
        raise BusinessError("Physical inspection belongs to another accession or revision")
    if source["examiner"].casefold()==approver.casefold():
        raise BusinessError("Conservator must independently countersign the handling measurement")
    if source["burr_um"]>80 or not source["holder_secure"]:
        raise BusinessError("Physical reading exceeds safe classroom handling clearance")
