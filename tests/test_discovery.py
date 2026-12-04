from domain.discovery import distance
from runtime.errors import BusinessError
from tests.workshop import WorkshopCase


class DiscoveryTests(WorkshopCase):
    def test_transposed_letter_still_find_physical_pointer(self):
        self.assertEqual(distance("hobbnig","hobbing"),1)
        first=self.query("hobbnig watermill",contact=True)
        note=first["matches"][0]
        self.assertEqual((note["serial"],note["notebook"],note["line"]),("GEAR-MILL","NOTE-MILL",7))
        self.assertIn("profile card",note["excerpt"])

    def test_same_colloquial_name_has_two_distinct_sources(self):
        result=self.query("spur")
        self.assertCountEqual([row["serial"] for row in result["matches"]],["GEAR-MILL","GEAR-FAN"])
        self.assertEqual(len({row["line"] for row in result["matches"]}),2)
        exact=self.query("gear-fan")
        self.assertEqual([row["serial"] for row in exact["matches"]],["GEAR-FAN"])

    def test_contact_mode_cannot_return_homonym_as_touchable(self):
        display=self.query("GEAR-FAN")
        contact=self.query("GEAR-FAN",contact=True)
        self.assertEqual(display["matches"][0]["condition"],"display")
        self.assertFalse(contact["matches"])
        self.assertEqual([r["serial"] for r in self.query("spur",contact=True)["matches"]],["GEAR-MILL"])

    def test_theme_diversity_distributes_the_first_choices(self):
        result=self.query("spur ratchet",limit=3)
        first,second,third=result["matches"]
        self.assertNotEqual(first["theme"],second["theme"])
        self.assertIn(third["theme"],{first["theme"],second["theme"]})
        narrowed=self.query("spur ratchet",theme="THEME-MOTION")
        self.assertEqual([r["serial"] for r in narrowed["matches"]],["GEAR-TOY"])

    def test_fuzzy_distance_stays_small_in_declared_labels(self):
        result=self.query("zqvz")
        self.assertEqual(result["matches"],[])
        positional=self.query("ratchet clockwork")
        self.assertEqual(positional["matches"][0]["serial"],"GEAR-TOY")
        self.assertGreater(positional["matches"][0]["relevance"],1)

    def test_newly_isolated_state_blocks_replayed_search_result(self):
        expected={"query":"GEAR-MILL","contact":True}
        first=self.call("search",expected,"viewer",key="one-target")
        self.assertTrue(first["matches"])
        self.preserve("isolated")
        late=self.call("search",expected,"viewer",key="one-target")
        self.assertNotEqual(late["search"],first["search"])
        self.assertEqual(late["matches"],[])
        receipt=self.call("search-receipt",{"search":first["search"]},"viewer")
        self.assertFalse(receipt["recorded"][0]["available"])

    def test_new_release_preserves_prior_proof_without_current_citation(self):
        opened=self.query("GEAR-MILL")
        self.draft_edition()
        self.grade()
        self.activate()
        proof=self.call("search-receipt",{"search":opened["search"]},"viewer")
        self.assertEqual(proof["edition"],"ED-FIRST")
        self.assertTrue(proof["requires_refresh"])
        self.assertFalse(proof["recorded"][0]["available"])
        with self.assertRaisesRegex(BusinessError,"search terms"):
            self.query("! !")
