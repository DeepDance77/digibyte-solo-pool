"""Core-aehnliche getblocktemplate-Antwort fuer Tests.

Die Target-Werte stehen hier ABSICHTLICH fest (nicht aus dgbpool berechnet), damit der Test
nicht zirkulaer ist: 0x1d00ffff ist Diff-1, 0x20123456 stammt aus den Core-Testvektoren.
"""
KNOWN_TARGETS = {
    "1d00ffff": "00000000ffff" + "0" * 52,
    "20123456": "123456" + "0" * 58,
    "1f00ffff": "0000ffff" + "0" * 56,   # 2^240: im Test mit Python-SHA256d in ca. 65.000 Versuchen zu treffen
    "207fffff": "7fffff" + "0" * 58,   # Regtest-Minimum: knapp die Haelfte aller Hashes erreicht das Target
}
PREV_A = "11" * 32
PREV_B = "22" * 32
COMMITMENT = "6a24aa21a9ed" + "ab" * 32


def tx(n: int, fee: int = 100) -> dict:
    return {"data": "0100" * n + "00", "txid": f"{n:02x}" * 32, "hash": f"{n + 100:02x}" * 32,
            "depends": [], "fee": fee, "sigops": 4, "weight": 400}


def gbt(height=1000, prev=PREV_A, bits="1d00ffff", coinbasevalue=1_700_000_000, txs=(), curtime=1_700_000_000,
        mintime=1_699_999_000, longpollid=None, **over) -> dict:
    d = {
        "capabilities": ["proposal"], "version": 536871426, "rules": ["segwit"], "vbavailable": {}, "vbrequired": 0,
        "previousblockhash": prev, "transactions": [tx(n) for n in txs], "coinbaseaux": {},
        "coinbasevalue": coinbasevalue, "longpollid": longpollid or (prev + "0"),
        "target": KNOWN_TARGETS[bits], "mintime": mintime, "mutable": ["time", "transactions", "prevblock"],
        "noncerange": "00000000ffffffff", "sigoplimit": 80000, "sizelimit": 4000000, "weightlimit": 4000000,
        "curtime": curtime, "bits": bits, "height": height, "default_witness_commitment": COMMITMENT,
        "feerate": 0.01, "blocks": height - 1, "pow_algo_id": 0, "pow_algo": "sha256d",
    }
    d.update(over)
    return d
