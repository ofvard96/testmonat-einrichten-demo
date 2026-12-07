# Spec: Claude Code skill "testmonat-einrichten"

## Acceptance criteria (from the trial brief)
1. A sample payment produces a **complete onboarding checklist**.
2. Sample Meta and calendar data produce a **weekly report draft in German**.
3. **Nothing goes out without approval.**
4. A short walkthrough video is available on request.

---

## Part 1: Onboarding checklist

**Input:** `sample-data/<client>/payment.json` (Stripe-style `checkout.session.completed`) + `client_intake.json`

**Validation first (stop with a clear German + English error message if any fails):**
- `payment_status == "paid"`
- `metadata.package == "testmonat"`
- `metadata.client_id` matches `client_intake.client_id`
- number of locations in metadata matches `client_intake.locations`

**Output:** `output/<client_id>/onboarding_checklist.md` (+ the same data as `onboarding_checklist.json`)

Checklist sections. Each item has: owner (`Agent` / `Team` / `Kunde`), status (`offen` / `erledigt` / `BLOCKER`), and a note.
1. Vertrag & Datenschutz: payment received (amount, date), AVV/DPA signed, NDA
2. Zugänge: Meta Business Manager partner access, ad account, pixel ID, Google Ads (optional), consent tool
3. Pro Standort (one block per location): calendar connected, booking page (slug e.g. `/probetraining/koeln-ehrenfeld`), offer text, test booking done
4. Tracking: UTM scheme, Meta events (Lead, Schedule), consent check, test conversion per location
5. Anzeigen: 6–8 ad drafts across locations (hook, format, location), each waiting for approval
6. Go-Live-Checks: all blockers resolved, budget split per location (from `monthly_ad_budget_eur`), human approval
7. Testmonat-Zeitplan: start date, end date (+30 days), weekly report day, mid-month review, final review

**Pre-go-live checks:** any missing required field becomes a `BLOCKER`.
The sample client deliberately has **no `calendar_id` for Bonn**, so the checklist must show one blocker there.
A summary line at the top shows: `X von Y Punkten erledigt · Z Blocker`.

## Part 2: Weekly report (German)

**Input:** `meta_insights_curr_week.json`, `meta_insights_prev_week.json`, `calendar_bookings_14d.json`, `client_intake.json`

**Output:** `output/<client_id>/wochenbericht_<KW>.md`, using `templates/wochenbericht.template.de.md`

Per location and in total, current vs. previous week:
- Ausgaben (€), Leads, Kosten pro Lead (CPL), Buchungen (Probetraining), Kosten pro Buchung, Show-Rate
- Change vs. previous week in %

**Alerts ("Auffälligkeiten")**, with thresholds kept in one config dict:
- CPL up > 30% vs. previous week
- Buchungen down > 30%
- Show-Rate below 60% (only count appointments that have already taken place)
- Bookings without tracking/UTM above 15% → data quality note

On the sample data, **Bonn must trigger the alerts** (leads and bookings dropped sharply).

Tone: short, clear, Sie-Form, no marketing fluff. Close with 2–3 concrete next steps that follow from the numbers. The script computes all numbers; the language model may only phrase the text, never change a figure.

## Part 3: Approval gate
- All outputs are written to `output/<client_id>/drafts/` with a header `Status: ENTWURF – nicht freigegeben`.
- `scripts/approve.py <file>`: asks the human to type the client_id to confirm. Then it moves the file to
  `output/<client_id>/approved/`, sets `Status: FREIGEGEBEN von <name> am <timestamp>` and logs it in `audit_log.jsonl`.
- `scripts/send.py` (mock): refuses anything that is not in `approved/`. Even then it only prints
  "würde senden an …" and never sends anything.
- `.claude/settings.json` denies Claude from running `approve.py`, `curl` and `wget`.

## Tests (`tests/`)
- unpaid payment → stops, writes no checklist (`fixtures/payment_unpaid.json`)
- wrong package → stops (`fixtures/payment_wrong_package.json`)
- sample client → exactly 1 blocker (Bonn calendar); complete intake fixture → 0 blockers
- report totals match a hand calculation from the sample data
- Bonn triggers the CPL alert
- `send.py` on a draft → refused
