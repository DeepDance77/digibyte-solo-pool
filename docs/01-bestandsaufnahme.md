# Bestandsaufnahme: DigiByte Core 9.26.7

Quelle: Quelltext von `DigiByte-Core/digibyte`, Tag `v9.26.7` (gelesen), ergänzt durch Messungen mit dem offiziellen x86_64-Binary (`digibyted` 9.26.7) im Regtest und mit einer offline gestarteten Mainnet-Instanz (nur `validateaddress`).

## 1. Algorithmen und Blockvorlage
- DigiByte hat fünf aktive Mining-Algorithmen (SHA256d, Scrypt, Skein, Qubit, Odocrypt; Groestl nur im Regtest/Altbestand). Der Algorithmus steht in den Versionsbits (`nVersion & 0x0F00`, SHA256d = `2 << 8`).
- `getblocktemplate` hat als **zweiten Parameter** den Algorithmusnamen. **Ohne Angabe liefert der Core Scrypt** (gemessen). Der Pool sendet immer `"sha256d"` und verwirft Vorlagen mit anderem `pow_algo` oder anderen Algorithmus-Bits.
- Gemessene SHA256d-Vorlage (Regtest): `version 536871426` (`0x20000202`), `rules ["csv","!segwit","taproot","digidollar","algolock"]`, `pow_algo "sha256d"`, `default_witness_commitment` vorhanden.
- Regel `segwit` muss im Aufruf stehen. Die DigiDollar-Oracle-Regel meldet sich der Pool nicht; dann enthält die Vorlage keine Oracle-Ausgabe.
- Im Regtest ist SHA256d erst ab Höhe 100 aktiv (vorher: `Algorithm 'sha256d' is not currently active`). Auf Mainnet kein Thema.
- Block-Hash = normales SHA256d über den 80-Byte-Header (`GetPoWAlgoHash` für SHA256D gibt `GetHash()` zurück).
- BIP320-Version-Rolling (`0x1FFFE000`) berührt die Algorithmus-Bits nicht; der Pool lehnt trotzdem jeden Share ab, dessen Algorithmus-Bits nicht SHA256d sind.

## 2. Blockformat und Coinbase
- Bitcoin-Format: Header (80 Byte) | Transaktionen. Keine Blocksignatur, kein `nTime` in Transaktionen. `CTransaction::CURRENT_VERSION = 2`.
- `coinbasevalue` = Subsidy + Gebühren (`node/miner.cpp`). Gemessen im Regtest: Coinbase 72000.0423 DGB bei Gebühren von 0.0423 DGB. Der Pool zahlt diesen Wert an eine Ausgabe.
- Coinbase-`scriptSig` beginnt mit der Blockhöhe (BIP34), 2 bis 100 Byte. Mit SegWit: zweite Ausgabe mit Witness-Commitment (Wert 0), Witness-Nonce 32 Nullbytes.
- Keine vorgeschriebene Entwicklergebühr-Ausgabe (gemessen: nur Auszahlung und Witness-Commitment).

## 3. Adressen (kernel/chainparams.cpp)
| Netz | P2PKH | P2SH | Bech32 |
|---|---|---|---|
| Mainnet | 30 (`D…`) | 63 (`S…`), alt 5 (`3…`) | `dgb1…` |
| Testnet | 126 | 140 | `dgbt1…` |
| Regtest | 126 | 140 | `dgbrt1…` |
Gegen den echten Core geprüft: `DAzY8UGC1uKqAYuzVCrgYgkekutP6PtRhh` ergibt `76a91440325f55…88ac`.

## 4. Einheiten, Reife, Netz
- `COIN = 100000000` (8 Dezimalstellen).
- Coinbase-Reife: `COINBASE_MATURITY_2 = 100` ab Höhe 145000 (davor 8). Wallet-Zählweise: reif bei 101 Bestätigungen. Für Testnet/Regtest nicht gemessen; `tx_verify.cpp` nutzt die feste Höhe 145000, `validation.cpp` `multiAlgoDiffChangeTarget`.
- Blockzeit 15 Sekunden. Ports: P2P 12024, RPC 14022 (Testnet 12033 / 14026, Regtest RPC 18443).
- `powLimit` Mainnet/Testnet: `~0 >> 20`.

## 5. RPC-Felder
- `getmininginfo.difficulties.<algo>` und `networkhashesps.<algo>`; `getdifficulty` liefert `{"difficulties": {…}}`. Der Pool zeigt nur die SHA256d-Werte.
- `getblockchaininfo.difficulty` gehört zum letzten Block (beliebiger Algorithmus) und ist nur Anzeige.
- Es gibt keine Staking-Option; `-nominting` (Peercoin) existiert bei DigiByte nicht.

## 6. Nicht geprüft
Mainnet-Verhalten mit echter Last, ARM64-Binary auf dem Raspberry Pi 5, Docker-Bau, Testnet-Reife, Verhalten bei Reorgs (bei 15 s Blockzeit häufiger).
