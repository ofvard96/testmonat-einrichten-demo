#!/usr/bin/env python3
"""Draft the German weekly report from Meta Ads insights + calendar bookings.

Usage:
    python3 scripts/weekly_report.py --client <client_id> --meta-curr <file> --meta-prev <file>
        --bookings <file> --intake <file> [--output-dir output] [--as-of ISO] [--sender NAME]

The script computes every number. A language model may rephrase the
"Zusammenfassung" and "Nächste Schritte" sections, but never a figure.

Definitions:
- A booking belongs to the week in which it was created (created_at).
- "Buchungen" = bookings created in the week, excluding cancelled ones.
- Show-Rate = showed / (showed + no_show), counting only appointments that
  took place before --as-of (default: the bookings export timestamp).
- A booking is "untracked" if it has no tracking object or no utm_source.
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
    fmt_delta_pct,
    fmt_delta_pp,
    fmt_eur,
    fmt_int,
    fmt_pct,
    load_json,
    md_cell,
)

ACTION = "weekly_report"

# All alert thresholds in one place.
ALERT_THRESHOLDS = {
    "cpl_increase_pct": 30.0,        # CPL up more than this vs. previous week
    "bookings_decrease_pct": 30.0,   # bookings down more than this vs. previous week
    "min_show_rate_pct": 60.0,       # show-rate below this (past appointments only)
    "min_past_appointments": 5,      # ignore show-rate below this sample size
    "max_untracked_share_pct": 15.0, # bookings without tracking/UTM above this -> data quality note
    "min_leads_best_ad": 5,          # min. leads for an ad to be named as "best ad" in next steps
}
MAX_NEXT_STEPS = 3
TOTAL_KEY = "_total"


# --- Parsing & validation ----------------------------------------------------

def _location_from_campaign(name: str) -> str | None:
    parts = [p.strip() for p in (name or "").split("|")]
    return parts[1] if len(parts) >= 3 and parts[0] == "TM" else None


def _week_range(meta: dict, label: str) -> tuple[date, date]:
    rows = meta.get("data")
    if not isinstance(rows, list) or not rows:
        raise ValidationError(f"Meta-Daten ({label}) enthalten keine Zeilen.",
                              f"Meta insights ({label}) contain no rows.")
    ranges = {(r.get("date_start"), r.get("date_stop")) for r in rows}
    if len(ranges) != 1:
        raise ValidationError(f"Meta-Daten ({label}) umfassen mehrere Zeiträume: {sorted(ranges)}.",
                              f"Meta insights ({label}) cover several date ranges: {sorted(ranges)}.")
    start, stop = (date.fromisoformat(d) for d in ranges.pop())
    if (stop - start).days != 6:
        raise ValidationError(f"Meta-Daten ({label}) umfassen keine volle Woche ({start} – {stop}).",
                              f"Meta insights ({label}) do not cover exactly one week ({start} – {stop}).")
    return start, stop


def _leads(row: dict) -> int:
    return sum(int(a.get("value", 0)) for a in row.get("actions") or [] if a.get("action_type") == "lead")


def validate(client_id, intake, meta_curr, meta_prev, bookings):
    if intake.get("client_id") != client_id:
        raise ValidationError(
            f"client_id passt nicht: angefragt „{client_id}“, Intake „{intake.get('client_id')}“.",
            f"client_id mismatch: requested '{client_id}', intake '{intake.get('client_id')}'.")
    if not (intake.get("contact") or {}).get("name"):
        raise ValidationError("Kontaktname fehlt im Kunden-Intake.", "Contact name is missing in the client intake.")
    locations = intake.get("locations") or []
    if not locations:
        raise ValidationError("Im Kunden-Intake sind keine Standorte angegeben.", "The client intake lists no locations.")

    curr = _week_range(meta_curr, "aktuelle Woche")
    prev = _week_range(meta_prev, "Vorwoche")
    if prev[0] != curr[0] - timedelta(days=7):
        raise ValidationError(
            f"Die Vorwoche ({prev[0]}) liegt nicht direkt vor der aktuellen Woche ({curr[0]}).",
            f"Previous week ({prev[0]}) does not directly precede the current week ({curr[0]}).")

    known = {loc["id"] for loc in locations}
    for label, meta in (("aktuelle Woche", meta_curr), ("Vorwoche", meta_prev)):
        for row in meta["data"]:
            loc = _location_from_campaign(row.get("campaign_name"))
            if loc not in known:
                raise ValidationError(
                    f"Kampagne „{row.get('campaign_name')}“ ({label}) gehört zu keinem bekannten Standort.",
                    f"Campaign '{row.get('campaign_name')}' ({label}) does not map to a known location.")
    if not isinstance(bookings.get("bookings"), list) or not bookings.get("exported_at"):
        raise ValidationError("Buchungsdatei ist unvollständig (bookings / exported_at fehlen).",
                              "Bookings file is incomplete (bookings / exported_at missing).")
    for b in bookings["bookings"]:
        if b.get("location_id") not in known:
            raise ValidationError(
                f"Buchung {b.get('booking_id')} gehört zu unbekanntem Standort „{b.get('location_id')}“.",
                f"Booking {b.get('booking_id')} belongs to unknown location '{b.get('location_id')}'.")
    return curr, prev


# --- Metrics -----------------------------------------------------------------

def _ratio(a, b):
    return a / b if b else None


def _is_untracked(b: dict) -> bool:
    t = b.get("tracking")
    return not t or not t.get("utm_source")


def week_metrics(meta: dict, bookings: list, week: tuple[date, date], as_of: datetime, location_ids: list) -> dict:
    """Return {location_id | TOTAL_KEY: metrics} for one week."""
    start, stop = week
    buckets = {loc: {"spend": 0.0, "leads": 0, "bookings": 0, "cancelled": 0, "showed": 0,
                     "no_show": 0, "all_bookings": 0, "untracked": 0}
               for loc in [*location_ids, TOTAL_KEY]}

    for row in meta["data"]:
        loc = _location_from_campaign(row["campaign_name"])
        for key in (loc, TOTAL_KEY):
            buckets[key]["spend"] += float(row.get("spend", 0))
            buckets[key]["leads"] += _leads(row)

    for b in bookings:
        created = datetime.fromisoformat(b["created_at"]).date()
        if not (start <= created <= stop):
            continue
        for key in (b["location_id"], TOTAL_KEY):
            m = buckets[key]
            m["all_bookings"] += 1
            m["untracked"] += _is_untracked(b)
            if b.get("status") == "cancelled":
                m["cancelled"] += 1
                continue
            m["bookings"] += 1
            if datetime.fromisoformat(b["appointment_at"]) <= as_of:
                if b.get("status") == "showed":
                    m["showed"] += 1
                elif b.get("status") == "no_show":
                    m["no_show"] += 1

    for m in buckets.values():
        m["spend"] = round(m["spend"], 2)
        m["cpl"] = _ratio(m["spend"], m["leads"])
        m["cpb"] = _ratio(m["spend"], m["bookings"])
        m["past_appointments"] = m["showed"] + m["no_show"]
        sr = _ratio(m["showed"], m["past_appointments"])
        m["show_rate"] = sr * 100 if sr is not None else None
        ut = _ratio(m["untracked"], m["all_bookings"])
        m["untracked_share"] = ut * 100 if ut is not None else None
    return buckets


def delta_pct(curr, prev):
    if curr is None or not prev:
        return None
    return (curr - prev) / prev * 100


def compare(curr: dict, prev: dict) -> dict:
    return {
        "spend": delta_pct(curr["spend"], prev["spend"]),
        "leads": delta_pct(curr["leads"], prev["leads"]),
        "cpl": delta_pct(curr["cpl"], prev["cpl"]),
        "bookings": delta_pct(curr["bookings"], prev["bookings"]),
        "cpb": delta_pct(curr["cpb"], prev["cpb"]),
        # show-rate change in percentage points
        "show_rate": (curr["show_rate"] - prev["show_rate"]
                      if curr["show_rate"] is not None and prev["show_rate"] is not None else None),
    }


def find_alerts(curr: dict, prev: dict, deltas: dict, names: dict, t=ALERT_THRESHOLDS) -> list:
    """Alerts per location (and total). Each alert: {type, location, text}."""
    alerts = []
    for key in [*names, TOTAL_KEY]:
        name = names.get(key, "Gesamt")
        c, p, d = curr[key], prev[key], deltas[key]
        if d["cpl"] is not None and d["cpl"] > t["cpl_increase_pct"]:
            alerts.append({"type": "cpl", "location": key, "text":
                           f"**{name}: Kosten pro Lead {fmt_delta_pct(d['cpl'])}** "
                           f"({fmt_eur(p['cpl'])} → {fmt_eur(c['cpl'])}; Schwelle +{t['cpl_increase_pct']:.0f} %)"})
        if d["bookings"] is not None and d["bookings"] < -t["bookings_decrease_pct"]:
            alerts.append({"type": "bookings", "location": key, "text":
                           f"**{name}: Buchungen {fmt_delta_pct(d['bookings'])}** "
                           f"({p['bookings']} → {c['bookings']}; Schwelle −{t['bookings_decrease_pct']:.0f} %)"})
        if (c["show_rate"] is not None and c["past_appointments"] >= t["min_past_appointments"]
                and c["show_rate"] < t["min_show_rate_pct"]):
            alerts.append({"type": "show_rate", "location": key, "text":
                           f"**{name}: Show-Rate {fmt_pct(c['show_rate'])}** "
                           f"({c['showed']} von {c['past_appointments']} vergangenen Terminen wahrgenommen; "
                           f"Schwelle {t['min_show_rate_pct']:.0f} %)"})
    return alerts


def best_ad(meta: dict, location_id: str, min_leads: int = ALERT_THRESHOLDS["min_leads_best_ad"]):
    """(cpl, ad_name, spend) of the ad with the lowest CPL for a location, or None.

    Ads with fewer than min_leads leads are ignored (sample too small)."""
    ads = [(float(r["spend"]) / _leads(r), r["ad_name"], float(r["spend"])) for r in meta["data"]
           if _location_from_campaign(r["campaign_name"]) == location_id and _leads(r) >= min_leads]
    return min(ads) if ads else None


def ad_spend(meta: dict, location_id: str, ad_name: str) -> float:
    return sum(float(r["spend"]) for r in meta["data"]
               if _location_from_campaign(r["campaign_name"]) == location_id and r["ad_name"] == ad_name)


# --- Text --------------------------------------------------------------------
# Client-facing wording. Rules: Sie-Form, no internal IDs, no references to
# onboarding blockers, no causes the data does not show. "Wir ..." = agency
# acts, "Bitte ..." = client acts.

# Common fractions used to describe changes in words ("um rund zwei Drittel").
_FRACTIONS = [(25.0, "ein Viertel"), (100 / 3, "ein Drittel"), (50.0, "die Hälfte"),
              (200 / 3, "zwei Drittel"), (75.0, "drei Viertel")]


def display_name(loc: dict, company: str) -> str:
    """Location name for client text: 'PulsWerk Bonn' -> 'Bonn' (brand prefix dropped)."""
    if loc.get("short_name"):
        return loc["short_name"]
    brand = company.split()[0] if company else ""
    name = loc["name"]
    if brand and name.startswith(brand + " "):
        return name[len(brand) + 1:]
    return name


def greeting(contact: dict) -> str:
    """'Guten Tag Frau Hoffmann,' if salutation + last name are known, else the full name."""
    salutation, last_name = contact.get("salutation"), contact.get("last_name")
    if salutation and last_name:
        return f"Guten Tag {salutation} {last_name},"
    return f"Guten Tag {contact['name']},"


def change_in_words(pct: float) -> str:
    """e.g. +105.9 -> 'mehr als verdoppelt', -64.3 -> 'um rund zwei Drittel'."""
    if pct >= 100:
        factor = 1 + pct / 100
        if factor < 3:
            return "mehr als verdoppelt"
        if factor < 4:
            return "mehr als verdreifacht"
        return "mehr als vervierfacht"
    size = abs(pct)
    value, word = min(_FRACTIONS, key=lambda f: abs(f[0] - size))
    if abs(value - size) <= 5:
        return f"um rund {word}"
    return f"um rund {round(size / 5) * 5:.0f} %"


def change_clause(subject: str, pct: float) -> str:
    """Clause for a plural subject: 'die Buchungen sind um rund zwei Drittel gesunken'."""
    words = change_in_words(pct)
    if words.startswith("mehr als"):
        return f"{subject} haben sich {words}"
    return f"{subject} sind {words} {'gestiegen' if pct > 0 else 'gesunken'}"


def trend_words(pct) -> str:
    if pct is None:
        return "ohne Vergleichswert aus der Vorwoche"
    if abs(pct) < 5:
        return "etwa auf Vorwochenniveau"
    direction = "über" if pct > 0 else "unter"
    return f"{'leicht' if abs(pct) < 15 else 'deutlich'} {direction} der Vorwoche"


def _join_de(items: list) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " und " + items[-1]


def _alerts_by_location(alerts) -> dict:
    by_loc = {}
    for a in alerts:
        by_loc.setdefault(a["location"], []).append(a["type"])
    return by_loc


def build_summary(kw, curr, deltas, alerts, names, t=ALERT_THRESHOLDS):
    c, d = curr[TOTAL_KEY], deltas[TOTAL_KEY]
    lines = [f"In KW {kw} lagen die Werbeausgaben bei {fmt_eur(c['spend'])}. Daraus entstanden "
             f"{c['leads']} Leads und {c['bookings']} gebuchte Probetrainings."]
    # Group metrics with the same trend: "Ausgaben und Leads lagen etwa auf Vorwochenniveau, ..."
    groups = {}
    for label, key in (("Ausgaben", "spend"), ("Leads", "leads"), ("Buchungen", "bookings")):
        groups.setdefault(trend_words(d[key]), []).append(label)
    parts = [f"{_join_de(labels)}{' lagen' if i == 0 else ''} {trend}"
             for i, (trend, labels) in enumerate(groups.items())]
    lines.append("Die " + ", die ".join(parts) + ".")

    by_loc = _alerts_by_location(alerts)
    loc_keys = [k for k in by_loc if k != TOTAL_KEY] or list(by_loc)
    for i, key in enumerate(loc_keys):
        types = by_loc[key]
        clauses = []
        if "cpl" in types:
            clauses.append(change_clause("die Kosten pro Lead", deltas[key]["cpl"]))
        if "bookings" in types:
            clauses.append(change_clause("die Buchungen", deltas[key]["bookings"]))
        if "show_rate" in types:
            clauses.append(f"die Show-Rate liegt unter dem Zielwert von {t['min_show_rate_pct']:.0f} %")
        text = ", ".join(clauses)
        text = text[0].upper() + text[1:]
        where = "über alle Standorte" if key == TOTAL_KEY else f"in {names[key]}"
        lines.append(f"Handlungsbedarf gibt es {where}: {text}." if i == 0
                     else f"Auch {where} gibt es Handlungsbedarf: {text}.")
    ok = [names[k] for k in names if k not in by_loc]
    if not by_loc:
        lines.append("Es gibt keine Auffälligkeiten.")
    elif ok:
        lines.append(f"In {_join_de(ok)} gibt es keine Auffälligkeiten.")
    return " ".join(lines)


def build_next_steps(alerts, curr, prev, names, meta_curr, meta_prev, dq_locs):
    steps = []
    by_loc = _alerts_by_location(alerts)
    for loc, types in by_loc.items():
        if loc == TOTAL_KEY:
            continue
        name = names[loc]
        if "cpl" in types:
            ad = best_ad(meta_prev, loc)
            spend_now = ad_spend(meta_curr, loc, ad[1]) if ad else None
            if ad and spend_now < ad[2]:
                step = (f"**Wir verschieben in {name} Budget zurück auf die stärkste Anzeige „{ad[1]}“.** "
                        f"Sie brachte in der Vorwoche Leads für {fmt_eur(ad[0])} pro Lead, erhielt diese Woche "
                        f"aber nur {fmt_eur(spend_now)} statt {fmt_eur(ad[2])}.")
            else:
                step = (f"**Wir prüfen in {name} die Anzeigen und die Budgetverteilung.** Die Kosten pro Lead "
                        f"sind von {fmt_eur(prev[loc]['cpl'])} auf {fmt_eur(curr[loc]['cpl'])} gestiegen.")
            if "bookings" in types:
                step += " Ob Leads und Buchungen dort wieder steigen, prüfen wir im nächsten Bericht."
            steps.append(step)
        elif "bookings" in types:
            steps.append(f"**Wir prüfen die Buchungsstrecke in {name} mit einer Testbuchung.** Die Buchungen "
                         f"sind von {prev[loc]['bookings']} auf {curr[loc]['bookings']} gesunken.")
        if "show_rate" in types:
            steps.append(f"**Bitte prüfen Sie, ob in {name} vor dem Termin Erinnerungen verschickt werden.** "
                         f"Nur {curr[loc]['showed']} von {curr[loc]['past_appointments']} Terminen "
                         f"wurden wahrgenommen.")
    if dq_locs:
        keys = [k for k in dq_locs if k != TOTAL_KEY]
        where = f"für {_join_de([names[k] for k in keys])}" if keys else "für alle Standorte"
        team = f"Ihrem Team in {_join_de([names[k] for k in keys])}" if keys else "Ihren Teams"
        n = sum(curr[k]["untracked"] for k in keys) if keys else curr[TOTAL_KEY]["untracked"]
        steps.append(f"**Wir prüfen die UTM-Parameter in allen Buchungslinks {where}.**")
        steps.append(f"**Bitte klären Sie mit {team}, über welchen Weg die {n} Buchungen ohne Tracking-Daten "
                     f"entstanden sind.** Dann können wir sie künftig einer Quelle zuordnen.")
    if not steps:
        steps.append("**Wir behalten die Budgetverteilung bei** und prüfen die Zahlen in der nächsten Woche erneut.")
    return "\n".join(f"{i}. {s}" for i, s in enumerate(steps[:MAX_NEXT_STEPS], 1))


def _cell(value_fmt, delta_fmt):
    return f"{value_fmt} ({delta_fmt})"


def per_location_table(names, curr, deltas):
    head = ("Werte dieser Woche, in Klammern die Veränderung zur Vorwoche.\n\n"
            "| Standort | Ausgaben | Leads | Kosten pro Lead | Buchungen | Kosten pro Buchung | Show-Rate |\n"
            "|---|---|---|---|---|---|---|")
    rows = []
    for key, name in names.items():
        c, d = curr[key], deltas[key]
        rows.append("| " + " | ".join([
            md_cell(name),
            _cell(fmt_eur(c["spend"]), fmt_delta_pct(d["spend"])),
            _cell(fmt_int(c["leads"]), fmt_delta_pct(d["leads"])),
            _cell(fmt_eur(c["cpl"]), fmt_delta_pct(d["cpl"])),
            _cell(fmt_int(c["bookings"]), fmt_delta_pct(d["bookings"])),
            _cell(fmt_eur(c["cpb"]), fmt_delta_pct(d["cpb"])),
            _cell(fmt_pct(c["show_rate"], 0), fmt_delta_pp(d["show_rate"])),
        ]) + " |")
    return head + "\n" + "\n".join(rows)


def _booking_split(m: dict) -> str:
    """'48 Buchungen (44 gebucht + 4 storniert)'."""
    if m["cancelled"]:
        return f"{m['all_bookings']} Buchungen ({m['bookings']} gebucht + {m['cancelled']} storniert)"
    return f"{m['all_bookings']} Buchungen (keine storniert)"


def data_quality(curr, names, t=ALERT_THRESHOLDS):
    """Return (text, flagged, flagged_location_keys). TOTAL_KEY stands for 'all locations'."""
    c = curr[TOTAL_KEY]
    limit = t["max_untracked_share_pct"]
    flagged = [k for k in names if curr[k]["untracked_share"] is not None and curr[k]["untracked_share"] > limit]
    base = (f"Diese Woche gingen {_booking_split(c)} ein. {c['untracked']} davon "
            f"({fmt_pct(c['untracked_share'])}) haben keine Tracking- bzw. UTM-Daten.")
    total_flag = c["untracked_share"] is not None and c["untracked_share"] > limit
    if not (total_flag or flagged):
        return f"{base} Das liegt im Rahmen (Schwelle {limit:.0f} %).", False, []
    if total_flag:
        text = f"**Hinweis:** {base} Das liegt über der Schwelle von {limit:.0f} %."
    else:
        text = (f"**Hinweis:** {base} Insgesamt liegt das unter der Schwelle von {limit:.0f} %, "
                f"an einzelnen Standorten aber darüber.")
    text += (" Diese Buchungen lassen sich keiner Kampagne zuordnen; die Kosten pro Buchung sind dort "
             "nur eingeschränkt aussagekräftig.")
    if flagged:
        detail = "; ".join(f"{names[k]}: {curr[k]['untracked']} von {_booking_split(curr[k])} "
                           f"ohne Tracking, also {fmt_pct(curr[k]['untracked_share'])}" for k in flagged)
        text += f"\n\nÜber der Schwelle: {detail}."
    return text, True, flagged or [TOTAL_KEY]


# --- Main ------------------------------------------------------------------

def run(client_id, meta_curr_path, meta_prev_path, bookings_path, intake_path,
        output_dir=DEFAULT_OUTPUT_DIR, as_of: datetime | None = None, sender="Ihr Testmonat-Team"):
    output_dir = Path(output_dir)
    intake = load_json(intake_path)
    meta_curr = load_json(meta_curr_path)
    meta_prev = load_json(meta_prev_path)
    bookings = load_json(bookings_path)

    curr_week, prev_week = validate(client_id, intake, meta_curr, meta_prev, bookings)
    as_of = as_of or datetime.fromisoformat(bookings["exported_at"])
    locations = intake["locations"]
    names = {loc["id"]: display_name(loc, intake.get("company", "")) for loc in locations}
    ids = list(names)

    curr = week_metrics(meta_curr, bookings["bookings"], curr_week, as_of, ids)
    prev = week_metrics(meta_prev, bookings["bookings"], prev_week, as_of, ids)
    deltas = {k: compare(curr[k], prev[k]) for k in curr}
    alerts = find_alerts(curr, prev, deltas, names)
    dq_text, dq_flag, dq_locs = data_quality(curr, names)

    kw = curr_week[0].isocalendar().week
    period = f"{curr_week[0]:%d.%m.}–{curr_week[1]:%d.%m.%Y}"
    c, p, d = curr[TOTAL_KEY], prev[TOTAL_KEY], deltas[TOTAL_KEY]
    values = {
        "company": intake.get("company", client_id),
        "kw": kw,
        "period": period,
        "greeting": greeting(intake["contact"]),
        "summary": build_summary(kw, curr, deltas, alerts, names),
        "total.spend": fmt_eur(c["spend"]), "prev.spend": fmt_eur(p["spend"]), "delta.spend": fmt_delta_pct(d["spend"]),
        "total.leads": fmt_int(c["leads"]), "prev.leads": fmt_int(p["leads"]), "delta.leads": fmt_delta_pct(d["leads"]),
        "total.cpl": fmt_eur(c["cpl"]), "prev.cpl": fmt_eur(p["cpl"]), "delta.cpl": fmt_delta_pct(d["cpl"]),
        "total.bookings": fmt_int(c["bookings"]), "prev.bookings": fmt_int(p["bookings"]),
        "delta.bookings": fmt_delta_pct(d["bookings"]),
        "total.cpb": fmt_eur(c["cpb"]), "prev.cpb": fmt_eur(p["cpb"]), "delta.cpb": fmt_delta_pct(d["cpb"]),
        "total.show_rate": fmt_pct(c["show_rate"], 0), "prev.show_rate": fmt_pct(p["show_rate"], 0),
        "delta.show_rate": fmt_delta_pp(d["show_rate"]),
        "per_location_table": per_location_table(names, curr, deltas),
        "alerts": "\n".join(f"- {a['text']}" for a in alerts) or "Keine Auffälligkeiten in dieser Woche.",
        "data_quality": dq_text,
        "next_steps": build_next_steps(alerts, curr, prev, names, meta_curr, meta_prev, dq_locs),
        "sender_name": sender,
    }
    template = (TEMPLATES_DIR / "wochenbericht.template.de.md").read_text(encoding="utf-8")
    report_md = fill_template(template, values)

    drafts = output_dir / client_id / "drafts"
    drafts.mkdir(parents=True, exist_ok=True)
    md_path = drafts / f"wochenbericht_KW{kw:02d}.md"
    json_path = drafts / f"wochenbericht_KW{kw:02d}.json"
    md_path.write_text(report_md, encoding="utf-8")
    data = {
        "status": DRAFT_STATUS.removeprefix("Status: "),
        "client_id": client_id, "kw": kw,
        "week": [curr_week[0].isoformat(), curr_week[1].isoformat()],
        "previous_week": [prev_week[0].isoformat(), prev_week[1].isoformat()],
        "as_of": as_of.isoformat(),
        "thresholds": ALERT_THRESHOLDS,
        "current": curr, "previous": prev, "deltas": deltas,
        "alerts": [{k: a[k] for k in ("type", "location")} for a in alerts],
        "data_quality_flag": dq_flag,
    }
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    append_audit(output_dir, ACTION, [meta_curr_path, meta_prev_path, bookings_path, intake_path],
                 [md_path, json_path], "draft_created",
                 {"client_id": client_id, "kw": kw, "alerts": len(alerts), "data_quality_flag": dq_flag})
    return md_path, json_path, data, alerts


def main():
    ap = argparse.ArgumentParser(description="Draft the German weekly report (draft only).")
    ap.add_argument("--client", required=True)
    ap.add_argument("--meta-curr", required=True)
    ap.add_argument("--meta-prev", required=True)
    ap.add_argument("--bookings", required=True)
    ap.add_argument("--intake", required=True)
    ap.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    ap.add_argument("--as-of", help="ISO timestamp for show-rate cut-off (default: bookings export time)")
    ap.add_argument("--sender", default="Ihr Testmonat-Team")
    args = ap.parse_args()
    inputs = [args.meta_curr, args.meta_prev, args.bookings, args.intake]

    try:
        as_of = datetime.fromisoformat(args.as_of) if args.as_of else None
        md_path, json_path, data, alerts = run(args.client, *inputs, args.output_dir, as_of, args.sender)
    except ValueError as err:  # e.g. malformed dates or numbers in the input files
        fail(ValidationError(f"Ungültiger Wert: {err}", f"Invalid value: {err}"), args.output_dir, ACTION, inputs)
    except ValidationError as err:
        fail(err, args.output_dir, ACTION, inputs)

    print(f"Draft written: {md_path}")
    print(f"Draft written: {json_path}")
    print(f"Auffälligkeiten: {len(alerts)}")
    for a in alerts:
        print(f"  - {a['text'].replace('**', '')}")
    if data["data_quality_flag"]:
        print("  - Datenqualität: Anteil Buchungen ohne UTM über Schwelle")


if __name__ == "__main__":
    main()
