#!/usr/bin/env python3
"""Build the Testmonat onboarding checklist from a payment event + client intake.

Usage:
    python3 scripts/onboarding.py --payment <payment.json> --intake <client_intake.json>
        [--output-dir output] [--start YYYY-MM-DD]

Writes drafts only (output/<client_id>/drafts/onboarding_checklist.{md,json}).
Stops with exit code 1 and writes no checklist if the input is invalid.
"""

import argparse
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from tm_common import (
    DEFAULT_OUTPUT_DIR,
    DRAFT_STATUS,
    TEMPLATES_DIR,
    ValidationError,
    append_audit,
    fail,
    fill_template,
    fmt_date,
    fmt_eur,
    load_json,
    rel_path,
)

ACTION = "onboarding"
REQUIRED_PACKAGE = "testmonat"
TRIAL_DAYS = 30
MIDPOINT_DAYS = 15

# Ad concepts used to draft 6-8 ads, assigned round-robin over the locations.
AD_CONCEPTS = [
    ("Erstes Training gratis", "Single Image"),
    ("Studio-Tour in 30 Sekunden", "Video (Reel)"),
    ("Mitglied erzählt (Testimonial)", "Video"),
    ("Kurse im Überblick", "Carousel"),
    ("Körperanalyse inklusive", "Single Image"),
    ("Echte Menschen statt Fitness-Klischee", "Video (Reel)"),
    ("Training nach Feierabend", "Carousel"),
    ("In 60 Minuten zum eigenen Trainingsplan", "Single Image"),
]
MIN_ADS, MAX_ADS, ADS_PER_LOCATION = 6, 8, 2


# --- Validation --------------------------------------------------------------

def validate(payment: dict, intake: dict) -> dict:
    """Return the checkout session object, or raise ValidationError."""
    if payment.get("type") != "checkout.session.completed":
        raise ValidationError(
            f"Unerwarteter Ereignistyp „{payment.get('type')}“ – erwartet wird checkout.session.completed.",
            f"Unexpected event type '{payment.get('type')}', expected checkout.session.completed.",
        )
    session = (payment.get("data") or {}).get("object") or {}
    meta = session.get("metadata") or {}

    status = session.get("payment_status")
    if status != "paid":
        raise ValidationError(
            f"Zahlung ist nicht abgeschlossen (payment_status = „{status}“). Ohne bezahlte Zahlung wird keine Checkliste erstellt.",
            f"Payment is not completed (payment_status = '{status}'). No checklist is created without a paid payment.",
        )

    package = meta.get("package")
    if package != REQUIRED_PACKAGE:
        raise ValidationError(
            f"Falsches Paket „{package}“ – dieser Ablauf gilt nur für das Paket „{REQUIRED_PACKAGE}“.",
            f"Wrong package '{package}'; this flow only handles package '{REQUIRED_PACKAGE}'.",
        )

    for field in ("client_id", "company"):
        if not intake.get(field):
            raise ValidationError(
                f"Pflichtfeld „{field}“ fehlt im Kunden-Intake.",
                f"Required field '{field}' is missing in the client intake.",
            )
    locations = intake.get("locations")
    if not isinstance(locations, list) or not locations:
        raise ValidationError(
            "Im Kunden-Intake sind keine Standorte angegeben.",
            "The client intake lists no locations.",
        )
    for i, loc in enumerate(locations, 1):
        for field in ("id", "name"):
            if not loc.get(field):
                raise ValidationError(
                    f"Standort {i}: Pflichtfeld „{field}“ fehlt im Kunden-Intake.",
                    f"Location {i}: required field '{field}' is missing in the client intake.",
                )

    if meta.get("client_id") != intake["client_id"]:
        raise ValidationError(
            f"client_id passt nicht: Zahlung „{meta.get('client_id')}“, Intake „{intake['client_id']}“.",
            f"client_id mismatch: payment '{meta.get('client_id')}', intake '{intake['client_id']}'.",
        )

    try:
        paid_locations = int(meta.get("locations"))
    except (TypeError, ValueError):
        raise ValidationError(
            f"Anzahl der Standorte in der Zahlung ist ungültig: „{meta.get('locations')}“.",
            f"Number of locations in the payment is invalid: '{meta.get('locations')}'.",
        )
    if paid_locations != len(locations):
        raise ValidationError(
            f"Anzahl der Standorte passt nicht: bezahlt {paid_locations}, im Intake {len(locations)}.",
            f"Location count mismatch: paid for {paid_locations}, intake lists {len(locations)}.",
        )
    return session


# --- Checklist ---------------------------------------------------------------

def _item(section, task, owner, status, note=""):
    return {"section": section, "task": task, "owner": owner, "status": status, "note": note}


