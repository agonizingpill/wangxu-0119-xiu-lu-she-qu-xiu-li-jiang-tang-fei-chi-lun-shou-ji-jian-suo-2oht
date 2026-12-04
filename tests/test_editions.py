from runtime.errors import BusinessError
from tests.workshop import WorkshopCase


class EditionTests(WorkshopCase):
    def add_gold(self,key="GOLD-DUP",query="spur gear",expected="GEAR-MILL"):
        return self.call("benchmark-label",{"id":key,"query":query,"expected":expected},"admin")

    def test_shadow_grade_does_not_replace_active_edition(self):
        shadow=self.draft_edition()
        self.assertEqual(shadow["previous"],"ED-FIRST")
        self.assertEqual(shadow["state"],"shadow")
        evaluation=self.grade()
        self.assertEqual(evaluation["edition"]["mean_rr"],1)
        self.assertEqual(len(evaluation["benchmark"]),4)
        self.assertEqual(self.query()["edition"],"ED-FIRST")

    def test_grade_required_before_activation(self):
        self.draft_edition()
        with self.assertRaisesRegex(BusinessError,"passing shadow benchmark"):
            self.activate()
        self.grade()
        changed=self.activate()
        self.assertEqual(changed["generation"],2)
        past=self.call("edition-report",{"edition":"ED-FIRST"})
        self.assertEqual(past["edition"]["state"],"obsolete")

    def test_spread_benchmark_rejects_too_many_missed_required_specimens(self):
        self.add_gold("GOLD-FAN-ALT","GEAR-FAN","GEAR-FAN")
        notes=self.call("source-eligible")["eligible_entries"]
        subset=[n["entry"] for n in notes if n["specimen"]!="GEAR-FAN"]
        self.draft_edition(ids=subset)
        evaluated=self.grade()
        self.assertEqual(evaluated["edition"]["mean_rr"],.6)
        with self.assertRaisesRegex(BusinessError,"passing shadow benchmark"):
            self.activate()
        self.assertEqual(self.query()["generation"],1)

    def test_changed_gold_set_requires_regrade(self):
        self.draft_edition()
        old=self.grade()
        self.add_gold(query="GEAR-MILL")
        with self.assertRaisesRegex(BusinessError,"changed since grading"):
            self.activate()
        updated=self.grade()
        self.assertNotEqual(updated["edition"]["benchmark_digest"],old["edition"]["benchmark_digest"])
        self.assertEqual(self.activate()["state"],"active")

    def test_shadow_with_stale_predecessor_cannot_overtake_release(self):
        for key in ("ED-ACT","ED-QUEUE"):
            self.draft_edition(code=key)
            self.grade(key)
        self.activate("ED-ACT")
        with self.assertRaisesRegex(BusinessError,"no longer follows"):
            self.activate("ED-QUEUE")
        self.assertEqual(self.query()["edition"],"ED-ACT")

    def test_physical_change_after_grading_blocks_promotion(self):
        self.draft_edition()
        baseline=self.grade()
        self.assertEqual(baseline["edition"]["mean_rr"],1)
        self.preserve("isolated")
        with self.assertRaisesRegex(BusinessError,"changed since grading"):
            self.activate()
        self.assertEqual(self.query()["edition"],"ED-FIRST")

    def test_reject_duplicate_selection_before_any_persistent_release(self):
        entries=[x["entry"] for x in self.call("source-eligible")["eligible_entries"]]
        with self.assertRaisesRegex(BusinessError,"Duplicate entry"):
            self.draft_edition(ids=entries[:3]+[entries[0]])
        fresh=self.draft_edition(ids=entries)
        self.assertEqual(fresh["code"],"ED-NEXT")

    def test_impact_report_identifies_physical_and_editorial_drift_separately(self):
        self.assertEqual(self.call("edition-impacts",{"edition":"ED-FIRST"})["drifted"],[])
        self.preserve("isolated")
        changed=self.rewrite(serial="GEAR-FAN", notebook="NOTE-FAN")
        self.review(changed["id"])
        impacts=self.call("edition-impacts",{"edition":"ED-FIRST"})["drifted"]
        by_serial={row["serial"]:row["blocked_because"] for row in impacts}
        self.assertEqual(by_serial["GEAR-MILL"],["conservation revision changed","specimen removed from display"])
        self.assertEqual(by_serial["GEAR-FAN"],["source edition is no longer signed and current"])
