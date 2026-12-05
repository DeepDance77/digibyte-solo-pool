# Phase 4 – RPC-Integration und Blockvorlagen

Stand: Code geschrieben und per Simulation getestet (81 Unit-Tests insgesamt, davon 41 neu in dieser Phase). **Nicht gegen einen echten Core geprüft**, siehe `LIVE-CHECKS.md`.

## Bestandteile (`stratum/dgbpool/`)
| Datei | Zweck |
|---|---|
| `target.py` | Port von `SetCompact`/`GetCompact`, `CheckProofOfWork`-Vorbedingungen, `powLimit` je Netz, Difficulty-Anzeige |
| `template.py` | `getblocktemplate` aufrufen, prüfen, typisieren; BIP22-Ergebnisse auswerten; Proposal-Prüfung |
| `template_manager.py` | Hält die Vorlage aktuell: Long-Poll plus 1-Sekunden-Watchdog auf den Best-Block |

## Was geprüft wird (Parser)
Eine Vorlage wird **abgelehnt**, wenn: Version ohne SHA256d-Algorithmus-Bits (`wrong-algo`) oder `pow_algo` ≠ `sha256d`, `target` ≠ `SetCompact(bits)`, `bits` negativ/0/überlaufend oder über dem `powLimit` des Netzes, Hashes/Hex-Felder fehlerhaft, `curtime` < `mintime`, Witness-Commitment ohne das Präfix `6a24aa21a9ed` oder falsche Länge, ungewöhnlicher `noncerange`.
Sie wird **mit Warnung** akzeptiert, wenn: kein Witness-Commitment vorhanden, `coinbasevalue` über 50 DGB, `segwit` fehlt in den Regeln.

## Wichtige Regeln, die der Code durchsetzt
1. **Target nur aus `bits` der Vorlage**, nie aus einer Float-Difficulty. Das Target im Template wird zusätzlich gegen `SetCompact(bits)` gegengeprüft.
2. **Gebühren werden nie zum Coinbase-Wert addiert.** `total_fees` ist reine Anzeige.
3. **Nur `null` ist ein Erfolg** bei `submitblock` und beim `proposal`-Modus. `duplicate`, `inconclusive*` und jeder andere String zählen nicht als Erfolg.
4. Verspätete Vorlagen (niedrigere Höhe als die aktuelle) werden verworfen.
5. Node nicht bereit (Warmup −28, keine Peers −9, Initial Download −10) ist ein Zustand, kein Absturz; der Manager versucht es weiter.

## Ereignisse für den Stratum-Server (Phase 5)
- `new_block`: `previousblockhash` hat sich geändert, alle alten Jobs verwerfen (`clean_jobs`).
- `update`: gleicher Tip, geänderte Transaktionen.

## Gefundene und behobene Fehler (durch die Tests)
- `run_blocking`: Die Fehlerbehandlung griff auf eine gelöschte `except`-Variable zu (`NameError`), wodurch Timeouts und „nicht bereit" den Manager hängen ließen.
- `check_pow_bits`: Overflow wurde als „zero" gemeldet (Core lehnt beides ab, nur die Begründung war ungenau).
- Shutdown: Ein noch laufender Long-Poll-Thread meldete an einen geschlossenen Event-Loop.

## Verifizierte Core-Vektoren
`test_target.py` enthält alle Vektoren aus `src/test/arith_uint256_tests.cpp` (`bignum_SetCompact`) sowie Diff-1 (`0x1d00ffff`) und den bekannten Referenzwert `0x1b0404cb` ≈ 16307,42.

## Grenzen
- Long-Poll wartet beim echten Core, bis ein neuer Block kommt oder nach 1 Minute Transaktionen geändert sind. Das Client-Timeout (Standard 75 s) beendet die Wartezeit; danach wird eine frische Vorlage geholt.
- Beim Beenden kann ein blockierter Long-Poll-Thread noch bis zum Timeout weiterlaufen. Es sind Daemon-Threads und halten den Prozess nicht auf.
- Die Weitergabe von `next_bits`, `next_target` und `pow_reward_units` ans Dashboard folgt in Phase 11 über den Event-Kanal `stratum → backend`.
- Der Wert `network_hashps` des Cores ist weiterhin ungeprüft.

## Long-Poll ist aus (gemessen, Version 0.1.4)
Beim Peercoin-Vorgängerprojekt (Raspberry Pi 5, Peercoin Core 0.15.2) meldete die Node im Sekundentakt `request rejected because http work queue depth exceeded`. Das Log zeigte: Die Meldungen hörten mit jedem neuen Block auf und begannen etwa 5,5 Minuten später wieder. Erklärung (aus dem Log abgeleitet, nicht im Core-Code geprüft): Ein `getblocktemplate` mit `longpollid` belegt einen RPC-Thread der Node bis zum nächsten Block. Bricht der Pool nach 75 s ab, bleibt der Thread belegt; nach etwa vier Wiederholungen sind alle Threads (Standard 4) blockiert. Bei DigiByte noch nicht gemessen; das Long-Poll ist hier ebenfalls standardmäßig aus.
Seit 0.1.4 sendet der Pool standardmäßig **keinen** Long-Poll. Neue Blöcke erkennt der Watchdog über `getbestblockhash` (jede Sekunde), Vorlagen werden alle 30 s frisch geholt. Die Node läuft zusätzlich mit `-rpcthreads=8 -rpcworkqueue=64`.
