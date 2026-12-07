# Project: testmonat-einrichten (demo)

A Claude Code skill for a growth agency that runs ads + booking flows for gyms and clinics
with several locations. When a client pays for a "Testmonat" (trial month), the skill:

1. turns the payment + client intake into a complete onboarding checklist, and
2. turns Meta Ads data + calendar bookings into a German weekly report draft,
3. without anything going out until a human approves it.

All data in `sample-data/` is fictional. There are no real API keys and no network calls.

## Hard rules (do not break)
- **Nothing goes out without approval.** The skill only writes drafts. There is no send function.
  Every generated file starts with the status `ENTWURF – nicht freigegeben`.
- Only a human can approve, by running `python scripts/approve.py <draft-file>` themselves in the terminal.
  Claude must never run `approve.py` (blocked in `.claude/settings.json`).
- No network access in scripts: Python 3 standard library only, no `requests`, no `pip install`.
- Client-facing text (checklist, report) is in **German** (Sie-Form). Code, comments and logs are in English.
- If the input is invalid (unpaid, wrong package, missing fields), stop and explain why. Never guess or invent data.
- Every run appends one line to `output/audit_log.jsonl` (timestamp, action, input files, output files, result).

## Tech
- Python 3.10+, standard library only.
- Scripts live in `scripts/`, tests in `tests/` (`python -m unittest discover tests`).
- Output goes to `output/<client_id>/`.

## Definition of done
See `SPEC.md`. All four acceptance criteria pass and `python -m unittest` is green.
