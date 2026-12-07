#!/usr/bin/env python3
"""Human approval gate. ONLY a human runs this, in an interactive terminal.

Usage:
    python3 scripts/approve.py output/<client_id>/drafts/<file>.md

Asks for the approver's name and for the client_id as confirmation, then moves
the draft (and its sibling .json, if any) to output/<client_id>/approved/ and
sets "Status: FREIGEGEBEN von <name> am <timestamp>".

Claude Code is denied from running this script (.claude/settings.json).
"""

import json
import sys
from pathlib import Path

from tm_common import APPROVED_PREFIX, DEFAULT_OUTPUT_DIR, DRAFT_STATUS, append_audit, now_iso

ACTION = "approve"


def refuse(msg_de: str, msg_en: str, output_root: Path, inputs) -> None:
    print(f"ABGELEHNT: {msg_de}\nREFUSED: {msg_en}", file=sys.stderr)
    append_audit(output_root, ACTION, inputs, [], "refused", {"reason": msg_en})
    sys.exit(1)


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 scripts/approve.py output/<client_id>/drafts/<file>.md", file=sys.stderr)
        sys.exit(2)

    draft = Path(sys.argv[1]).resolve()
    # Expected layout: <output_root>/<client_id>/drafts/<file>
    in_drafts = draft.parent.name == "drafts"
    output_root = draft.parent.parent.parent if in_drafts else DEFAULT_OUTPUT_DIR
    client_id = draft.parent.parent.name if in_drafts else None
    inputs = [draft]

    if not sys.stdin.isatty():
        refuse("Freigabe nur interaktiv durch einen Menschen im Terminal möglich.",
               "Approval only works interactively, run by a human in a terminal.", output_root, inputs)
    if not draft.is_file():
        refuse(f"Datei nicht gefunden: {draft}", f"File not found: {draft}", output_root, inputs)
    if not in_drafts:
        refuse("Nur Dateien aus output/<client_id>/drafts/ können freigegeben werden.",
               "Only files in output/<client_id>/drafts/ can be approved.", output_root, inputs)

    lines = draft.read_text(encoding="utf-8").splitlines(keepends=True)
    if not lines or lines[0].strip() != DRAFT_STATUS:
        refuse(f"Datei beginnt nicht mit „{DRAFT_STATUS}“.",
               f"File does not start with '{DRAFT_STATUS}'.", output_root, inputs)

    target_dir = draft.parent.parent / "approved"
    target = target_dir / draft.name
    if target.exists():
        refuse(f"Es gibt bereits eine freigegebene Fassung: {target}",
               f"An approved version already exists: {target}", output_root, inputs)

    print(f"Freigabe für: {draft}")
    print(f"Kunde (client_id): {client_id}")
    name = input("Ihr Name (wer gibt frei?): ").strip()
    if not name:
        refuse("Kein Name angegeben.", "No approver name given.", output_root, inputs)
    confirm = input(f"Zur Bestätigung bitte die client_id eingeben: ").strip()
    if confirm != client_id:
        refuse(f"client_id stimmt nicht überein („{confirm}“ ≠ „{client_id}“). Nichts wurde freigegeben.",
               f"client_id does not match ('{confirm}' != '{client_id}'). Nothing was approved.",
               output_root, inputs)

    stamp = now_iso()
    status_line = f"{APPROVED_PREFIX} von {name} am {stamp}"
    target_dir.mkdir(parents=True, exist_ok=True)
    lines[0] = status_line + "\n"
    target.write_text("".join(lines), encoding="utf-8")
    draft.unlink()
    outputs = [target]

    sibling = draft.with_suffix(".json")
    if sibling.is_file():
        data = json.loads(sibling.read_text(encoding="utf-8"))
        data["status"] = status_line.removeprefix("Status: ")
        data["approved_by"] = name
        data["approved_at"] = stamp
        json_target = target_dir / sibling.name
        json_target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        sibling.unlink()
        inputs.append(sibling)
        outputs.append(json_target)

    append_audit(output_root, ACTION, inputs, outputs, "approved",
                 {"client_id": client_id, "approved_by": name})
    print(status_line)
    for o in outputs:
        print(f"Verschoben nach: {o}")


if __name__ == "__main__":
    main()
