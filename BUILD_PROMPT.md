# Paste this into Claude Code

---

Read `CLAUDE.md`, `SPEC.md` and `.claude/skills/testmonat-einrichten/SKILL.md`, then look at the files in `sample-data/pulswerk/`, `templates/` and `tests/fixtures/`.

Build the project exactly as `SPEC.md` describes. Work in this order and show me a short plan before you start:

1. `scripts/onboarding.py`: validation, then checklist (Markdown + JSON) into `output/<client_id>/drafts/`
2. `scripts/weekly_report.py`: metrics, comparison with the previous week, alerts, German report from the template
3. `scripts/approve.py` (human only, asks for the client_id as confirmation) and `scripts/send.py` (mock that refuses unapproved files)
4. Audit log `output/audit_log.jsonl` for every run
5. Tests in `tests/` for every case listed in SPEC.md, then run `python -m unittest discover tests`

Rules: Python standard library only, no network, all client-facing text in German (Sie-Form).
Never run `approve.py` yourself.

When done:
- Run the skill once end to end on `sample-data/pulswerk/` (onboarding + weekly report)
- Show me the checklist summary (it should show 1 blocker: Bonn has no calendar) and the alerts in the report (Bonn should trigger them)
- Try `scripts/send.py` on a draft and show that it is refused
- Write a short `DEMO_COMMANDS.md` with the exact commands to run the demo
