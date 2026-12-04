from runtime.errors import BusinessError
from tests.workshop import WorkshopCase


class LessonTests(WorkshopCase):
    def verify(self,**fields):
        draft={"kit":"KIT-CLASS","teacher":"A Li","witness":"WIT-CLASS"}
        return self.call("kit-confirm",{**draft,**fields})

    def test_touch_kit_requires_touch_scoped_source(self):
        view=self.query("GEAR-MILL")
        with self.assertRaisesRegex(BusinessError,"required handling mode"):
            self.make_kit(view,mode="touch")
        hands=self.query("GEAR-MILL",contact=True)
        ready=self.make_kit(hands,mode="touch")
        self.assertEqual(ready["kit"]["mode"],"touch")
        self.assertEqual(ready["evidence"][0]["serial"],"GEAR-MILL")

    def test_unreturned_search_hit_cannot_be_used_in_class(self):
        found=self.query("GEAR-MILL")
        unrelated=self.query("GEAR-TOY")["matches"][0]
        with self.assertRaisesRegex(BusinessError,"absent from"):
            self.make_kit(found,entries=[unrelated["entry"]])
        self.assertEqual(len(self.make_kit(found)["evidence"]),1)

    def test_conservation_isolation_invalidates_current_class_kit(self):
        result=self.query("GEAR-MILL",contact=True)
        self.make_kit(result,mode="touch")
        self.preserve("isolated")
        current=self.call("kit-inspect",{"kit":"KIT-CLASS"})
        self.assertIn("conservation revision",current["evidence"][0]["blocked"])
        self.assertNotIn("excerpt",current["evidence"][0])
        with self.assertRaisesRegex(BusinessError,"invalidated research evidence"):
            self.verify()

    def test_ancient_classroom_proof_invalid_on_new_index_generation(self):
        self.make_kit(self.query("GEAR-MILL"))
        self.draft_edition()
        self.grade()
        self.activate()
        record=self.call("kit-inspect",{"kit":"KIT-CLASS"})
        self.assertEqual(record["kit"]["state"],"assembled")
        self.assertIn("currently released search",record["evidence"][0]["blocked"])

    def test_time_budget_checks_sum_not_longest_activity(self):
        hits=self.query("spur")
        self.assertEqual(len(hits["matches"]),2)
        with self.assertRaisesRegex(BusinessError,"exceed the lesson time"):
            self.make_kit(hits,minutes=10)
        kit=self.make_kit(hits,minutes=13)
        self.assertEqual(len(kit["evidence"]),2)

    def test_confirmed_kit_has_observations_without_changing_source(self):
        result=self.query("GEAR-MILL")
        evidence=self.make_kit(result)["evidence"][0]
        payload={"kit":"KIT-CLASS","entry":evidence["entry"],"reaction":"clear","note":"Learners located the tooth"}
        with self.assertRaisesRegex(BusinessError,"classroom confirmation"):
            self.call("kit-observe",payload)
        done=self.verify()
        self.assertEqual(done["kit"]["state"],"used")
        trace=self.call("kit-observe",payload)
        self.assertEqual(trace["observations"][0]["reaction"],"clear")
        self.assertEqual(self.query("GEAR-MILL")["matches"][0]["line"],evidence["line"])

    def test_cancel_preserves_why_the_evidence_was_skipped(self):
        self.make_kit(self.query("GEAR-SAW"))
        stale=self.call("kit-cancel",{"kit":"KIT-CLASS","reason":"Instructor reassigned"})
        self.assertEqual(stale["state"],"cancelled")
        note=self.call("kit-observations",{"kit":"KIT-CLASS"})
        self.assertEqual(note["observations"][0]["reaction"],"skipped")
        self.assertEqual(note["observations"][0]["note"],"Instructor reassigned")
        with self.assertRaisesRegex(BusinessError,"Only assembled"):
            self.verify()
