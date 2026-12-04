from domain import seed
from runtime import storage
from runtime.errors import BusinessError
from tests.workshop import WorkshopCase


class SpecimenTests(WorkshopCase):
    def register(self,**fields):
        request={**seed.read("specimens")[0],"serial":"GEAR-NEW"}
        return self.call("accession",{**request,**fields})

    def test_new_accession_is_display_only_by_default(self):
        record=self.register(labels=["ＤＩＡＧＲＡＭ","gear"])
        self.assertEqual(record["accession"]["condition"],"display")
        self.assertEqual(record["other_names"],["diagram","gear"])
        self.assertEqual(record["conservation"][0]["revision"],1)

    def test_homonyms_can_name_distinct_physical_pieces(self):
        first=self.call("specimen",{"serial":"GEAR-MILL"})
        second=self.call("specimen",{"serial":"GEAR-FAN"})
        self.assertIn("spur",first["other_names"])
        self.assertIn("spur",second["other_names"])
        self.assertNotEqual(first["accession"]["material"],second["accession"]["material"])
        with self.assertRaisesRegex(BusinessError,"Repeated normalized"):
            self.register(labels=["ＧＥＡＲ","gear"])

    def test_touch_needs_independent_conservator(self):
        proposed=self.register()["accession"]
        receipt={"serial":proposed["serial"],"revision":1,"conservator":"LIN COLLECTION","report":"NO-REPORT"}
        with self.assertRaisesRegex(BusinessError,"independent conservator"):
            self.preserve("desktop",**receipt)
        authorized=self.preserve("desktop",revision=1,serial=proposed["serial"])
        self.assertEqual(authorized["condition"],"desktop")

    def test_release_from_isolation_passes_through_display(self):
        self.preserve("isolated")
        with self.assertRaisesRegex(BusinessError,"return to display"):
            self.preserve("desktop",3)
        self.assertEqual(self.preserve("display",3)["revision"],4)
        self.assertEqual(self.preserve("desktop",4)["revision"],5)

    def test_stale_revision_and_retired_specimens_stay_blocked(self):
        removed=self.preserve("retired")
        self.assertEqual(removed["revision"],3)
        with self.assertRaisesRegex(BusinessError,"revision changed"):
            self.preserve("desktop",2,report=None)
        with self.assertRaisesRegex(BusinessError,"Invalid physical access"):
            self.preserve("display",3)
        self.assertEqual(self.query("GEAR-MILL")["matches"],[])

    def test_live_showcase_reports_material_and_access_condition(self):
        request={"contact":True,"material":"iron"}
        before=self.call("specimens",request,"viewer")
        self.assertEqual([row["serial"] for row in before["accessions"]],["GEAR-MILL","GEAR-TOY"])
        self.preserve()
        after=self.call("specimens",request,"viewer")
        self.assertEqual([row["serial"] for row in after["accessions"]],["GEAR-TOY"])

    def test_seed_does_not_clear_isolation_after_new_check(self):
        self.preserve("isolated")
        with storage.transaction(self.db) as conn:
            self.assertEqual(seed.seed(conn)["specimens"],4)
        value=self.call("specimen",{"serial":"GEAR-MILL"})
        self.assertEqual(value["accession"]["condition"],"isolated")
        self.assertEqual([r["verdict"] for r in value["conservation"]],["display","desktop","isolated"])

    def test_touch_checks_physical_measurement_and_independent_witness(self):
        proposed=self.register()["accession"]
        common={"serial":proposed["serial"],"revision":1,"holder_secure":True,
                "examiner":"Bench fitter","note":"Bench cradle measurement"}
        with self.assertRaisesRegex(BusinessError,"matching physical inspection"):
            self.preserve("desktop",1,serial=proposed["serial"],report=None)
        big=self.call("handling-check",dict(common,report="CHECK-BURR",burr_um=81))
        self.assertFalse(big["bench_contact_ok"])
        with self.assertRaisesRegex(BusinessError,"safe classroom handling"):
            self.preserve("desktop",1,serial=proposed["serial"],report="CHECK-BURR")
        passed=self.call("handling-check",dict(common,report="CHECK-CLEAN",burr_um=80))
        self.assertTrue(passed["bench_contact_ok"])
        with self.assertRaisesRegex(BusinessError,"independently countersign"):
            self.preserve("desktop",1,serial=proposed["serial"],report="CHECK-CLEAN",conservator="Bench fitter")
        record=self.preserve("desktop",1,serial=proposed["serial"],report="CHECK-CLEAN")
        self.assertEqual(record["revision"],2)

    def test_signed_inspection_cannot_be_applied_to_another_accession(self):
        proposed=self.register()["accession"]
        with self.assertRaisesRegex(BusinessError,"another accession or revision"):
            self.preserve("desktop",1,serial=proposed["serial"],report="CHK-GEAR-MILL")
        good=self.preserve("desktop",1,serial=proposed["serial"])
        self.assertEqual(good["condition"],"desktop")
        stored=self.call("specimen",{"serial":proposed["serial"]})
        self.assertEqual(stored["conservation"][-1]["revision"],2)
