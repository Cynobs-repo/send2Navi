# send2Navi 0.1

[English](README.md) · Deutsch

<img src="packaging/icons/send2navi-128.png" alt="send2Navi" width="80">

Dateien, GPX-Routen und einzelne Ziele per Bluetooth an ein Garmin-Navi senden. Für Linux mit BlueZ und Tk. Entwickelt für die DriveSmart-Gerätefamilie. Wie das Gerät auf Import und Zielanfrage reagiert, hängt von Modell und Firmware ab.

## Installation unter KDE neon und Ubuntu 24.04

Im Download-Ordner mit dem Debian-Paket ausführen.

```sh
sudo apt install --no-install-recommends ./send2navi_0.1_all.deb
send2navi
```

Falls bereits eine interne Testversion 0.2.x installiert ist: zuerst alle send2Navi-Fenster schließen, dann den Hintergrunddienst mit `send2navi daemon stop` beenden. Anschließend den Installationsbefehl oben ausführen und die Herabstufung auf 0.1 bestätigen. Die Daten im Benutzerkonto bleiben erhalten; ein Backup davon ist vor dem Wechsel sinnvoll.

`--no-install-recommends` installiert nur erforderliche Abhängigkeiten, nicht die zusätzlich empfohlenen Pakete (z. B. Pure Data, falls es über tkdnd empfohlen wird).

Alternativ im entpackten Quellcode einmal `sh install.sh` aufrufen. Das Skript baut das Paket, ruft für die Installation sudo auf und startet die Anwendung anschließend im Benutzerkonto. Der Menüeintrag heißt **send2Navi**. Die Installation benötigt die normalen Ubuntu-Paketquellen einschließlich Universe. Für eine lokale DEB-Datei ist kein zusätzliches Repository erforderlich.

Die Abhängigkeiten installiert APT. Dazu gehören die Tcl/Tk-Erweiterung tkdnd für Drag & Drop, BlueZ, Python 3, Tk, D-Bus und GLib. Keine pip-Installation, keine virtuelle Umgebung. Die Anwendung selbst bitte immer ohne sudo starten.

## Erste Verbindung

1. Bluetooth am Rechner und am Navi einschalten. Ein bereits gekoppeltes Gerät lässt sich direkt auswählen.
2. Für eine neue Kopplung am Navi die Smartphone-Kopplung öffnen. In send2Navi den Adapter wählen und **Suchen** anklicken.
3. Das Gerät markieren und **Dieses Garmin verwenden** wählen. Falls nötig startet die Kopplung. Die angezeigte PIN auf beiden Seiten prüfen und bestätigen. Danach übernimmt send2Navi die Auswahl und verbindet sich automatisch.

Bei Problemen zunächst prüfen, ob eine andere Anwendung die Bluetooth-Verbindung belegt. Bei fehlendem PIN-Dialog über die Bluetooth-Systemeinstellungen koppeln und **Aktualisieren** anklicken. Über **Verbindung → Verbindungsprotokoll** lässt sich der Ablauf verfolgen.

## Senden

Eine Datei ablegen oder auswählen, Ziel und Dateinamen prüfen und **Senden** drücken. Bei Namenskonflikten kann man umbenennen, abbrechen oder nach lokaler Sicherung überschreiben. Die Anwendung prüft die Größe und die vom Gerät gemeldete MD5-Prüfsumme. Die Fortschrittsanzeige schätzt die Restzeit für die laufende Datei aus bestätigten Bytes und verstrichener Zeit. Vorbereitung und abschließende Prüfung können zusätzlich dauern.

- **Batch** blendet die Warteliste ein. **Zur Liste** übernimmt eine Datei. Mehrere Dateien können gemeinsam ausgewählt werden, wenn sich ihre Ziele zuordnen lassen. Das Ausblenden lässt die Liste im Fenster erhalten.
- **Autosend** sendet abgelegte Dateien automatisch. Ohne Verbindung warten sie im offenen Fenster. Über **Batch** kann man die Warteliste einsehen und manuell fortsetzen. Die Modi schließen sich gegenseitig aus.
- **Optionen → Zielordner-Vorlagen** verwaltet die Zuordnung von Dateiendungen. Beim ersten Abruf von GarminDevice.xml werden mögliche Upload-Ordner lesend geprüft. Ein lesbarer Ordner, eine eindeutige Verzeichnismeldung oder eine bekannte Datei darin bestätigt den Pfad. Schreibrechte können damit nicht geprüft werden. Als fehlend gemeldete Verzeichnisse werden ausgeblendet. Ist nur der Dateizugriff fehlgeschlagen, bleibt der Ordner verfügbar und wird unter den Vorlagen als „XML · ungeprüft“ gekennzeichnet. Bei der Prüfung werden auch konkrete Dateinamen aus der XML und bereits hochgeladene Dateien berücksichtigt. Wenn das Gerät Verzeichniszugriffe nicht unterstützt, kann ein tatsächlich vorhandener Ordner als eigene Vorlage eingetragen werden. Manuelle Vorlagen gelten als vom Benutzer bestätigt. Sie erstellen keine Verzeichnisse. **Verbindung → GarminDevice.xml neu laden** wiederholt den Test.

### Ordner mit dem Gerätespeicher abgleichen

