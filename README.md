# Minol eMonitoring für Home Assistant

Inoffizielle Integration, die die Monatswerte deines Minol-Wärmezählers aus dem
Minol-Kundenportal (eMonitoring, `webservices.minol.com`) nach Home Assistant holt.

> Kein Produkt von Minol. Die Integration nutzt dieselbe Schnittstelle wie das Portal im
> Browser. Ändert Minol das Portal, kann sie ohne Vorwarnung ausfallen – dann bitte ein
> Issue anlegen.

## Was du bekommst

- **Sensor „Zählerstand“** je Wärmezähler mit Messwert: absoluter Stand in kWh am Ende des
  letzten gemessenen Monats (`device_class: energy`, `state_class: total_increasing`).
  Attribute: `reading_date` (Monatsletzter, auf den sich der Stand bezieht) und `room`.
- **Langzeitstatistik `minol:heizung_<nutzernummer>`** („Minol Heizung“) mit Monatsverbrauch
  und laufender Summe, rückwirkend für alle Monate, die das Portal liefert (bis zu 36).
  Anzeige z. B. mit der Karte „Statistik-Diagramm“, Zeitraum „Monat“, Werttyp „Änderung“.
- **Langzeitstatistik `minol:heizung_<nutzernummer>_haus`** („Minol Heizung Ø Haus“): der
  Monatsdurchschnitt des ganzen Hauses je m², hochgerechnet auf die Fläche, die Minol für
  deine Wohnung führt, wie ihn das Portal als Vergleich zeigt. Im selben Statistik-Diagramm
  steht er als zweiter Balken neben deinem Verbrauch.
- **Option „Wohnfläche für den Hausvergleich“** (Geräte & Dienste → Minol → Konfigurieren):
  Weicht die tatsächliche Wohnfläche von Minols Angabe ab, rechnet die Integration den
  Hausdurchschnitt je m² auf diese Fläche hoch. Leer lassen = Minols Fläche.
- **Diagnose-Download** ohne E-Mail, Passwort und Gerätenummern.

## Grenzen

- Das Portal liefert **nur Monatswerte**, keine Tageswerte und keine Kosten. Ein Monat
  erscheint meist in der ersten Hälfte des Folgemonats.
- Nur Wärmezähler in kWh (Heizung). Heizkostenverteiler und Wasser werden nicht gelesen.
- Monate, die das Portal ohne Messwert ausweist (Status `F`, im Portal grau), übernimmt die
  Statistik mit dem angezeigten Wert. Der Sensor nutzt nur echte Messwerte.
- Wechselt ein Zähler, legt die Integration für den neuen Zähler ein eigenes Gerät an. Der
  alte Sensor wird „nicht verfügbar“, sobald das Portal für ihn keinen Messwert mehr meldet.

## Installation über HACS

1. HACS → Menü (⋮) → **Benutzerdefinierte Repositories** →
   `https://github.com/weena12/ha-minol`, Typ **Integration**.
2. **Minol eMonitoring** herunterladen und Home Assistant neu starten.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Minol eMonitoring**,
   E-Mail und Passwort des Portals eingeben.

Ohne HACS: den Ordner `custom_components/minol` nach `config/custom_components/` kopieren
und neu starten.

Ändert sich das Passwort, meldet Home Assistant „Erneut anmelden“ unter Geräte & Dienste.
Die Wohnfläche für den Hausvergleich steht unter **Konfigurieren**; nach dem Speichern lädt
die Integration neu und schreibt die Statistik `…_haus` mit der neuen Fläche. Das gilt für
alle Monate, die das Portal noch liefert (bis zu 36); ältere Monate behalten die alte Fläche.

**Entfernen:** Integration unter Geräte & Dienste löschen, in HACS entfernen, neu starten. Die
Statistiken `minol:heizung_…` bleiben absichtlich erhalten, weil das Portal ältere Monate
irgendwann nicht mehr liefert. Wer sie nicht mehr braucht, löscht sie unter
Entwicklerwerkzeuge → Statistik.

## Ressourcen

- Läuft im Home-Assistant-Prozess. Keine zusätzlichen Python-Pakete (nur `aiohttp` aus HA),
  kein Container, kein Headless-Browser, kein MQTT.
- **Zwei Abrufe am Tag.** Je Abruf eine Anmeldung (rund zehn kleine HTTP-Anfragen, das
  Portal-Ticket hält nur etwa acht Stunden) und zwei Datenabfragen. Das Portal antwortet langsam (einige Sekunden), Home Assistant wartet
  darauf asynchron, ohne zu blockieren.
