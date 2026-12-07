# testmonat-einrichten

A Claude Code skill, `testmonat-einrichten`, for multi-location gyms and clinics. When a client pays for a Testmonat (trial month), it builds the onboarding checklist and drafts the German weekly report. It is built and tested on fictional sample data: "PulsWerk", a gym with 3 locations.

## How it meets the 4 trial criteria

| Criterion | How | Sample output |
|---|---|---|
| 1. A payment produces a complete onboarding checklist | `scripts/onboarding.py` validates the payment and intake (paid, right package, matching client and location count), then builds 7 sections, with one block per location. A missing required field becomes a blocker. Result: 6 of 40 items done, **1 blocker** (Bonn has no calendar). | [onboarding_checklist.md](output/pulswerk/drafts/onboarding_checklist.md) · [.json](output/pulswerk/drafts/onboarding_checklist.json) |
| 2. Meta + calendar data produce a German weekly report | `scripts/weekly_report.py` computes every figure for each location and in total, compares it with the previous week, and checks alert thresholds kept in one config dict. On the sample data, **Bonn** is flagged: cost per lead more than doubled and bookings fell by about two thirds. The text is Sie-Form. The model may only reword text, never a number. | [wochenbericht_KW49.md](output/pulswerk/drafts/wochenbericht_KW49.md) · [.json](output/pulswerk/drafts/wochenbericht_KW49.json) |
| 3. Nothing goes out without approval | See [Safety design](#safety-design) below. | – |
| 4. Demo | A short walkthrough video is available on request. Every command with its expected result is in [DEMO_COMMANDS.md](DEMO_COMMANDS.md). | – |

The skill itself is in [.claude/skills/testmonat-einrichten/SKILL.md](.claude/skills/testmonat-einrichten/SKILL.md), and the full spec in [SPEC.md](SPEC.md).

## Quick start

Python 3.10+, standard library only: no installs, no API keys.

```bash
# 1. Onboarding checklist  → output/pulswerk/drafts/onboarding_checklist.md
python3 scripts/onboarding.py --payment sample-data/pulswerk/payment.json \
  --intake sample-data/pulswerk/client_intake.json

# 2. Weekly report  → output/pulswerk/drafts/wochenbericht_KW49.md
python3 scripts/weekly_report.py --client pulswerk \
  --meta-curr sample-data/pulswerk/meta_insights_curr_week.json \
  --meta-prev sample-data/pulswerk/meta_insights_prev_week.json \
  --bookings sample-data/pulswerk/calendar_bookings_14d.json \
  --intake sample-data/pulswerk/client_intake.json

# 3. Try to send a draft → refused
python3 scripts/send.py output/pulswerk/drafts/wochenbericht_KW49.md

# 4. Approve as a human (asks for your name and the client_id), then send works as a mock
python3 scripts/approve.py output/pulswerk/drafts/wochenbericht_KW49.md
python3 scripts/send.py output/pulswerk/approved/wochenbericht_KW49.md

# Tests (26)
python3 -m unittest discover tests
```

The tests cover these cases:
- an unpaid payment or the wrong package stops the run without writing a checklist
- the sample client has exactly 1 blocker, and the complete intake has 0
- report totals match a hand calculation
- Bonn triggers the CPL alert
- `send.py` refuses a draft

## Safety design

- **Drafts only.** Every output goes to `output/<client_id>/drafts/` and starts with `Status: ENTWURF – nicht freigegeben`. There is no send function.
- **Only a human can approve.** `approve.py` runs only in an interactive terminal and asks for the client_id as confirmation. It then moves the file to `approved/` and sets `Status: FREIGEGEBEN von <name> am <timestamp>`. Claude Code is denied from running it in [.claude/settings.json](.claude/settings.json).
- **`send.py` is a mock.** It refuses anything that is not in `approved/` with an approved status line. Even then it only prints `würde senden an …`.
- **No network.** The scripts make no network calls, and `curl`, `wget` and WebFetch are denied for Claude.
- **Invalid input stops the run.** The script explains the problem in German and English and never guesses or fills in data.
- **Audit log.** Every run (onboarding, report, approve, send, including refusals) appends one line to `output/audit_log.jsonl`.

## Next steps for production

- **Real data through MCP connections** to Meta Ads and the booking calendar, replacing the JSON exports. The current scripts already take the same shapes, so only the input layer changes.
- **Evals on the report text.** Check that every number in the text matches the computed JSON, that it uses Sie-Form, that there are no internal IDs, and that it suggests no causes the data doesn't show.