Über **Optionen → Zielordner-Vorlagen → Mit Gerätespeicher oder Backup abgleichen** die oberste Ebene des lokal eingebundenen Speichers oder einer vollständigen Kopie wählen. Die Ordner Garmin und GPX müssen direkt darin liegen. Der Vergleich ignoriert Groß- und Kleinschreibung. Prüfe die angezeigten fehlenden Pfade, gerade bei älteren oder unvollständigen Kopien. Erst mit deiner Bestätigung werden sie im aktuellen Geräteprofil ausgeblendet. Dabei wird nichts auf dem Navi oder im Backup geändert. **XML-Standard** setzt auch manuelle Anpassungen zurück.

## Routen und Ziele

**Routen & Ziele** nimmt per Drag & Drop oder Dateiauswahl GPX-Routen bis 512 KiB entgegen. Die Datei muss eine Route mit mindestens zwei Routenpunkten enthalten. Tracks allein und reine Wegpunktlisten sind keine Routen. Die GPX wird unverändert mit einem eindeutigen Importnamen ohne Ordnerpfad gesendet. Bei einer normalen Dateikopie im Reiter **Senden** wird stattdessen der gewählte Gerätepfad verwendet.

Für ein direktes Ziel Breitengrad und Längengrad in Dezimalgrad eingeben. Punkt und Komma sind erlaubt. Optional einen Namen vergeben. **Ziel übernehmen** und dann **Senden** wählen. Standard ist SPL /new-route. Falls das Navi darauf nicht reagiert, steht auch SetDestination zur Auswahl.

Im Batch können Routen und Ziele gemischt werden. Zwischen zwei Anfragen fragt das Programm, ob das Navi bereit ist. **Nein** lässt den Rest in der Liste. Bei einem Fehler bleiben der aktuelle und alle weiteren Aufträge erhalten. Vor erneutem Versand den Gerätestand prüfen. Ein gesendeter Befehl bestätigt weder die Übernahme in den Routenplaner noch einen Navigationsstart.

## Übertragene Dateien

Die Liste enthält eigene bestätigte Datei-Uploads pro Gerät. Navigationsanfragen und Routenimporte werden getrennt behandelt. Angezeigt werden die letzte vollständige Prüfung und die letzte erfolgreiche Prüfung je Datei. **Prüfen** aktualisiert die Liste. Vom Gerät als fehlend oder nicht zu öffnen gemeldete Dateien können aus der lokalen Liste verschwinden. Vor dem Löschen auf dem Gerät wird eine lokale Kopie angelegt.

Unter **Optionen → Einstellungen** stehen drei Prüfmodi zur Wahl.

- Beim ersten Kontakt mit jedem Gerät pro Fensterstart (Voreinstellung).
- Bei jedem Öffnen des Reiters. Offline wird bis zur nächsten Verbindung gewartet.
- Nur manuell über **Prüfen**.

## Sprache und Design

Die Oberfläche folgt anfangs der Systemsprache. Bei unbekannter Sprache gilt Englisch. Deutsch und Englisch lassen sich explizit auswählen. Ein Sprachwechsel wirkt beim nächsten Öffnen des Hauptfensters. Das Tk-Design wird sofort übernommen. Technische Diagnosemeldungen und die Kommandozeile können in der Originalsprache erscheinen.

Zum Ergänzen einer Sprache die Datei `send2navi/locales/en.json` unter dem Sprachkürzel kopieren, z. B. `fr.json`. Den angezeigten Namen und die Werte in `messages` übersetzen. Die deutschen Schlüssel, Platzhalter und Leerzeichen beibehalten. Die Anwendung liest die Kataloge beim Start ein. Anschließend das Paket neu bauen und den Dienst neu starten. Die Funktion `theme()` in `send2navi/desktop.py` ist die zentrale Stelle für ttk-Styles und eigene Themes. Zusätzliche Theme-Bibliotheken werden nicht benötigt.

## Betrieb und Entwicklung

Das Schließen des Fensters lässt den persönlichen Bluetooth-Dienst weiterlaufen. **Datei → Dienst beenden und schließen** beendet beides. Wartelisten sind an das Fenster gebunden. Geräteprofile, lokale Sicherungen, Einstellungen und Protokolle liegen unter `$XDG_DATA_HOME/send2navi` (normalerweise `~/.local/share/send2navi`). Diese Daten können persönliche Informationen enthalten. Vor einer Aktualisierung den Dienst beenden.

```sh
send2navi --help
send2navi status
send2navi folders list
send2navi send --folder 0:/GPX route.gpx
send2navi list --refresh
send2navi daemon stop
```

Tests und Paketbau im Projektverzeichnis ausführen.

```sh
/usr/bin/python3 -m unittest discover -s tests -v
sh build-deb.sh
```

Für den Fenstertest werden eine Anzeige und tkdnd benötigt. Ohne Anzeige überspringt die Testsuite diesen Test. Die GitHub-Aktion baut und installiert das Paket auf Ubuntu 24.04, startet die Tests mit Xvfb und stellt die DEB als Build-Artefakt bereit. Version 0.1 ist der erste öffentliche Release und basiert auf dem internen Entwicklungsstand 0.2.1. Die Kompatibilität mit anderen Geräten und Firmwareständen ist nicht gesichert. Für eigene Builds kann die Maintainer-Adresse über die Umgebungsvariable `SEND2NAVI_MAINTAINER` (Name und E-Mail im Debian-Format) gesetzt werden; der Standard enthält eine Platzhalteradresse. Vor einer Veröffentlichung empfiehlt sich ein Test mit einem echten Gerät. Für automatische Updates per APT müsste ein signiertes Repository separat eingerichtet werden.

## Lizenz

MIT, siehe LICENSE. Unabhängiges Projekt ohne Verbindung zum Gerätehersteller.
