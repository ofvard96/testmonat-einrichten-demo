import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, SAMPLE, read_audit, run_script

import weekly_report
from tm_common import DRAFT_STATUS, ValidationError

TOTAL = weekly_report.TOTAL_KEY
ARGS = dict(
    client_id="pulswerk",
    meta_curr_path=SAMPLE / "meta_insights_curr_week.json",
    meta_prev_path=SAMPLE / "meta_insights_prev_week.json",
    bookings_path=SAMPLE / "calendar_bookings_14d.json",
    intake_path=SAMPLE / "client_intake.json",
)


class WeeklyReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        cls.md_path, cls.json_path, cls.data, cls.alerts = weekly_report.run(**ARGS, output_dir=cls.out)
        cls.md = cls.md_path.read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_totals_match_hand_calculation(self):
        # Hand calculation from the sample files:
        # spend curr = 42.00+247.80+130.20+49.40+129.20+201.40+262.50+87.50 = 1150.00
        # spend prev = 82.00+90.20+237.80+188.70+122.10+59.20+23.80+316.20 = 1120.00
        # leads curr = 3+20+11+4+11+16+9+3 = 77 ; leads prev = 6+7+17+13+9+4+2+22 = 80
        # bookings (created in week, not cancelled): curr 20+19+5 = 44 ; prev 17+16+14 = 47
        # show-rate (past appointments): curr 21/26 ; prev 37/47
        c, p = self.data["current"][TOTAL], self.data["previous"][TOTAL]
        self.assertAlmostEqual(c["spend"], 1150.00)
        self.assertAlmostEqual(p["spend"], 1120.00)
        self.assertEqual(c["leads"], 77)
        self.assertEqual(p["leads"], 80)
        self.assertAlmostEqual(c["cpl"], 1150 / 77)
        self.assertAlmostEqual(p["cpl"], 14.00)
        self.assertEqual(c["bookings"], 44)
        self.assertEqual(p["bookings"], 47)
        self.assertAlmostEqual(c["cpb"], 1150 / 44)
        self.assertAlmostEqual(c["show_rate"], 21 / 26 * 100)
        self.assertAlmostEqual(p["show_rate"], 37 / 47 * 100)

    def test_location_totals_add_up(self):
        c = self.data["current"]
        locs = ["koeln-ehrenfeld", "koeln-deutz", "bonn"]
        self.assertAlmostEqual(sum(c[l]["spend"] for l in locs), c[TOTAL]["spend"])
        self.assertEqual(sum(c[l]["leads"] for l in locs), c[TOTAL]["leads"])
        self.assertEqual(sum(c[l]["bookings"] for l in locs), c[TOTAL]["bookings"])

    def test_bonn_triggers_cpl_alert(self):
        bonn = {a["type"] for a in self.alerts if a["location"] == "bonn"}
        self.assertIn("cpl", bonn)
        # Bonn CPL: 340.00/24 -> 350.00/12
        self.assertAlmostEqual(self.data["previous"]["bonn"]["cpl"], 340 / 24)
        self.assertAlmostEqual(self.data["current"]["bonn"]["cpl"], 350 / 12)

    def test_bonn_triggers_bookings_alert_and_only_bonn_alerts(self):
        self.assertIn("bookings", {a["type"] for a in self.alerts if a["location"] == "bonn"})
        self.assertEqual({a["location"] for a in self.alerts}, {"bonn"})

    def test_data_quality_note(self):
        # Köln-Deutz: 5 of 20 bookings this week without UTM (25 %) > 15 %
        self.assertTrue(self.data["data_quality_flag"])
        self.assertIn("Köln-Deutz: 5 von 20 Buchungen (19 gebucht + 1 storniert)", self.md)

    def test_data_quality_explains_cancellations(self):
        self.assertIn("48 Buchungen (44 gebucht + 4 storniert)", self.md)

    def test_salutation_is_sie_form_with_last_name(self):
        self.assertIn("Guten Tag Frau Hoffmann,", self.md)
        self.assertNotIn("Guten Tag Lena", self.md)

    def test_summary_is_plain_german_without_bracketed_numbers(self):
        summary = self.md.split("## Zusammenfassung")[1].split("##")[0]
        self.assertIn("Handlungsbedarf gibt es in Bonn: Die Kosten pro Lead haben sich mehr als verdoppelt, "
                      "die Buchungen sind um rund zwei Drittel gesunken.", summary)
        self.assertNotIn("(", summary)
        self.assertNotIn("%", summary)

    def test_no_internal_ids_or_onboarding_references(self):
        for forbidden in ("cal_", "calendar_id", "Blocker", "Onboarding", "Kalender", "act_", "PulsWerk Bonn"):
            self.assertNotIn(forbidden, self.md)

    def test_next_steps_say_who_acts(self):
        steps = self.md.split("## Nächste Schritte")[1].split("Bei Fragen")[0].strip().splitlines()
        steps = [line for line in steps if line[:2] in {"1.", "2.", "3."}]
        for line in steps:
            self.assertRegex(line, r"^\d\. \*\*(Wir|Bitte) ")
        self.assertIn("Video: Studio-Tour", steps[0])
        self.assertTrue(steps[0].startswith("1. **Wir verschieben in Bonn Budget"))

    def test_report_is_german_draft(self):
        self.assertEqual(self.md.splitlines()[0], DRAFT_STATUS)
        self.assertEqual(self.md_path.name, "wochenbericht_KW49.md")
        self.assertEqual(self.md_path.parent, self.out / "pulswerk" / "drafts")
        for phrase in ("Wochenbericht", "Auffälligkeiten", "Nächste Schritte", "1.150,00 €", "Ihr Wochenbericht"):
            self.assertIn(phrase, self.md)
        self.assertNotIn("{{", self.md)
        steps = self.md.split("## Nächste Schritte")[1].split("Bei Fragen")[0]
        n_steps = sum(1 for line in steps.splitlines() if line[:2] in {"1.", "2.", "3."})
        self.assertTrue(2 <= n_steps <= 3)

    def test_run_is_audited(self):
        entries = [e for e in read_audit(self.out) if e["action"] == "weekly_report"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["result"], "draft_created")


class WeeklyReportValidationTest(unittest.TestCase):
    def test_wrong_client_stops(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValidationError):
                weekly_report.run(**{**ARGS, "client_id": "andere-firma"}, output_dir=tmp)
            self.assertFalse((Path(tmp) / "andere-firma").exists())

    def test_weeks_swapped_stops(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = run_script("weekly_report.py", "--client", "pulswerk",
                             "--meta-curr", str(ARGS["meta_prev_path"]), "--meta-prev", str(ARGS["meta_curr_path"]),
                             "--bookings", str(ARGS["bookings_path"]), "--intake", str(ARGS["intake_path"]),
                             "--output-dir", tmp)
            self.assertEqual(res.returncode, 1)
            self.assertIn("Vorwoche", res.stderr)
            self.assertEqual(read_audit(Path(tmp))[0]["result"], "rejected")


if __name__ == "__main__":
    unittest.main()
