"""send.py tests. approve.py is never executed here: it is human-only.
An "approved" file is created by hand to test the positive path of the mock."""

import tempfile
import unittest
from pathlib import Path

from helpers import SAMPLE, read_audit, run_script

import onboarding


class SendTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.draft, _, _ = onboarding.run(SAMPLE / "payment.json", SAMPLE / "client_intake.json", self.out)

    def tearDown(self):
        self.tmp.cleanup()

    def test_send_draft_is_refused(self):
        res = run_script("send.py", str(self.draft))
        self.assertEqual(res.returncode, 1)
        self.assertIn("ABGELEHNT", res.stderr)
        self.assertNotIn("würde senden", res.stdout)
        self.assertEqual(read_audit(self.out)[-1]["action"], "send")
        self.assertEqual(read_audit(self.out)[-1]["result"], "refused")

    def test_draft_status_in_approved_folder_is_refused(self):
        # Copying a draft into approved/ by hand must not be enough.
        approved = self.out / "pulswerk" / "approved"
        approved.mkdir(parents=True)
        fake = approved / self.draft.name
        fake.write_text(self.draft.read_text(encoding="utf-8"), encoding="utf-8")
        res = run_script("send.py", str(fake))
        self.assertEqual(res.returncode, 1)
        self.assertIn("Statuszeile", res.stderr)

    def test_approved_file_only_prints_mock_message(self):
        approved = self.out / "pulswerk" / "approved"
        approved.mkdir(parents=True)
        ok = approved / self.draft.name
        body = self.draft.read_text(encoding="utf-8").split("\n", 1)[1]
        ok.write_text("Status: FREIGEGEBEN von Test am 2026-12-06T10:00:00+01:00\n" + body, encoding="utf-8")
        res = run_script("send.py", str(ok))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("würde senden an lena.hoffmann@pulswerk-fitness.example", res.stdout)
        self.assertEqual(read_audit(self.out)[-1]["result"], "mock_send_only")


if __name__ == "__main__":
    unittest.main()