def _required(value, section, task, owner, ok_note, missing_note):
    """Item that is done if the value exists, else a BLOCKER."""
    if value:
        return _item(section, task, owner, "erledigt", ok_note)
    return _item(section, task, owner, "BLOCKER", missing_note)


def _budget_split(total_eur: float, locations: list) -> list:
    """Equal split in whole cents; the last location gets the rounding remainder."""
    cents = round(total_eur * 100)
    share = cents // len(locations)
    split = [share] * len(locations)
    split[-1] += cents - share * len(locations)
    return [(loc, c / 100) for loc, c in zip(locations, split)]


def _parse_budget(meta):
    try:
        value = float(meta.get("monthly_ad_budget_eur"))
        return value if value > 0 else None
    except (TypeError, ValueError):
        return None


def build_checklist(payment: dict, intake: dict, start: date | None = None) -> dict:
    session = validate(payment, intake)
    meta = session["metadata"]
    tracking = intake.get("tracking") or {}
    contact = intake.get("contact") or {}
    offer = intake.get("offer") or {}
    report = intake.get("report") or {}
    locations = intake["locations"]

    paid_date = datetime.fromisoformat(payment["created"].replace("Z", "+00:00")).date()
    amount = session.get("amount_total", 0) / 100
    start = start or paid_date
    end = start + timedelta(days=TRIAL_DAYS)
    budget = _parse_budget(meta)

    items = []

    # 1. Vertrag & Datenschutz
    s = "Vertrag & Datenschutz"
    items.append(_item(s, "Zahlung eingegangen", "Agent", "erledigt",
                       f"{fmt_eur(amount)} am {fmt_date(paid_date)} ({session.get('id', '–')})"))
    if contact.get("email"):
        items.append(_item(s, "AVV (Auftragsverarbeitungsvertrag) unterzeichnet", "Kunde", "offen",
                           f"AVV an {contact.get('name', 'Ansprechperson')} ({contact['email']}) senden "
                           "und unterzeichnet zurückerhalten"))
    else:
        items.append(_item(s, "AVV (Auftragsverarbeitungsvertrag) unterzeichnet", "Kunde", "BLOCKER",
                           "Keine Kontakt-E-Mail im Intake – AVV kann nicht versendet werden"))
    items.append(_item(s, "NDA unterzeichnet", "Team", "offen", "Nur falls vom Kunden gewünscht"))

    # 2. Zugänge
    s = "Zugänge"
    items.append(_item(s, "Partnerzugriff im Meta Business Manager", "Kunde", "offen",
                       "Agentur als Partner hinzufügen (Werbekonto + Pixel freigeben)"))
    items.append(_required(tracking.get("meta_ad_account_id"), s, "Meta-Werbekonto-ID liegt vor", "Kunde",
                           f"{tracking.get('meta_ad_account_id')}", "Keine Werbekonto-ID im Intake"))
    items.append(_required(tracking.get("meta_pixel_id"), s, "Meta-Pixel-ID liegt vor", "Kunde",
                           f"{tracking.get('meta_pixel_id')}", "Keine Pixel-ID im Intake"))
    if tracking.get("google_ads_customer_id"):
        items.append(_item(s, "Google Ads (optional)", "Kunde", "erledigt", tracking["google_ads_customer_id"]))
    else:
        items.append(_item(s, "Google Ads (optional)", "Kunde", "offen",
                           "Optional – keine Kunden-ID angegeben, kein Blocker"))
    items.append(_required(tracking.get("consent_tool"), s, "Consent-Tool bekannt", "Kunde",
                           f"{tracking.get('consent_tool')}", "Kein Consent-Tool im Intake – Tracking nicht DSGVO-konform möglich"))

    # 3. Pro Standort
    offer_text = None
    if offer.get("name"):
        parts = [offer["name"]]
        if offer.get("duration_min"):
            parts[0] += f" ({offer['duration_min']} Min.)"
        if offer.get("includes"):
            parts.append(offer["includes"])
        offer_text = ": ".join(parts)
    for loc in locations:
        s = f"Standort {loc['name']}"
        has_cal = bool(loc.get("calendar_id"))
        items.append(_required(loc.get("calendar_id"), s, "Kalender verbunden", "Kunde",
                               f"{loc.get('calendar_id')}",
                               "Keine calendar_id im Intake – ohne Kalender keine Buchungen, Go-Live für diesen Standort nicht möglich"))
        items.append(_item(s, "Buchungsseite eingerichtet", "Agent", "offen", f"/probetraining/{loc['id']}"))
        if offer_text:
            items.append(_item(s, "Angebotstext erstellt", "Agent", "offen",
                               f"Entwurf: {offer_text} – {loc.get('address', loc['name'])}"))
        else:
            items.append(_item(s, "Angebotstext erstellt", "Agent", "BLOCKER", "Kein Angebot im Intake"))
        items.append(_item(s, "Testbuchung durchgeführt", "Team", "offen",
                           "" if has_cal else "Erst möglich, wenn der Kalender verbunden ist"))

    # 4. Tracking
    s = "Tracking"
    items.append(_item(s, "UTM-Schema festgelegt", "Agent", "offen",
                       "utm_source=facebook · utm_medium=paid_social · utm_campaign=TM | <standort> | Probetraining"))
    items.append(_item(s, "Meta-Events „Lead“ und „Schedule“ eingerichtet", "Team", "offen",
                       f"Pixel {tracking.get('meta_pixel_id') or '–'}"))
    items.append(_item(s, "Consent-Check", "Team", "offen",
                       f"Pixel feuert erst nach Einwilligung ({tracking.get('consent_tool') or 'Consent-Tool fehlt'})"))
    for loc in locations:
        items.append(_item(s, f"Testkonversion {loc['name']}", "Team", "offen",
                           "" if loc.get("calendar_id") else "Erst möglich, wenn der Kalender verbunden ist"))

    # 5. Anzeigen
    s = "Anzeigen"
    n_ads = max(MIN_ADS, min(MAX_ADS, ADS_PER_LOCATION * len(locations)))
    ads = []
    for i in range(n_ads):
        loc = locations[i % len(locations)]
        hook, fmt = AD_CONCEPTS[i]
        ads.append({"hook": hook, "format": fmt, "location": loc["id"]})
        items.append(_item(s, f"Anzeige {i + 1}: „{hook}“ · {fmt} · {loc['name']}", "Team", "offen",
                           "Entwurf – wartet auf Freigabe"))

    # 6. Go-Live-Checks (blocker count is filled in after all items exist)
    s = "Go-Live-Checks"
    golive_blockers = _item(s, "Alle Blocker gelöst", "Team", "offen", "")
    items.append(golive_blockers)
    if budget:
        split = _budget_split(budget, locations)
        split_note = f"{fmt_eur(budget)}/Monat: " + ", ".join(f"{loc['name']} {fmt_eur(v)}" for loc, v in split)
        items.append(_item(s, "Budget pro Standort aufgeteilt", "Agent", "offen", split_note))
    else:
        split = []
        items.append(_item(s, "Budget pro Standort aufgeteilt", "Agent", "BLOCKER",
                           "Kein gültiges monthly_ad_budget_eur in der Zahlung"))
    items.append(_item(s, "Menschliche Freigabe für Go-Live", "Team", "offen",
                       "Erst nach Freigabe der Anzeigen und dieser Checkliste"))

    # 7. Testmonat-Zeitplan
    s = "Testmonat-Zeitplan"
    items.append(_item(s, "Startdatum", "Team", "offen",
                       f"{fmt_date(start)}" + (" (vorläufig = Zahlungsdatum)" if start == paid_date else "")))
    items.append(_item(s, "Enddatum", "Team", "offen", f"{fmt_date(end)} (Start + {TRIAL_DAYS} Tage)"))
    recipients = report.get("recipients") or []
    if report.get("weekday") and recipients:
        items.append(_item(s, "Wochenbericht", "Agent", "offen",
                           f"Jeden {report['weekday']} an {', '.join(recipients)}"))
    else:
        items.append(_item(s, "Wochenbericht", "Agent", "BLOCKER",
                           "Berichtstag oder Empfänger fehlen im Intake"))
    items.append(_item(s, "Halbzeit-Review", "Team", "offen", fmt_date(start + timedelta(days=MIDPOINT_DAYS))))
    items.append(_item(s, "Abschluss-Review", "Team", "offen", fmt_date(end)))

    for i, it in enumerate(items, 1):
        it["id"] = i

    blockers = [it for it in items if it["status"] == "BLOCKER"]
    golive_blockers["note"] = (f"Noch {len(blockers)} Blocker offen (siehe oben)" if blockers
                               else "Keine Blocker – Go-Live nach Freigabe möglich")
    done = sum(1 for it in items if it["status"] == "erledigt")

    return {
        "status": DRAFT_STATUS.removeprefix("Status: "),
        "client_id": intake["client_id"],
        "company": intake["company"],
        "summary": {"done": done, "total": len(items), "blockers": len(blockers)},
        "payment": {"session_id": session.get("id"), "amount_eur": amount,
                    "currency": session.get("currency"), "paid_date": paid_date.isoformat()},
        "schedule": {"start": start.isoformat(), "end": end.isoformat(),
                     "midpoint_review": (start + timedelta(days=MIDPOINT_DAYS)).isoformat(),
                     "report_weekday": report.get("weekday")},
        "budget_split_eur": {loc["id"]: v for loc, v in split},
        "ads": ads,
        "items": items,
    }


