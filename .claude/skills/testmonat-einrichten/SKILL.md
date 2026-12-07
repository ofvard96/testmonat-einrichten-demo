---
name: testmonat-einrichten
description: Sets up a new client's Testmonat (trial month) after payment. Builds the onboarding checklist from a payment + client intake, and drafts the German weekly report from Meta Ads + calendar data. Use when a Testmonat payment comes in, or when a weekly report for a Testmonat client is due. Produces drafts only; never sends anything.
---

# testmonat-einrichten

## When to use
- A new `checkout.session.completed` payment with `metadata.package == "testmonat"` comes in → **Onboarding**
- A Testmonat client's weekly report is due → **Wochenbericht**

## Golden rule
You produce **drafts only**. You never send, publish or approve anything, and you never run `scripts/approve.py`.
At the end, always tell the user which drafts are waiting and the exact command *they* run to approve them.

## Workflow A: Onboarding
1. Run `python3 scripts/onboarding.py --payment <payment.json> --intake <client_intake.json>`
2. If it stops with a validation error: explain the problem in plain words and stop. Do not fix the data yourself.
3. Read the generated checklist. Summarise for the user: progress, every BLOCKER, and who needs to act (Team or Kunde).
4. Point to the drafts in `output/<client_id>/drafts/` and the approval command.

## Workflow B: Wochenbericht
1. Run `python3 scripts/weekly_report.py --client <client_id> --meta-curr <file> --meta-prev <file> --bookings <file> --intake <file>`
2. The script computes every number and fills the template. You may improve the wording of the
   "Zusammenfassung" and "Nächste Schritte" sections **only**. Never change a number.
3. German, Sie-Form, short sentences, no hype.
4. Name the alerts first, then point to the draft and the approval command.

## Output format for the user (chat)
- 3–5 lines: what was created, blockers/alerts, next human action
- Paths to the drafts
- `Zur Freigabe: python3 scripts/approve.py <pfad>` (for the human to run)