- Der Sensor ändert sich etwa einmal im Monat, jede Statistik hat eine Zeile pro Monat –
  die Datenbank wächst praktisch nicht.
- Fällt ein Abruf aus, behält der Sensor seinen letzten Monatswert; Home Assistant versucht es
  beim nächsten Intervall erneut.

## Datenschutz und Sicherheit

- E-Mail und Passwort liegen nur im Config-Eintrag von Home Assistant. Das Passwort geht
  ausschließlich per HTTPS an Minols Anmeldedienst `minolauth.b2clogin.com`.
- Die Integration folgt Weiterleitungen nur zwischen `webservices.minol.com` und
  `minolauth.b2clogin.com` und verwirft übergroße Antworten.
- Log und Diagnose enthalten keine Zugangsdaten, Cookies oder Gerätenummern.

## Updates

HACS zeigt neue Versionen als Update-Entität an, wie bei anderen HACS-Integrationen.
Versionen folgen [SemVer](https://semver.org/lang/de/), Änderungen stehen im
[CHANGELOG](CHANGELOG.md). Ein wöchentlicher CI-Lauf und Dependabot prüfen die Integration
gegen neue Home-Assistant-Versionen, bevor sie bei dir ankommen.

## Fehlersuche

Ausführliches Log einschalten (`configuration.yaml`):

```yaml
logger:
  logs:
    custom_components.minol: debug
```

Das Log zeigt dann die Schritte der Anmeldung, aber keine Zugangsdaten und keine Cookies.

Anmeldung ohne Home Assistant prüfen (fragt E-Mail und Passwort ab, speichert nichts):

```bash
uv run python scripts/check_login.py
```

## Entwicklung

```bash
uv sync
uv run pytest --cov
uv run ruff check . && uv run ruff format --check .
```

Die Tests laufen gegen einen lokalen Nachbau des Portals
([`tests/fake_portal.py`](tests/fake_portal.py)) mit synthetischen Daten. Anmeldung und
Datenabfrage sind in [`docs/portal-api.md`](docs/portal-api.md) beschrieben.

Aufbau von `custom_components/minol/`:

| Datei | Aufgabe |
|---|---|
| `auth.py`, `html_forms.py`, `http.py` | Anmeldung (SAML über Azure AD B2C) |
| `api.py`, `models.py` | Datenabfrage und Auswertung der Portal-Antworten |
| `coordinator.py`, `statistics.py` | Abruf alle 12 h, Import der Monatsstatistik |
| `config_flow.py`, `sensor.py`, `diagnostics.py` | Einrichtung, Entitäten, Diagnose |

### Release

1. Version in `custom_components/minol/manifest.json` und `pyproject.toml` erhöhen und den
   Abschnitt im `CHANGELOG.md` anlegen.
2. Pull Request mergen, dann taggen: `git tag v0.4.0 && git push origin v0.4.0`.
3. Der Workflow „Release“ prüft, dass Tag und Versionen übereinstimmen, und veröffentlicht
   das Release mit dem CHANGELOG-Abschnitt. HACS bietet es danach als Update an.

## Danksagung

Den Ablauf der Anmeldung beschreibt
[BastiOfBerlin/minol](https://codeberg.org/BastiOfBerlin/minol) (MIT) in `DEVELOPMENT.md`.
Diese Integration setzt ihn eigenständig um.

## English

Unofficial Home Assistant integration for the Minol eMonitoring customer portal. It signs in
with your portal account, creates one energy sensor per heat meter (absolute reading at the
end of the latest measured month) and imports the monthly consumption and the building
average (scaled to your unit's area) as long-term statistics. The portal only offers monthly values. It polls twice a day, needs no extra
packages and stores nothing but the credentials you enter in the config flow. Install it as a
custom repository in HACS. Not affiliated with Minol. The brand images in
`custom_components/minol/brand/` belong to their owners and are not covered by the MIT
license.

## Marken

„Minol“, „Brunata“ und die zugehörigen Logos sind Marken ihrer Inhaber. Diese Integration
ist inoffiziell und weder von Minol noch von Brunata erstellt oder geprüft. Die Bilder in
`custom_components/minol/brand/` stammen von minol.de und sollen die Integration in Home
Assistant nur erkennbar machen. Sie fallen nicht unter die MIT-Lizenz des Codes.

## Lizenz

[MIT](LICENSE) – gilt für den Code, nicht für die Markenbilder (siehe [Marken](#marken)).
