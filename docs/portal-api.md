# Minol-Portal: Anmeldung und Datenabfrage

Stand: Dezember 2026, im Browser beobachtet. Minol dokumentiert diese Schnittstelle nicht;
alle Werte unten sind Beispiele.

## Anmeldung

Das Portal ist ein SAP NetWeaver Portal. Es meldet über SAML bei Azure AD B2C
(`minolauth.b2clogin.com`, Tenant `minolauth.onmicrosoft.com`) an. Ergebnis ist das Cookie
`MYSAPSSO2` (SAP-Logon-Ticket, gültig etwa acht Stunden). Alle folgenden Abfragen senden nur
dieses Cookie.

| # | Anfrage | Ergebnis |
|---|---|---|
| 1 | `GET https://webservices.minol.com/?redirect2=true` | Cookies `PortalAlias`, `saplb_*` |
| 2 | `GET /minol.com~kundenportal~login~saml/?logonTargetUrl=…&saml2idp=B2C-Minol` ohne Redirects | `302` zur B2C-Anmeldeseite (mit `SAMLRequest`) |
| 3 | `GET` B2C-Anmeldeseite | Cookies `x-ms-cpim-*`; im Skript `var SETTINGS = {…}`: `csrf`, `transId`, `hosts.tenant`, `hosts.policy`, `api` |
| 4 | `POST {b2c}{tenant}/SelfAsserted?tx={transId}&p={policy}` | Formular `request_type=RESPONSE`, `signInName` (oder `logonIdentifier`), `password`; Header `X-CSRF-TOKEN`, `X-Requested-With: XMLHttpRequest`. Antwort `{"status":"200"}` bei Erfolg, sonst `status` ≠ 200 mit `message` |
| 5 | `GET {b2c}{tenant}/api/{api}/confirmed?rememberMe=false&csrf_token=…&tx=…&p=…` | Seite mit Auto-Submit-Formular `SAMLResponse`, `RelayState` |
| 6 | Formular an `/saml2/sp/acs` senden, dann der Formularkette zurück zu `/minol.com~kundenportal~login~saml/` folgen | Cookie `MYSAPSSO2` |

Hinweise:

- Ist bei B2C noch eine Sitzung offen, liefert Schritt 3 direkt das `SAMLResponse`-Formular;
  Schritte 4 und 5 entfallen.
- Die Policy heißt je nach Konto `B2C_1A_Signup_Signin_Groups_SAML` oder mit Suffix; sie steht
  in der Weiterleitung aus Schritt 2 und in `SETTINGS.hosts.policy`.
- Ein falsches Passwort beantwortet B2C mit HTTP 400 und `{"status":"400","message":…}`.
  Die Integration wertet deshalb den JSON-Status aus, nicht den HTTP-Status: `4xx` heißt
  „Zugangsdaten abgelehnt“ (HA fragt nach dem Passwort und stoppt die Abrufe), alles andere
  gilt als Störung und wird beim nächsten Abruf erneut versucht.
- Die SAML-Assertion gilt nur wenige Minuten. Die Formulare der Kette gehen nur an den
  Portal-Server.

Schutz der Zugangsdaten:

- Die Integration spricht nur mit `webservices.minol.com` und `minolauth.b2clogin.com`, beide
  über HTTPS. Das Passwort geht ausschließlich an `minolauth.b2clogin.com`.
- Weiterleitungen folgt sie selbst und bricht ab, sobald eine zu einem anderen Server führt.
  Auf das Senden der Zugangsdaten darf keine Weiterleitung folgen.
- Antworten über 2 MB werden verworfen.

Sitzung:

- Die Integration meldet sich neu an, wenn die letzte Anmeldung älter als sechs Stunden ist
  (das Ticket gilt etwa acht). Bei zwei Abrufen am Tag sind das zwei Anmeldungen täglich.
- Lehnt das Portal ein Ticket trotzdem ab (Weiterleitung oder HTML statt JSON), meldet sie
  sich einmal neu an und wiederholt die Abfrage.

## Nutzernummer

`GET /minol.com~kundenportal~em~web/rest/EMData/getUserTenants`

Antwort: Liste der Nutzeinheiten des Kontos. Verwendet werden `userNumber` (12-stellig, für
`readData`) und `nenr` (Nutzeinheit). Weitere Felder enthalten Name, Adresse und E-Mail; die
Integration speichert sie nicht.

## Verbrauchsdaten

`POST /minol.com~kundenportal~em~web/rest/EMData/readData`