BLOCKER_MARK = "⛔ **BLOCKER**"


def _md_text(text) -> str:
    """Escape characters that Markdown would swallow (e.g. '<standort>' as an HTML tag)."""
    # " · " separates task / owner / note in a line, so it must not appear inside a field.
    return str(text).replace("<", "\\<").replace("\n", " ").replace(" · ", ", ")


def _checklist_line(it: dict) -> str:
    box = "[x]" if it["status"] == "erledigt" else "[ ]"
    prefix = f"{BLOCKER_MARK} " if it["status"] == "BLOCKER" else ""
    parts = [_md_text(it["task"]), it["owner"]] + ([_md_text(it["note"])] if it["note"] else [])
    return f"- {box} {prefix}" + " · ".join(parts)


def render_markdown(cl: dict, md_path_hint: str) -> str:
    template = (TEMPLATES_DIR / "onboarding_checklist.template.de.md").read_text(encoding="utf-8")
    sections = {}  # insertion order = checklist order
    for it in cl["items"]:
        sections.setdefault(it["section"], []).append(it)
    sections_md = "\n\n".join(
        f"## {name}\n" + "\n".join(_checklist_line(it) for it in items) for name, items in sections.items()
    )
    blockers = [it for it in cl["items"] if it["status"] == "BLOCKER"]
    blocker_list = "\n".join(
        f"- {BLOCKER_MARK} {_md_text(it['section'])} – {_md_text(it['task'])} · {it['owner']} · {_md_text(it['note'])}"
        for it in blockers
    ) or "Keine Blocker."
    n_ads = len(cl["ads"])
    pending = "\n".join([
        f"- Diese Checkliste – Freigabe durch einen Menschen: `python3 scripts/approve.py {md_path_hint}`",
        f"- {n_ads} Anzeigenentwürfe (Bereich „Anzeigen“)",
        "- Go-Live – erst wenn alle Blocker gelöst sind",
    ])
    sched = cl["schedule"]
    return fill_template(template, {
        "company": cl["company"],
        "done": cl["summary"]["done"],
        "total": cl["summary"]["total"],
        "blockers": cl["summary"]["blockers"],
        "amount": fmt_eur(cl["payment"]["amount_eur"]),
        "paid_date": fmt_date(date.fromisoformat(cl["payment"]["paid_date"])),
        "start": fmt_date(date.fromisoformat(sched["start"])),
        "end": fmt_date(date.fromisoformat(sched["end"])),
        "sections": sections_md,
        "blocker_list": blocker_list,
        "pending_approvals": pending,
    })


