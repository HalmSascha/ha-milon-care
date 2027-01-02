🇬🇧 [English version](README.md)

<img src="icon.png" alt="Logo milon care für Home Assistant" width="96" height="96">

# milon care (milonME NEXT) für Home Assistant

> **Zwei Adressen.** Das maßgebliche Repository liegt auf [GitHub](https://github.com/HalmSascha/ha-milon-care), ein identischer Spiegel auf [Codeberg](https://codeberg.org/saschahalm/ha-milon-care).
> Issues und Pull Requests laufen über GitHub, auf dem Spiegel sind sie abgeschaltet. HACS installiert nur von GitHub, also beim Hinzufügen als benutzerdefiniertes Repository die GitHub-Adresse verwenden.

Benutzerdefinierte Integration, die deine Trainingsdaten von milon-Geräten
(Q-Serie, X-Serie, pump by milon) in Home Assistant holt. Sie liest dieselben
Daten, die auch die App **milonME NEXT** zeigt: deine Einheiten pro Gerät mit
Gewicht, Wiederholungen, Dauer und Leistung, dazu die Werte zum Körperalter.

**Inoffiziell.** Das Projekt hat nichts mit der milon industries GmbH zu tun und
wird von ihr weder unterstützt noch geprüft. Es nutzt die nicht dokumentierte
Schnittstelle der milonME-NEXT-App. Die kann sich jederzeit ändern. Nutzung auf
eigene Gefahr.

## Voraussetzungen

- Ein Konto für **milonME NEXT** (E-Mail und Passwort, dieselbe Anmeldung wie in der App)
- Dein Konto muss **mit deinem Studio verbunden** sein. Vorher liefert die
  Schnittstelle keine Trainingsdaten, und die Sensoren bleiben auf `unbekannt`.
  Ob die Verbindung steht, zeigt der Binärsensor „Studio verbunden“.
- Home Assistant ab 2025.8

Die ältere App „milon ME“ (milonme.com) nutzt ein anderes Backend und wird
**nicht** unterstützt.

## Installation

### Über HACS (empfohlen)

Die Integration ist im offiziellen HACS-Standardkatalog gelistet:

1. HACS öffnen und nach „milon“ suchen
2. „milon care (milonME NEXT)“ öffnen und herunterladen
3. Home Assistant neu starten

### Über HACS als benutzerdefiniertes Repository (Ausweichweg)

Falls die Suche die Integration nicht findet, als benutzerdefiniertes
Repository hinzufügen:

1. HACS → Menü (⋮) → Benutzerdefinierte Repositories
2. Adresse: `https://github.com/HalmSascha/ha-milon-care`, Typ: Integration
3. „milon care (milonME NEXT)“ herunterladen und Home Assistant neu starten

### Von Hand

Den Ordner `custom_components/milon_care` nach `config/custom_components/`
kopieren und Home Assistant neu starten.

## Einrichtung

Einstellungen → Geräte & Dienste → Integration hinzufügen → „milon care“.
E-Mail und Passwort deiner milonME-NEXT-App eingeben.

Das Passwort wird **einmal** verwendet, um beim Anmeldeserver von milon
(`login.milongroup.com`) einen Zugangsschlüssel zu holen. Gespeichert wird es
**nicht**. Home Assistant behält nur den Schlüssel und verlängert ihn selbst.
Läuft er doch einmal ab (etwa nach 60 Tagen ohne laufendes Home Assistant),
fragt die Integration das Passwort erneut ab. Wer die Integration entfernt,
beendet damit auch die Anmeldung bei milon.

Optionen: Abfrageintervall (Standard 60 Minuten, mindestens 10 Minuten). Neue
Daten gibt es nur nach einem Training, häufiger abzufragen bringt nichts.

## Entitäten

Pro Konto ein Gerät „milon“ mit:

| Entität | Inhalt |
|---|---|
| Letztes Training | Zeitpunkt des letzten Datensatzes. Das Attribut `sets` listet jedes Gerät dieser Einheit auf (Gerät, Übung, Gewicht, Wiederholungen, Dauer, Leistung, Distanz, Puls, Sterne, Volumen) |
| Letztes Training Geräte | Anzahl verschiedener Geräte in der letzten Einheit |
| Letztes Training Volumen | Summe aus Gewicht × Wiederholungen über alle Kraftgeräte (kg). Im exzentrischen Modus zählt wie in der App das Mittel aus Gewicht beim Drücken und beim Ablassen |
| Letztes Training Energie | Mechanische Arbeit der Einheit in kcal, der Wert, den die App als „kcal“ zeigt. Das ist die an den Geräten geleistete Arbeit, nicht der Kalorienverbrauch des Körpers, der um ein Mehrfaches höher liegt |
| Letztes Training schwerstes Gewicht | Höchstes Gewicht der letzten Einheit (kg) |
| Letztes Training Wiederholungen | Summe der Wiederholungen der letzten Einheit |
| Letztes Training Dauer | Summe der Gerätezeiten der letzten Einheit |
| Letztes Training Distanz | Cardio-Strecke der letzten Einheit (standardmäßig deaktiviert) |
| Trainings letzte 7 / 30 Tage, gesamt | Anzahl der Trainingstage |
| Körperalter, Muskelalter, Cardio-Alter, Beweglichkeitsalter | Werte aus der Körperalter-Auswertung von milon (Attribut `muscle_groups` am Muskelalter) |
| Gewicht *Gerät* | Ein Sensor pro Kraftgerät und Übung mit dem zuletzt trainierten Gewicht. Entsteht von selbst, sobald das Gerät zum ersten Mal in den Daten auftaucht. Als Langzeitstatistik sieht man damit, ob die Kraft hält |
| Kraftwert *Gerät* | Ein Sensor pro Gerät mit dem letzten Ergebnis der Kraftmessung von milon in kg (Attribut `measured`: Zeitpunkt der Messung). Entsteht, sobald das Studio das Gerät für dich eingestellt hat, auch vor dem ersten Training. Einseitig gemessene Geräte (z. B. Q Rotator) bekommen einen Sensor je gemessener Seite, `measured` enthält dort nur den Tag. Das Trainingsgewicht ist es nicht |
| Studio verbunden (Diagnose) | An, sobald das Konto mit einem Studio verbunden ist |

Eine „Einheit“ umfasst alle Datensätze eines Kalendertags.

### Bekannte Einschränkungen

- Die Schnittstelle liefert Gewichte in Gramm, die Integration rechnet sie in
  kg um. Gewicht, Wiederholungen und Satzdauer (Sekunden) sind an einem
  Q-Zirkel gegen die App geprüft. Cardio-Werte (Distanz, Leistung) sind noch
  nicht geprüft. Wirkt ein Wert seltsam, bitte ein Issue anlegen und den
  Diagnose-Download anhängen (persönliche Daten sind darin geschwärzt).
- Die Studio-Waage (SECA) und das freie Training liest die Integration noch
  nicht aus.

## Datenschutz

Trainings- und Körperalterwerte sind Gesundheitsdaten. Home Assistant
speichert sie in seiner Datenbank und in den Backups, und jeder
Home-Assistant-Benutzer kann sie sehen. Die Integration spricht nur mit
`login.milongroup.com` und `care.milongroup.com`.

## KI-unterstützte Entwicklung

Diese Integration ist mit KI-Unterstützung entstanden (Claude / Claude Code von
Anthropic), gesteuert und geprüft von Sascha Halm. Die Schnittstelle wurde
ermittelt, indem der Datenverkehr der eigenen milonME-NEXT-App des Autors
mitgeschnitten wurde.

## Lizenz

MIT, siehe [LICENSE](LICENSE). „milon“, „milonME“ und „pump by milon“ sind
Marken ihrer jeweiligen Inhaber und werden hier nur verwendet, um die
Kompatibilität zu beschreiben.