```json
{
  "userNum": "000000000001",
  "layer": "NE",
  "scale": "CALMONTH",
  "consType": "HZKWH",
  "dlgKey": "100KWH",
  "refObject": "UPPER_LEVEL",
  "chartRefUnit": "ABS",
  "dashBoardKey": "PE",
  "valuesInKWH": true,
  "timelineStart": "202401",
  "timelineStartTxt": "01.2024",
  "timelineEnd": "202612",
  "timelineEndTxt": "12.2026"
}
```

- `consType`/`dlgKey` `HZKWH`/`100KWH` liefern Wärmezähler in kWh. `HEIZUNG`/`100EHRAUM`
  (Heizkostenverteiler) bleibt bei Wärmezählern leer.
- Ein Fenster, das vor dem ersten verfügbaren Monat beginnt, schneidet das Portal zu. Die
  Integration fragt deshalb einfach die letzten 36 Monate ab.
- `scale: "CALDAY"` liefert keine Werte – es gibt nur Monatswerte.
- Eine Abfrage dauert einige Sekunden.

Antwort (gekürzt):

```json
{
  "table": [
    {
      "gerNr": "TEST0002",
      "raum": "Wohnzimmer",
      "dlgKey": "100KWH",
      "unit": "KWH",
      "anfangsstand": 500.0,
      "ablesung": 1900.0,
      "consumption": 1400.0,
      "valueStatus": null,
      "anzValues": 1
    }
  ],
  "chart": [
    {"category": "11.2026", "categoryInt": "202611", "keyFigure": "HZKWH", "value": 1400.0, "valueStatus": null},
    {"category": "11.2026", "categoryInt": "202611", "keyFigure": "REF", "value": 1250.0, "valueStatus": null}
  ]
}
```

- `table[]`: ein Eintrag je Gerät. `ablesung` ist der absolute Stand am Ende des
  abgefragten Zeitraums. Die Integration fragt dafür nur den letzten gemessenen Monat ab und
  nimmt Geräte mit `valueStatus: null` und `anzValues > 0`.
- `chart[]`: ein Eintrag je Monat und Kennzahl. `HZKWH` ist der Verbrauch der Nutzeinheit,
  `REF` der Vergleichswert, den `refObject` auswählt (siehe unten). `valueStatus: "F"` heißt „kein Messwert“; `value` ist dann ein
  Schätz- oder Teilwert oder `null`.

## Vergleichswerte

`refObject` wählt, was als `REF` zurückkommt; `chartRefUnit` die Einheit.

| `refObject` | `REF` |
|---|---|
| `NOREF` | fehlt |
| `DIN_AVG` | „normierter Durchschnittsnutzer“: fester Wert je m² und Jahr, nach der Gradtag-Tabelle auf die Monate verteilt. Das Portal nimmt ihn als Vorgabe für Wärmezähler. |
| `UPPER_LEVEL` | Durchschnitt der nächsthöheren Ebene, also des Hauses, mit echten Monatswerten |

| `chartRefUnit` | Werte |
|---|---|
| `ABS` | kWh, `REF` auf die Fläche der Nutzeinheit hochgerechnet |
| `M2` | kWh je m² (beide Kennzahlen) |

Die Integration fragt die Monatsreihe mit `UPPER_LEVEL`/`ABS` ab und importiert `REF` als
zweite Statistik `…_haus`. `UPPER_LEVEL` macht die Abfrage etwa zwei Sekunden langsamer; die
Abfrage der Zählerstände bleibt deshalb bei `NOREF`. Antwortet das Portal auf `UPPER_LEVEL`
mit einem HTTP-Fehler oder unlesbaren Daten, fragt die Integration die Monate noch einmal mit
`NOREF` ab; Sensor und Heizungsstatistik laufen dann ohne Hausdurchschnitt weiter. Andere
Werte für `chartRefUnit` liefern dasselbe wie `ABS`.

Die Fläche, die Minol für die Nutzeinheit führt, liefert die Schnittstelle nicht (weder
`getUserTenants` noch `readData`; `consumptionM2` in `table[]` ist leer). Ist die Option
„Wohnfläche für den Hausvergleich“ gesetzt, fragt die Integration deshalb zweimal ab: die
Monate mit `NOREF`/`ABS` und den Hausdurchschnitt mit `UPPER_LEVEL`/`M2`, der dann mit der
eingestellten Fläche multipliziert wird. Lehnt das Portal die zweite Abfrage ab, bleibt die
Statistik `…_haus` für diesen Abruf unverändert.

## Nicht genutzt

`getLayerInfo` hing bei minimalen Anfragen länger als 20 Sekunden und ist nicht nötig.
