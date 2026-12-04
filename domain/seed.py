"""Load a workshop's study collection and replay two possible handling modes."""
import json
from pathlib import Path

from domain import discovery, editions, lessons, notebooks, specimens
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
    specimens.rules(conn,{"serial":"GEAR-MILL","revision":2,"condition":"isolated",
                          "conservator":"Bench steward","reason":"Burr found during lesson setup"},"admin")
    try:
        lessons.close(conn,{"kit":"KIT-DEMO","teacher":"Song Local","witness":"WIT-DEMO"},"operator")
    except BusinessError as error:
        denied=error.payload()
    else:
        raise RuntimeError("Unsafe specimen was cleared for a contact lesson")
    view=discovery.search(conn,{"query":"GEAR-FAN","contact":False},"viewer")
    return {"search":selection,"unsafe_kit":denied,"display_alternative":view,
            "edition":editions.report(conn,{"edition":"ED-FIRST"},"operator")}