def run(payment_path, intake_path, output_dir=DEFAULT_OUTPUT_DIR, start: date | None = None):
    """Validate, build and write the checklist. Returns (md_path, json_path, checklist)."""
    output_dir = Path(output_dir)
    payment = load_json(payment_path)
    intake = load_json(intake_path)
    cl = build_checklist(payment, intake, start)

    drafts = output_dir / cl["client_id"] / "drafts"
    drafts.mkdir(parents=True, exist_ok=True)
    md_path = drafts / "onboarding_checklist.md"
    json_path = drafts / "onboarding_checklist.json"
    md_path.write_text(render_markdown(cl, rel_path(md_path)), encoding="utf-8")
    json_path.write_text(json.dumps(cl, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    append_audit(output_dir, ACTION, [payment_path, intake_path], [md_path, json_path], "draft_created",
                 {"client_id": cl["client_id"], **cl["summary"]})
    return md_path, json_path, cl


def main():
    ap = argparse.ArgumentParser(description="Build the Testmonat onboarding checklist (draft only).")
    ap.add_argument("--payment", required=True)
    ap.add_argument("--intake", required=True)
    ap.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    ap.add_argument("--start", help="Trial start date YYYY-MM-DD (default: payment date)")
    args = ap.parse_args()

    try:
        start = date.fromisoformat(args.start) if args.start else None
    except ValueError:
        fail(ValidationError(f"Ungültiges Startdatum „{args.start}“ (Format JJJJ-MM-TT).",
                             f"Invalid start date '{args.start}' (expected YYYY-MM-DD)."),
             args.output_dir, ACTION, [args.payment, args.intake])
    try:
        md_path, json_path, cl = run(args.payment, args.intake, args.output_dir, start)
    except ValidationError as err:
        fail(err, args.output_dir, ACTION, [args.payment, args.intake])

    s = cl["summary"]
    print(f"Draft written: {md_path}")
    print(f"Draft written: {json_path}")
    print(f"Fortschritt: {s['done']} von {s['total']} Punkten erledigt · {s['blockers']} Blocker")
    for it in cl["items"]:
        if it["status"] == "BLOCKER":
            print(f"  BLOCKER: {it['section']} – {it['task']} ({it['owner']}): {it['note']}")


if __name__ == "__main__":
    main()
