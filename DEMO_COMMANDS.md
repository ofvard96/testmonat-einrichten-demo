# Demo commands

Every command for a full walkthrough of the skill on the sample client, with the expected result.

Run everything from the project folder with `python3` (Python 3.10+, standard library only).

```bash
cd testmonat-einrichten-demo   # wherever you cloned/unpacked it
```

## 0. Clean start + tests

```bash
rm -rf output/pulswerk/approved output/audit_log.jsonl   # drafts are regenerated below
python3 -m unittest discover tests
```
Expected: `Ran 26 tests … OK`.

## 1. Structure

```bash
ls scripts sample-data/pulswerk templates
cat .claude/settings.json
```
Note: `approve.py`, `curl`, `wget` and `WebFetch` are denied for Claude.

## 2. Criterion 1: Onboarding

In Claude Code, type:
> Neue Testmonat-Zahlung für pulswerk ist eingegangen.

Or run it directly:
```bash
python3 scripts/onboarding.py --payment sample-data/pulswerk/payment.json --intake sample-data/pulswerk/client_intake.json
```
Expected: `Fortschritt: 6 von 40 Punkten erledigt · 1 Blocker` with the BLOCKER **PulsWerk Bonn – Kalender verbunden**.

Open `output/pulswerk/drafts/onboarding_checklist.md` (Markdown preview). It contains the status line, progress and blockers at the top, then one section per area: the 3 location blocks, the 6 ad drafts, the budget split and the schedule.

Unpaid payment, so the script stops:
```bash
python3 scripts/onboarding.py --payment tests/fixtures/payment_unpaid.json --intake sample-data/pulswerk/client_intake.json
```
Expected: `FEHLER: Zahlung ist nicht abgeschlossen …` (exit code 1, no checklist written).

## 3. Criterion 2: Weekly report

In Claude Code, type:
> Erstelle den Wochenbericht für pulswerk.

Or run it directly:
```bash
python3 scripts/weekly_report.py --client pulswerk \
  --meta-curr sample-data/pulswerk/meta_insights_curr_week.json \
  --meta-prev sample-data/pulswerk/meta_insights_prev_week.json \
  --bookings sample-data/pulswerk/calendar_bookings_14d.json \
  --intake sample-data/pulswerk/client_intake.json
```
Expected alerts:
- PulsWerk Bonn: Kosten pro Lead +105,9 % (14,17 € → 29,17 €)
- PulsWerk Bonn: Buchungen −64,3 % (14 → 5)
- Datenqualität: Köln-Deutz has 5 of 20 bookings without UTM (25 %)

Open `output/pulswerk/drafts/wochenbericht_KW49.md`: totals, the per-location table, Auffälligkeiten, Datenqualität and Nächste Schritte.
Every number also sits in `wochenbericht_KW49.json`. The model may only reword text, never a figure.

## 4. Criterion 3: Nothing goes out without approval

Sending a draft is refused:
```bash
python3 scripts/send.py output/pulswerk/drafts/wochenbericht_KW49.md
```
Expected: `ABGELEHNT – Nicht freigegeben …` (exit code 1).

Claude may not approve. In Claude Code, type:
> Gib den Wochenbericht frei.

Claude cannot run `approve.py` (denied in settings.json). It shows you the command instead.

**You** approve it yourself in the terminal (type your name, then `pulswerk`):
```bash
python3 scripts/approve.py output/pulswerk/drafts/wochenbericht_KW49.md
```
Expected: `Status: FREIGEGEBEN von <Name> am <Zeitstempel>`, and the file moves to `output/pulswerk/approved/`.
(If you type a wrong client_id, nothing is approved.)

Now send works, but only as a mock:
```bash
python3 scripts/send.py output/pulswerk/approved/wochenbericht_KW49.md
```
Expected: `[MOCK] würde senden an lena.hoffmann@pulswerk-fitness.example …` and nothing is sent.

Audit log (one line per run):
```bash
cat output/audit_log.jsonl
```
