# Changelog

Alle nennenswerten Änderungen an dieser Integration. Format nach
[Keep a Changelog](https://keepachangelog.com/de/1.1.0/), Versionen nach
[SemVer](https://semver.org/lang/de/).

## [Unreleased]

## [0.4.1] - 2026-12-15

### Behoben

- Der Diagnose-Download brach mit `AttributeError: runtime_data` ab, solange die Integration
  noch einrichtete (etwa direkt nach dem Speichern der Optionen) oder die Einrichtung
  wiederholte, weil das Portal nicht erreichbar war. Jetzt liefert er in diesem Fall die
  geschwärzten Zugangsdaten, die Optionen und den Zustand des Eintrags (`state`).

### Geändert

- Die Diagnose nennt immer den Zustand des Eintrags (`state`, z. B. `loaded`).

## [0.4.0] - 2026-12-15

### Hinzugefügt

- Option „Wohnfläche für den Hausvergleich“: Minol rechnet den Hausdurchschnitt auf die
  Fläche hoch, die es für die Wohnung führt. Mit der Option fragt die Integration den
  Durchschnitt je m² ab und rechnet ihn auf die eingestellte Fläche hoch. Nach dem Speichern
  lädt die Integration neu.
- Die Diagnose enthält die Optionen.

## [0.3.0] - 2026-12-15

### Hinzugefügt

- Langzeitstatistik `minol:heizung_<nutzernummer>_haus` („Minol Heizung Ø Haus“): der
  Monatsdurchschnitt des Hauses je m², hochgerechnet auf die Fläche der Wohnung, wie ihn das
  Portal als Vergleich zeigt.
- Die Diagnose enthält die Monatswerte des Hausdurchschnitts.

### Geändert

- Die Monatsabfrage fragt den Vergleichswert „Haus“ (`UPPER_LEVEL`) mit ab. Lehnt das
  Portal das ab, fragt die Integration ohne Vergleich erneut; Sensor und Heizungsstatistik
  bleiben unberührt.

## [0.2.0] - 2026-12-15

### Hinzugefügt

- Icon und Logo im Ordner `custom_components/minol/brand/` (helle und dunkle Variante).
  Home Assistant zeigt sie ab 2026.3 in der Integrationsliste und auf der Seite der
  Integration.

## [0.1.0] - 2026-12-14

### Hinzugefügt

- Anmeldung am Minol-Kundenportal (SAML über Azure AD B2C); bei abgelaufener Sitzung meldet
  sich die Integration selbst neu an.
- Sensor „Zählerstand“ je Wärmezähler mit Messwert, Attribute `reading_date` und `room`.
- Langzeitstatistik `minol:heizung_<nutzernummer>` mit Monatsverbrauch und laufender Summe.
- Einrichtung über die Oberfläche, Neuanmeldung bei geändertem Passwort.
- Diagnose-Download ohne persönliche Daten.
- Prüfskript `scripts/check_login.py`.

[Unreleased]: https://github.com/weena12/ha-minol/compare/v0.4.1...HEAD
[0.4.1]: https://github.com/weena12/ha-minol/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/weena12/ha-minol/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/weena12/ha-minol/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/weena12/ha-minol/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/weena12/ha-minol/releases/tag/v0.1.0
