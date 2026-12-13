# Prüfungen für DigiByte Solo Pool

## Bereits gemessen (Sandbox, echter digibyted 9.26.7 x86_64, Regtest, 2026-12-05)
- [x] `scripts/regtest_e2e.py --blocks 2` gegen die echte Node: **ALLES IN ORDNUNG**. Beide SHA256d-Blöcke vom Core angenommen (Hash, Höhe, Nonce, nBits, Merkle-Wurzel, Zeit, Coinbase-Auszahlung stimmen); `getblock` zeigt `pow_algo: sha256d`.
- [x] Lauf mit 3 Transaktionen im Mempool: Block mit 4 Transaktionen angenommen, Coinbase 72000.0423 DGB (Subsidy + 0.0423 Gebühren).
- [x] Echter Core liefert ohne Algorithmus-Parameter eine Scrypt-Vorlage; mit `"sha256d"` eine SHA256d-Vorlage.
- [x] Adresse `DAzY8UGC…` per `validateaddress` (Mainnet) geprüft.
Einschränkung: Regtest mit minimaler Difficulty. Das beweist Blockbau und Einreichung, nicht Mainnet-Betrieb.

## Im Mainnet gemeldet (Betreiber, Stand 2026-12-13)
- [x] **Echter Blockfund im Mainnet mit einem echten Miner, Auszahlung an die eingetragene Adresse erhalten.** Quelle: Meldung des Betreibers im Chat, **ohne Blockhash, Höhe oder Foto**; von uns nicht nachgeprüft. Damit gilt für DigiByte: Pool, Stratum, Blockbau, Annahme durch die Mainnet-Node und Coinbase-Auszahlung haben mindestens einmal funktioniert. Es ist **ein** Block, kein Dauertest.
- Dadurch sinngemäß mit erledigt (ohne Messwerte): Mainnet-Betrieb der Node, Miner-Anbindung, Reife des Blocks bis zur Auszahlung.
- Weiterhin nicht belegt: Reorg-Verhalten, genaue Zahl der Bestätigungen bis zur Reife, Langzeitbetrieb, Verhalten bei Node-Neustarts.
- Der Eintrag gilt nur für DigiByte, nicht für die anderen Pools.

## Offen (nur mit deiner Hardware möglich)
- [ ] Docker-Image bauen (CI): Node-Image lädt die Binaries per Hash-Prüfung. Die Dateinamen `digibyte-9.26.7-<arch>-linux-gnu.tar.gz` sind nach früheren Releases abgeleitet; bei 404 bitte melden.
- [ ] `digibyted` 9.26.7 auf dem Raspberry Pi 5 (arm64, 16-KB-Seiten) starten: läuft die Node stabil? Danach: `docker exec <node> digibyte-cli getnetworkinfo | grep -E "version|subversion"`.
- [ ] Node vollständig synchronisieren (Dauer und Größe notieren). `getblocktemplate` verlangt Peers und fertigen Sync.
- [ ] Mainnet-Gegenprobe ohne Mining: `curl -fsSL https://raw.githubusercontent.com/DeepDance77/digibyte-solo-pool/main/scripts/mainnet_proposal_check.py | docker exec -i <web-container> python - --address <deine Adresse>`.
- [ ] Echten Miner (Bitaxe/NerdAxe) auf `stratum+tcp://<IP>:9878` richten: Shares werden angenommen, Version-Rolling funktioniert.
- [ ] Coinbase-Reife: Bei wie vielen Bestätigungen gilt ein gefundener Block in der Wallet als reif? Erwartung: 101.
- [ ] Reorg-Verhalten (15-Sekunden-Blöcke): Ein Block im Status „akzeptiert“ kann später verwaist sein; Status prüfen.
- [ ] Umbrel / 5tratumOS: App aus dem gemeinsamen Store installieren.
