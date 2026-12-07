"""Shared helpers for the testmonat-einrichten scripts.

Standard library only. No network access anywhere in this project.
"""

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output"
TEMPLATES_DIR = PROJECT_ROOT / "templates"

DRAFT_STATUS = "Status: ENTWURF – nicht freigegeben"
APPROVED_PREFIX = "Status: FREIGEGEBEN"


class ValidationError(Exception):
    """Invalid input. Carries a German (client-facing) and an English (log) message."""

    def __init__(self, de: str, en: str):
        super().__init__(en)
        self.de = de
        self.en = en

    def __str__(self) -> str:
        return f"FEHLER: {self.de}\nERROR: {self.en}"


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def load_json(path) -> dict:
    p = Path(path)
    if not p.is_file():
        raise ValidationError(
            f"Datei nicht gefunden: {p}",
            f"File not found: {p}",
        )
    try:
        with p.open(encoding="utf-8") as fh:
            return json.load(fh)
    except json.JSONDecodeError as exc:
        raise ValidationError(
            f"Datei ist kein gültiges JSON: {p} ({exc})",
            f"File is not valid JSON: {p} ({exc})",
        ) from exc


def rel_path(path) -> str:
    """Path relative to the project root if possible (keeps home dirs out of logs)."""
    p = Path(path).resolve()
    try:
        return str(p.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def append_audit(output_dir, action: str, input_files, output_files, result: str, details=None) -> None:
    """Append exactly one JSON line to <output_dir>/audit_log.jsonl."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": now_iso(),
        "action": action,
        "input_files": [rel_path(f) for f in input_files],
        "output_files": [rel_path(f) for f in output_files],
        "result": result,
    }
    if details:
        entry["details"] = details
    with (out / "audit_log.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


# --- German formatting -------------------------------------------------------

def _de_number(value: float, decimals: int) -> str:
    s = f"{value:,.{decimals}f}"  # 1,234.56
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_eur(value) -> str:
    if value is None:
        return "–"
    return f"{_de_number(value, 2)} €"


def fmt_int(value) -> str:
    if value is None:
        return "–"
    return _de_number(value, 0)


def fmt_pct(value, decimals: int = 1) -> str:
    if value is None:
        return "–"
    return f"{_de_number(value, decimals)} %"


def fmt_delta_pct(value) -> str:
    if value is None:
        return "–"
    sign = "+" if value > 0 else ("−" if value < 0 else "±")
    return f"{sign}{_de_number(abs(value), 1)} %"


def fmt_delta_pp(value) -> str:
    """Change of a rate in percentage points (Prozentpunkte)."""
    if value is None:
        return "–"
    sign = "+" if value > 0 else ("−" if value < 0 else "±")
    return f"{sign}{_de_number(abs(value), 1)} Pp."


def fmt_date(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def md_cell(text) -> str:
    """Make a value safe for a Markdown table cell."""
    return str(text).replace("|", "\\|").replace("\n", " ")


def fill_template(template: str, values: dict) -> str:
    for key, val in values.items():
        template = template.replace("{{" + key + "}}", str(val))
    if "{{" in template:
        start = template.index("{{")
        missing = template[start:template.index("}}", start) + 2]
        raise RuntimeError(f"Template placeholder not filled: {missing}")
    return template


def fail(err: ValidationError, output_dir, action: str, input_files) -> None:
    """Print the error, log it, exit 1. Used by the CLI entry points."""
    print(str(err), file=sys.stderr)
    append_audit(output_dir, action, input_files, [], "rejected", {"reason": err.en})
    sys.exit(1)
