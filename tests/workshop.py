"""Create independent specimen and archived note states per test."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from domain import seed
from runtime import dispatch,storage


class WorkshopCase(TestCase):
    def setUp(self):
        folder=self.enterContext(TemporaryDirectory(prefix="gear-research-"))
        self.db=Path(folder)/"archive.sqlite"
        with storage.transaction(self.db) as conn:
            seed.seed(conn)

    def call(self,op,fields=None,role="operator",key=None):
        return dispatch.invoke(op,fields if fields is not None else {},role,self.db,key)

    def query(self,query="hobbnig watermill",**fields):
        return self.call("search",{"query":query,**fields},"viewer")

    def preserve(self,condition="display",revision=2,**fields):
        request={"serial":"GEAR-MILL","revision":revision,"condition":condition,
                 "conservator":"Independent inventory","reason":"Physical review at the bench"}
        request.update(fields)
        if condition=="desktop" and "report" not in request:
            report=f"CHECK-{request['serial']}-{revision}"
            request["report"]=report
            self.call("handling-check",{"serial":request["serial"],"revision":revision,
                                       "report":report,"burr_um":42,"holder_secure":True,
                                       "examiner":"Field fitter","note":"Gauge and fastener checked"})
        return self.call("conservation",request,"admin")

    def rewrite(self,**fields):
        original={**seed.read("notebooks")[0],"previous":1,"line":11,
                  "excerpt":"Profile card now cites the watermill side view at revision two."}
        return self.call("notebook-draft",{**original,**fields})

    def review(self,entry,**fields):
        intent={"entry":entry,"decision":"approved","reviewer":"Editorial office"}
        return self.call("notebook-review",{**intent,**fields},"admin")

    def draft_edition(self,code="ED-NEXT",ids=None):
        if ids is None:
            ids=[row["entry"] for row in self.call("source-eligible")["eligible_entries"]]
        return self.call("edition-stage",{"code":code,"entries":ids})

    def grade(self,code="ED-NEXT"):
        return self.call("edition-grade",{"edition":code})

    def activate(self,code="ED-NEXT"):
        return self.call("edition-activate",{"edition":code},"admin")

    def make_kit(self,result,code="KIT-CLASS",entries=None,**fields):
        order={"kit":code,"search":result["search"],"room":"Community repair annex",
               "audience":"Senior learners","mode":"view","minutes":22,
               "entries":entries if entries is not None else [x["entry"] for x in result["matches"]]}
        return self.call("kit-assemble",{**order,**fields})
