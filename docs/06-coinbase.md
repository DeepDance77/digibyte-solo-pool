# Phase 6 – Coinbase-Konstruktion und Auszahladresse

Stand: Code geschrieben und per Simulation getestet (206 Tests insgesamt, 55 neu in dieser Phase). **Ein echter Core hat die erzeugte Coinbase noch nie gesehen.** Der entscheidende Beweis, dass ein Block mit dieser Coinbase akzeptiert wird, kommt erst mit dem `proposal`-Test (Phase 8/14) und einem echten Blockfund.

## Bestandteile (`stratum/dgbpool/`)
| Datei | Zweck |
|---|---|
| `address.py` | DigiByte-Adresse → Auszahlscript (Base58Check, Bech32), Netzprüfung, Gegenprüfung mit `validateaddress` |
| `coinbase.py` | Coinbase-Transaktion nach Core-Regeln, Extranonce-Platz, Witness-Serialisierung |
| `merkle.py` | Merkle-Wurzel und Stratum-Zweig |
| `job_factory.py` | Baut aus einer Vorlage den Stratum-Job (implementiert `JobFactory`) |

## Aufbau der Coinbase (aus dem Core-Quellcode)
```
Version 2 (4 Byte)                      Standard-Bitcoin-Format, kein nTime-Feld
[00 01]                                 nur in der Block-Serialisierung (Witness-Marker)
1 Eingang: prevout 00..00 / ffffffff
  scriptSig = <Höhe als CScript-Zahl> <Push-Länge> <Tag> <Extranonce1> <Extranonce2>
  sequence ffffffff
Ausgang 0: Wert = coinbasevalue der Vorlage, Script = Auszahladresse
Ausgang 1: Wert 0, Witness-Commitment (38 Byte, aus der Vorlage)
[Witness: 1 Element aus 32 Nullbytes]   nur in der Block-Serialisierung
nLockTime 0
```
Das Merkle-Blatt (txid) ist der Hash der Variante **ohne** Witness. Der Stratum-Teil `coinb1 + Extranonce1 + Extranonce2 + coinb2` ist genau diese Variante.

## Regeln, die Code und Tests durchsetzen
| Core-Regel | Fehler im Core | Umsetzung |
|---|---|---|
| scriptSig beginnt mit `CScript() << nHeight` | `bad-cb-height` | `script_push_int` (Port von `push_int64`), getestet für 13 Höhen und gegen die Core-Prüfung gespiegelt |
| scriptSig 2–100 Byte | `bad-cb-length` | Prüfung beim Bau, Fehler statt Kürzen |
| Coinbase-Wert ≤ Subsidy + Gebühren | `bad-cb-amount` | Wert = `coinbasevalue` exakt (enthält bei DigiByte die Gebühren, im Regtest gemessen) |
| Coinbase-Größe | – | Eigene vorsichtige Grenze von 1000 Byte, Standard liegt unter 250 |
| Block lesbar | Block nicht lesbar | Test mit einem **unabhängigen** Decoder; zusätzlich hat der echte Core 9.26.7 im Regtest die Blöcke angenommen |
| Witness nur mit Inhalt | „Superfluous witness record" | Test: leerer Witness-Stack wird vom Decoder abgelehnt |

## Auszahladresse
- Unterstützt: P2PKH, P2SH, P2WPKH, P2WSH (Witness v0). Taproot (v1+) wird bewusst abgelehnt, bis es für DigiByte geprüft ist.
- Parameter aus `chainparams.cpp`: Main 55/117/`pc`, Testnet 111/196/`tpc`, Regtest 111/196/`pcrt`.
- Adressen eines anderen Netzes oder von Bitcoin werden abgelehnt, mit Hinweis auf das richtige Netz.
- **Gegenprüfung mit dem Core:** `verify_with_node` ruft `validateaddress` auf und akzeptiert nur ein **exakt gleiches** `scriptPubKey`. Jede Abweichung, jeder fehlende Wert und jeder Fehler gilt als nicht bestätigt.
- Es werden nie private Schlüssel verarbeitet.
- Die Decoder sind gegen bekannte Vektoren geprüft (Bitcoin-Wiki-Adresse, BIP173), nicht nur gegen sich selbst.

## Korrigierte Annahme
Ich hatte vermutet, ein Mainnet-P2SH könne mit `pc1` beginnen und fälschlich als Bech32 gelten. Die Rechnung zeigt: Mainnet-P2SH-Adressen liegen zwischen `p5YaCh…` und `pUtBBp…`, das zweite Zeichen kann nie `c` sein. Die Kollision ist ausgeschlossen. Ein Fallback auf Base58 bleibt als billige Absicherung.

## Grenzen
- **Nicht gegen den echten Core geprüft:** weder die Coinbase noch `validateaddress` noch Adressen aus einer echten DigiByte-Wallet. Siehe `LIVE-CHECKS.md`.
- `network` (`main`/`test`/`regtest`) muss zur laufenden Node passen. Die Verknüpfung mit den Einstellungen folgt in Phase 11.
- Die Wertminderung `nCoinbaseCost` ist aus dem Code abgeleitet (ab > 1000 Byte). Wir bleiben deutlich darunter und prüfen es deshalb nicht weiter.
- Ob DigiByte bei PoW-Blöcken weitere Coinbase-Regeln hat, die im gelesenen Code nicht auffielen, zeigt erst der `proposal`-Test.
