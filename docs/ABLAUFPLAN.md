# Ablaufplan DigiByte Solo Pool

Der Pool entstand aus dem Peercoin-Pool (gleiche Phasen 1 bis 19) und wurde für DigiByte Core 9.26.7 angepasst. Die ursprünglichen Phasen-Berichte gehören zum Peercoin-Projekt; hier zählt nur, was für DigiByte tatsächlich geprüft wurde.

| Bereich | Status | Nachweis |
|---|---|---|
| Node-Regeln aus dem Core-Quelltext 9.26.7 gelesen | ✅ | `01-bestandsaufnahme.md` |
| Python-Tests (605+), Frontend-Tests, Browser-Tests | ✅ | `python3 -m unittest discover -s tests` |
| Regtest gegen **echten** digibyted 9.26.7 (Blöcke mit/ohne Transaktionen) | ✅ | `scripts/regtest_e2e.py`, Ergebnis in `LIVE-CHECKS.md` |
| Mainnet: synchronisierte Node, `mainnet_proposal_check.py` | ⬜ | `LIVE-CHECKS.md` |
| Docker-Bau (amd64/arm64), Raspberry Pi 5 | ⬜ | `LIVE-CHECKS.md` |
| Umbrel / 5tratumOS | ⬜ | `LIVE-CHECKS.md` |
| Echter Miner (Bitaxe, NerdAxe) | ⬜ | `LIVE-CHECKS.md` |
