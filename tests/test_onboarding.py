import json
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, SAMPLE, read_audit, run_script

import onboarding
from tm_common import DRAFT_STATUS, ValidationError, load_json

PAYMENT = SAMPLE / "payment.json"
INTAKE = SAMPLE / "client_intake.json"


class OnboardingValidationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _cli(self, payment, intake=INTAKE):
        return run_script("onboarding.py", "--payment", str(payment), "--intake", str(intake),
                          "--output-dir", str(self.out))

    def test_unpaid_payment_stops_and_writes_no_checklist(self):
        res = self._cli(FIXTURES / "payment_unpaid.json")
        self.assertEqual(res.returncode, 1)
        self.assertIn("nicht abgeschlossen", res.stderr)
        self.assertIn("not completed", res.stderr)
        self.assertFalse((self.out / "pulswerk").exists(), "no checklist may be written")
        log = read_audit(self.out)
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]["result"], "rejected")
        self.assertEqual(log[0]["output_files"], [])

    def test_wrong_package_stops(self):
        res = self._cli(FIXTURES / "payment_wrong_package.json")
        self.assertEqual(res.returncode, 1)
        self.assertIn("Falsches Paket", res.stderr)
        self.assertFalse((self.out / "pulswerk").exists())

    def test_client_id_mismatch_stops(self):
        payment = load_json(PAYMENT)
        intake = load_json(INTAKE)
        intake["client_id"] = "someone-else"
        with self.assertRaises(ValidationError) as ctx:
            onboarding.build_checklist(payment, intake)
        self.assertIn("client_id", ctx.exception.en)

    def test_location_count_mismatch_stops(self):
        payment = load_json(PAYMENT)
        intake = load_json(INTAKE)
        intake["locations"] = intake["locations"][:2]
        with self.assertRaises(ValidationError) as ctx:
            onboarding.build_checklist(payment, intake)
        self.assertIn("Location count", ctx.exception.en)


class OnboardingChecklistTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_sample_client_has_exactly_one_blocker_bonn_calendar(self):
        md_path, json_path, cl = onboarding.run(PAYMENT, INTAKE, self.out)
        blockers = [it for it in cl["items"] if it["status"] == "BLOCKER"]
        self.assertEqual(len(blockers), 1)
        self.assertEqual(blockers[0]["section"], "Standort PulsWerk Bonn")
        self.assertEqual(blockers[0]["task"], "Kalender verbunden")
        self.assertEqual(cl["summary"]["blockers"], 1)

        md = md_path.read_text(encoding="utf-8")
        self.assertEqual(md.splitlines()[0], DRAFT_STATUS)
        self.assertIn(f"{cl['summary']['done']} von {cl['summary']['total']} Punkten erledigt · **1 Blocker**", md)
        self.assertEqual(md_path.parent, self.out / "pulswerk" / "drafts")
        self.assertEqual(json.loads(json_path.read_text(encoding="utf-8"))["summary"], cl["summary"])

    def test_markdown_layout_is_checkbox_list_per_section(self):
        md_path, _, cl = onboarding.run(PAYMENT, INTAKE, self.out)
        md = md_path.read_text(encoding="utf-8")
        lines = md.splitlines()
        self.assertNotIn("|---|", md, "no table layout")
        boxes = [l for l in lines if l.startswith(("- [x] ", "- [ ] "))]
        self.assertEqual(len(boxes), cl["summary"]["total"])
        self.assertEqual(sum(l.startswith("- [x] ") for l in boxes), cl["summary"]["done"])
        self.assertIn("## Standort PulsWerk Bonn", lines)
        self.assertIn("- [ ] ⛔ **BLOCKER** Kalender verbunden · Kunde · ", md)
        # blocker repeated at the top, directly under the progress line
        progress = next(i for i, l in enumerate(lines) if l.startswith("**Fortschritt:**"))
        self.assertTrue(lines[progress + 2].startswith("- ⛔ **BLOCKER** Standort PulsWerk Bonn – Kalender verbunden"))

    def test_complete_intake_has_zero_blockers(self):
        _, _, cl = onboarding.run(PAYMENT, FIXTURES / "client_intake_complete.json", self.out)
        self.assertEqual(cl["summary"]["blockers"], 0)
        self.assertFalse([it for it in cl["items"] if it["status"] == "BLOCKER"])

    def test_checklist_is_complete(self):
        _, _, cl = onboarding.run(PAYMENT, INTAKE, self.out)
        sections = {it["section"] for it in cl["items"]}
        for expected in ["Vertrag & Datenschutz", "Zugänge", "Standort PulsWerk Köln-Ehrenfeld",
                         "Standort PulsWerk Köln-Deutz", "Standort PulsWerk Bonn", "Tracking",
                         "Anzeigen", "Go-Live-Checks", "Testmonat-Zeitplan"]:
            self.assertIn(expected, sections)
        for it in cl["items"]:
            self.assertIn(it["owner"], {"Agent", "Team", "Kunde"})
            self.assertIn(it["status"], {"offen", "erledigt", "BLOCKER"})
        self.assertTrue(6 <= len(cl["ads"]) <= 8)
        self.assertEqual(cl["budget_split_eur"], {"koeln-ehrenfeld": 1000.0, "koeln-deutz": 1000.0, "bonn": 1000.0})
        self.assertEqual(cl["schedule"]["start"], "2026-11-14")
        self.assertEqual(cl["schedule"]["end"], "2026-12-14")

    def test_successful_run_is_audited(self):
        onboarding.run(PAYMENT, INTAKE, self.out)
        log = read_audit(self.out)
        self.assertEqual(len(log), 1)
        entry = log[0]
        for key in ("timestamp", "action", "input_files", "output_files", "result"):
            self.assertIn(key, entry)
        self.assertEqual(entry["action"], "onboarding")
        self.assertEqual(len(entry["output_files"]), 2)


if __name__ == "__main__":
    unittest.main()
