"""Load a workshop's study collection and replay two possible handling modes."""
import json
from pathlib import Path

from domain import discovery, editions, lessons, notebooks, relink, specimens
from runtime.errors import BusinessError

HERE=Path(__file__).resolve().parents[1]/"fixtures"


def read(name):
    return json.loads((HERE/(name+".json")).read_text(encoding="utf-8"))


def seed(conn):
    objects,records,queries=read("specimens"),read("notebooks"),read("queries")
    for req in objects:
        if not conn.execute("SELECT 1 FROM specimens WHERE serial=?",(req["serial"],)).fetchone():
            specimens.register(conn,req,"operator")
            if req["serial"] in ("GEAR-MILL","GEAR-TOY"):
                report="CHK-"+req["serial"]
                specimens.handling_check(conn, {"serial":req["serial"],"revision":1,"burr_um":46,
                                                  "holder_secure":True,"examiner":"Lin Gauge",
                                                  "report":report,"note":"Holder firm; longest edge checked"},"operator")
                specimens.rules(conn,{"serial":req["serial"],"revision":1,"condition":"desktop","report":report,
                                      "conservator":"Cao Safety","reason":"Blunt study teeth approved"},"admin")
    for req in records:
        if notebooks.head(conn,req["notebook"]) is None:
            item=notebooks.draft(conn,req,"operator")
            notebooks.review(conn,{"entry":item["id"],"decision":"approved","reviewer":"Catalog reviewer"},"admin")
    for req in queries:
        if not conn.execute("SELECT 1 FROM gold_questions WHERE id=?",(req["id"],)).fetchone():
            editions.gold(conn,req,"admin")
    if not conn.execute("SELECT 1 FROM editions").fetchone():
        ids=[row["entry"] for row in notebooks.eligible(conn,{},"operator")["eligible_entries"]]
        editions.stage(conn,{"code":"ED-FIRST","entries":ids},"operator")
        editions.evaluate(conn,{"edition":"ED-FIRST"},"operator")
        editions.activate(conn,{"edition":"ED-FIRST"},"admin")
    return {"specimens":len(objects),"notebooks":len(records),"gold_queries":len(queries)}


def demo(conn):
    selection=discovery.search(conn,{"query":"hobbnig spur","contact":True},"viewer")
    draft={"kit":"KIT-DEMO","search":selection["search"],"entries":[selection["matches"][0]["entry"]],
           "room":"Second floor classroom","audience":"Repair seminar","mode":"touch","minutes":12}
    lessons.assemble(conn,draft,"operator")

    # A confirmed reading classroom cites NOTE-MILL on GEAR-MILL before the
    # re-hang; its frozen citation must survive the later relink and release.
    archive_search=discovery.search(conn,{"query":"GEAR-MILL","contact":False},"viewer")
    archive_entry=archive_search["matches"][0]["entry"]
    lessons.assemble(conn,{"kit":"KIT-ARCHIVE","search":archive_search["search"],
                          "entries":[archive_entry],"room":"Archive reading room",
                          "audience":"Volunteer archivists","mode":"view","minutes":8},"operator")
    lessons.close(conn,{"kit":"KIT-ARCHIVE","teacher":"Archivist He","witness":"WIT-ARCHIVE"},"operator")

    specimens.rules(conn,{"serial":"GEAR-MILL","revision":2,"condition":"isolated",
                          "conservator":"Bench steward","reason":"Burr found during lesson setup"},"admin")
    try:
        lessons.close(conn,{"kit":"KIT-DEMO","teacher":"Song Local","witness":"WIT-DEMO"},"operator")
    except BusinessError as error:
        denied=error.payload()
    else:
        raise RuntimeError("Unsafe specimen was cleared for a contact lesson")
    view=discovery.search(conn,{"query":"GEAR-FAN","contact":False},"viewer")

    # The archivist finds NOTE-MILL hung on the wrong spur gear: open a new
    # version on GEAR-FAN, obtain an independent sign-off, then publish.
    relink.open_relink(conn,{"code":"RL-DEMO-MILL","notebook":"NOTE-MILL","target":"GEAR-FAN"},"operator")
    relink.sign_relink(conn,{"code":"RL-DEMO-MILL","reviewer":"Independent Proofreader"},"admin")
    relink_publication=relink.publish_relink(conn,{"code":"RL-DEMO-MILL"},"admin")
    after_old=discovery.search(conn,{"query":"GEAR-MILL","contact":False},"viewer")
    after_new=discovery.search(conn,{"query":"GEAR-FAN","contact":False},"viewer")
    archive_citation=lessons.citation(conn,{"kit":"KIT-ARCHIVE"},"operator")

    # A second sign-off is voided when its target's custody revision changes.
    relink.open_relink(conn,{"code":"RL-DEMO-STALE","notebook":"NOTE-TOY","target":"GEAR-SAW"},"operator")
    relink.sign_relink(conn,{"code":"RL-DEMO-STALE","reviewer":"Independent Conservator"},"admin")
    specimens.rules(conn,{"serial":"GEAR-SAW","revision":1,"condition":"isolated",
                          "conservator":"Bench steward","reason":"Edge drift after sign-off"},"admin")
    try:
        relink.publish_relink(conn,{"code":"RL-DEMO-STALE"},"admin")
    except BusinessError as error:
        stale_relink=error.payload()
    else:
        raise RuntimeError("A relink with a stale custody sign-off was published")

    return {"search":selection,"unsafe_kit":denied,"display_alternative":view,
            "edition":editions.report(conn,{"edition":"ED-FIRST"},"operator"),
            "relink_publication":relink_publication,
            "relink_old_serial":after_old,
            "relink_new_serial":after_new,
            "archive_citation":archive_citation,
            "stale_relink":stale_relink}
