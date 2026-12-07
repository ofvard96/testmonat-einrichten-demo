Status: ENTWURF – nicht freigegeben

# Onboarding-Checkliste Testmonat · PulsWerk Fitness GmbH (fiktiv)

**Fortschritt:** 6 von 40 Punkten erledigt · **1 Blocker**

- ⛔ **BLOCKER** Standort PulsWerk Bonn – Kalender verbunden · Kunde · Keine calendar_id im Intake – ohne Kalender keine Buchungen, Go-Live für diesen Standort nicht möglich

Zahlung: 1.490,00 € erhalten am 14.11.2026 · Testmonat: 14.11.2026 – 14.12.2026

## Vertrag & Datenschutz
- [x] Zahlung eingegangen · Agent · 1.490,00 € am 14.11.2026 (cs_demo_7Hk2)
- [ ] AVV (Auftragsverarbeitungsvertrag) unterzeichnet · Kunde · AVV an Lena Hoffmann (lena.hoffmann@pulswerk-fitness.example) senden und unterzeichnet zurückerhalten
- [ ] NDA unterzeichnet · Team · Nur falls vom Kunden gewünscht

## Zugänge
- [ ] Partnerzugriff im Meta Business Manager · Kunde · Agentur als Partner hinzufügen (Werbekonto + Pixel freigeben)
- [x] Meta-Werbekonto-ID liegt vor · Kunde · act_000000001
- [x] Meta-Pixel-ID liegt vor · Kunde · 000000000000001
- [ ] Google Ads (optional) · Kunde · Optional – keine Kunden-ID angegeben, kein Blocker
- [x] Consent-Tool bekannt · Kunde · Cookiebot

## Standort PulsWerk Köln-Ehrenfeld
- [x] Kalender verbunden · Kunde · cal_ehrenfeld_demo
- [ ] Buchungsseite eingerichtet · Agent · /probetraining/koeln-ehrenfeld
- [ ] Angebotstext erstellt · Agent · Entwurf: Kostenloses Probetraining (60 Min.): Körperanalyse, Trainingsplan, Studio-Tour – Musterstraße 12, 50823 Köln
- [ ] Testbuchung durchgeführt · Team

## Standort PulsWerk Köln-Deutz
- [x] Kalender verbunden · Kunde · cal_deutz_demo
- [ ] Buchungsseite eingerichtet · Agent · /probetraining/koeln-deutz
- [ ] Angebotstext erstellt · Agent · Entwurf: Kostenloses Probetraining (60 Min.): Körperanalyse, Trainingsplan, Studio-Tour – Beispielweg 3, 50679 Köln
- [ ] Testbuchung durchgeführt · Team

## Standort PulsWerk Bonn
- [ ] ⛔ **BLOCKER** Kalender verbunden · Kunde · Keine calendar_id im Intake – ohne Kalender keine Buchungen, Go-Live für diesen Standort nicht möglich
- [ ] Buchungsseite eingerichtet · Agent · /probetraining/bonn
- [ ] Angebotstext erstellt · Agent · Entwurf: Kostenloses Probetraining (60 Min.): Körperanalyse, Trainingsplan, Studio-Tour – Probeallee 7, 53111 Bonn
- [ ] Testbuchung durchgeführt · Team · Erst möglich, wenn der Kalender verbunden ist

## Tracking
- [ ] UTM-Schema festgelegt · Agent · utm_source=facebook, utm_medium=paid_social, utm_campaign=TM | \<standort> | Probetraining
- [ ] Meta-Events „Lead“ und „Schedule“ eingerichtet · Team · Pixel 000000000000001
- [ ] Consent-Check · Team · Pixel feuert erst nach Einwilligung (Cookiebot)
- [ ] Testkonversion PulsWerk Köln-Ehrenfeld · Team
- [ ] Testkonversion PulsWerk Köln-Deutz · Team
- [ ] Testkonversion PulsWerk Bonn · Team · Erst möglich, wenn der Kalender verbunden ist

## Anzeigen
- [ ] Anzeige 1: „Erstes Training gratis“, Single Image, PulsWerk Köln-Ehrenfeld · Team · Entwurf – wartet auf Freigabe
- [ ] Anzeige 2: „Studio-Tour in 30 Sekunden“, Video (Reel), PulsWerk Köln-Deutz · Team · Entwurf – wartet auf Freigabe
- [ ] Anzeige 3: „Mitglied erzählt (Testimonial)“, Video, PulsWerk Bonn · Team · Entwurf – wartet auf Freigabe
- [ ] Anzeige 4: „Kurse im Überblick“, Carousel, PulsWerk Köln-Ehrenfeld · Team · Entwurf – wartet auf Freigabe
- [ ] Anzeige 5: „Körperanalyse inklusive“, Single Image, PulsWerk Köln-Deutz · Team · Entwurf – wartet auf Freigabe
- [ ] Anzeige 6: „Echte Menschen statt Fitness-Klischee“, Video (Reel), PulsWerk Bonn · Team · Entwurf – wartet auf Freigabe

## Go-Live-Checks
- [ ] Alle Blocker gelöst · Team · Noch 1 Blocker offen (siehe oben)
- [ ] Budget pro Standort aufgeteilt · Agent · 3.000,00 €/Monat: PulsWerk Köln-Ehrenfeld 1.000,00 €, PulsWerk Köln-Deutz 1.000,00 €, PulsWerk Bonn 1.000,00 €
- [ ] Menschliche Freigabe für Go-Live · Team · Erst nach Freigabe der Anzeigen und dieser Checkliste

## Testmonat-Zeitplan
- [ ] Startdatum · Team · 14.11.2026 (vorläufig = Zahlungsdatum)
- [ ] Enddatum · Team · 14.12.2026 (Start + 30 Tage)
- [ ] Wochenbericht · Agent · Jeden Montag an lena.hoffmann@pulswerk-fitness.example
- [ ] Halbzeit-Review · Team · 29.11.2026
- [ ] Abschluss-Review · Team · 14.12.2026

## Freigaben ausstehend
- Diese Checkliste – Freigabe durch einen Menschen: `python3 scripts/approve.py output/pulswerk/drafts/onboarding_checklist.md`
- 6 Anzeigenentwürfe (Bereich „Anzeigen“)
- Go-Live – erst wenn alle Blocker gelöst sind
