from domain import seed
from runtime.errors import BusinessError
from tests.workshop import WorkshopCase


class NotebookTests(WorkshopCase):
    def test_draft_does_not_displace_signed_active_excerpt(self):
        changed=self.rewrite()
        self.assertEqual(changed["status"],"draft")
        hit=self.query("GEAR-MILL")["matches"][0]
        self.assertEqual((hit["version"],hit["line"]),(1,7))
        timeline=self.call("notebook-timeline",{"notebook":"NOTE-MILL"})
        self.assertEqual([r["status"] for r in timeline["timeline"]],["approved","draft"])

    def test_signed_revision_blocks_old_public_search_and_needs_publish(self):
        result=self.query("GEAR-MILL")
        revised=self.rewrite()
        with self.assertRaisesRegex(BusinessError,"independent reviewer"):
            self.review(revised["id"],reviewer=revised["author"])
        self.review(revised["id"])
        self.assertEqual(self.query("GEAR-MILL")["matches"],[])
        receipt=self.call("search-receipt",{"search":result["search"]})
        self.assertFalse(receipt["recorded"][0]["available"])
        self.draft_edition()
        self.grade()
        self.activate()
        self.assertEqual(self.query("GEAR-MILL")["matches"][0]["line"],11)

    def test_stale_base_revision_can_never_replace_current_source(self):
        self.rewrite()
        with self.assertRaisesRegex(BusinessError,"older version"):
            self.rewrite(line=15)
        merged=self.rewrite(previous=2,line=15)
        self.assertEqual(merged["version"],3)

    def test_only_latest_submitted_draft_can_be_approved(self):
        other=self.rewrite()
        recent=self.rewrite(previous=2,line=19)
        with self.assertRaisesRegex(BusinessError,"last submitted revision"):
            self.review(other["id"])
        valid=self.review(recent["id"])
        self.assertEqual(valid["source_line"],19)
        self.assertEqual(valid["status"],"approved")

    def test_archivist_does_not_repoint_notebook_to_another_specimen(self):
        with self.assertRaisesRegex(BusinessError,"accession cannot be switched"):
            self.rewrite(serial="GEAR-SAW")
        with self.assertRaisesRegex(BusinessError,"unchanged note"):
            self.call("notebook-draft",{**seed.read("notebooks")[0],"previous":1})

    def test_withdrawal_does_not_reinstate_prior_signed_version(self):
        item=self.rewrite()
        self.review(item["id"])
        self.review(item["id"],decision="withdrawn")
        history=self.call("notebook-timeline",{"notebook":"NOTE-MILL"})
        self.assertIsNone(history["eligible_edition"])
        self.assertNotIn("NOTE-MILL",[x["notebook"] for x in self.call("source-eligible")["eligible_entries"]])
        self.assertEqual(self.query("GEAR-MILL")["matches"],[])

    def test_retired_physical_item_cannot_gain_new_editor_approval(self):
        pending=self.rewrite()
        self.preserve("retired")
        with self.assertRaisesRegex(BusinessError,"Retired specimens"):
            self.review(pending["id"])
        with self.assertRaisesRegex(BusinessError,"retired accession"):
            self.rewrite(previous=2,line=24)

    def test_editorial_diff_exposes_citation_after_review_only(self):
        source=self.query("GEAR-MILL")["matches"][0]
        revised=self.rewrite(line=26)
        compare={"old":source["entry"],"new":revised["id"]}
        difference=self.call("notebook-compare",compare)
        self.assertIsNone(difference["published_line"])
        self.assertEqual(difference["citation_metadata"]["source_line"],{"current":26,"prior":7})
        self.assertTrue(difference["changes"])
        self.review(revised["id"])
        update=self.call("notebook-compare",compare)
        self.assertEqual(update["published_line"],26)
        archives=self.call("notebook-sources",{"serial":"GEAR-MILL"})
        self.assertEqual(archives["notes"][0]["history"]["eligible_edition"],revised["id"])
