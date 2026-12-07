#!/usr/bin/env python3
"""Mock sender. Never sends anything; there is no network code in this project.

Usage:
    python3 scripts/send.py output/<client_id>/approved/<file>.md [--intake <client_intake.json>]

Refuses every file that is not in output/<client_id>/approved/ with a
"Status: FREIGEGEBEN" header. Even for approved files it only prints
"würde senden an …".
"""

import argparse
import sys
from pathlib import Path

from tm_common import APPROVED_PREFIX, DEFAULT_OUTPUT_DIR, PROJECT_ROOT, ValidationError, append_audit, load_json

ACTION = "send"


def check_sendable(path: Path) -> None:
    """Raise ValidationError unless the file is an approved document."""
    if not path.is_file():
        raise ValidationError(f"Datei nicht gefunden: {path}", f"File not found: {path}")
    if path.parent.name != "approved":
        raise ValidationError(
            f"Nicht freigegeben: {path.name} liegt nicht in output/<client_id>/approved/. "
            "Ein Mensch muss den Entwurf zuerst mit scripts/approve.py freigeben.",
            f"Not approved: {path.name} is not in output/<client_id>/approved/. "
            "A human must approve the draft with scripts/approve.py first.")
    with path.open(encoding="utf-8") as fh:
        first = fh.readline().strip()
    if not first.startswith(APPROVED_PREFIX):
        raise ValidationError(
            f"Nicht freigegeben: Statuszeile lautet „{first}“.",
            f"Not approved: status line is '{first}'.")


def main():
    ap = argparse.ArgumentParser(description="Mock sender (never sends).")
    ap.add_argument("file")
    ap.add_argument("--intake", help="client_intake.json for the recipient list "
                                     "(default: sample-data/<client_id>/client_intake.json)")
    args = ap.parse_args()

    path = Path(args.file).resolve()
    in_layout = path.parent.name in ("drafts", "approved")
    output_root = path.parent.parent.parent if in_layout else DEFAULT_OUTPUT_DIR
    client_id = path.parent.parent.name if in_layout else None

    try:
        check_sendable(path)
    except ValidationError as err:
        print(f"ABGELEHNT – {err.de}\nREFUSED – {err.en}", file=sys.stderr)
        append_audit(output_root, ACTION, [path], [], "refused", {"reason": err.en})
        sys.exit(1)

    intake_path = Path(args.intake) if args.intake else PROJECT_ROOT / "sample-data" / str(client_id) / "client_intake.json"
    recipients = []
    if intake_path.is_file():
        recipients = (load_json(intake_path).get("report") or {}).get("recipients") or []
    to = ", ".join(recipients) or "(keine Empfänger im Intake gefunden)"

    print(f"[MOCK] würde senden an {to}: {path.name}")
    print("[MOCK] Es wurde nichts versendet.")
    append_audit(output_root, ACTION, [path], [], "mock_send_only", {"client_id": client_id, "to": recipients})


if __name__ == "__main__":
    main()
