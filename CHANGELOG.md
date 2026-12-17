# Changelog

Format: Keep a Changelog, Versionierung nach SemVer.

## 0.1.3
- Die Einstellungen zeigen ganz oben die **laufende Version** (auch in `/api/settings` und `/api/health` als `version`), damit man nach einem Update sieht, ob die neue Version wirklich läuft.
- **Fehler behoben: Die Einstellungen „Datenbank-Cache“, „Maximale Verbindungen“ und „Speicher begrenzen“ wurden nur gespeichert und nie an die Node weitergegeben.** Jetzt schreibt der Pool sie in `node-tuning.env`, die die Node beim Start liest (nur Werte, die vom Standard abweichen). Sie wirken nach einem Neustart der App; liest die Node die Datei vor dem Pool, braucht es einen zweiten Neustart. Nicht mit einer echten Node getestet.
- „Speicher begrenzen“ heißt jetzt **„Prune-Modus (Speicher begrenzen)“**, mit klarerem Hilfetext.

## 0.1.2
- Das Logo oben rechts im Dashboard ist jetzt dasselbe Icon wie im App Store und als Tab-Symbol (Münze mit Spitzhacken, eigene Farbe je Coin). Keine Funktionsänderung.

## 0.1.1
- Neues Icon je Coin (Farbverlauf, eigene Farbe); Tab-Symbol des Dashboards ist jetzt dasselbe wie das Icon im App Store. Keine Funktionsänderung.

## 0.1.0 (2026-12-05)
Erste Version von **DigiByte Solo Pool** („DeepDance DigiByte Solo Node“). Aufbau wie beim Peercoin- und beim eCash-Pool, angepasst an DigiByte Core 9.26.7:
- **SHA-256-basierte Node:** Abzeichen „SHA-256-Node“ im Kopf und Hinweis im Reiter Projekt. Der Pool fordert Blockvorlagen ausdrücklich für `sha256d` an (DigiByte hat fünf Algorithmen; ohne Angabe liefert der Core Scrypt), verwirft jede Vorlage eines anderen Algorithmus und lehnt Shares ab, bei denen die Algorithmus-Bits der Blockversion verändert wurden.
- Standard-Bitcoin-Blockformat (keine Blocksignatur, kein nTime), Transaktionsversion 2, SegWit-Coinbase mit Witness-Commitment, 8 Dezimalstellen (1 DGB = 100.000.000), Coinbase-Wert enthält Transaktionsgebühren.
- Adressen: `D…` (P2PKH), `S…` und alt `3…` (P2SH), `dgb1…` (Bech32, Witness v0); Taproot-Auszahladressen werden abgelehnt.
- Node-Anzeige: Difficulty und Hashrate nur für SHA256d (aus `getdifficulty` / `getmininginfo.networkhashesps`).
- Node-Container: offizielle Core-9.26.7-Binaries (SHA256 geprüft), Ports P2P 12024, RPC 14022 (intern), Stratum 9878, Dashboard 8782.
- Dashboard zweisprachig (DE/EN), Reiter Projekt, Spendenzeile, Kachel „Beste Difficulty seit letztem Block“.
- **Geprüft:** Regtest gegen echten digibyted 9.26.7 (Blöcke mit und ohne Transaktionen angenommen, Coinbase-Wert inkl. Gebühren korrekt). **Nicht geprüft:** Mainnet, Docker-Bau, Raspberry Pi, Umbrel/5tratumOS.
