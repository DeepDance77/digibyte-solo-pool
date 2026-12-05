"""scripts/mainnet_proposal_check.py gegen die simulierte Node: Ablauf, Gegenproben und Verweigerung bei falschem Netz.
Die simulierte Node ersetzt NICHT den echten Core; sie zeigt nur, dass das Skript korrekt aufgebaut ist."""
import contextlib
import io
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from fake_node import FakeNode, PASSWORD, USER, synced_node          # noqa: E402
from gbt_fixture import gbt                                          # noqa: E402
from dgbcommon.rpc import RpcClient                                  # noqa: E402

ADDR = "DAzY8UGC1uKqAYuzVCrgYgkekutP6PtRhh"


def run_script(chain="main", rules=("csv",), allow_witness=False):
    import mainnet_proposal_check as m
    seen = []

    def template(p):
        if p and p[0].get("mode") == "proposal":
            raw = bytes.fromhex(p[0]["data"])
            seen.append(raw)
            version, prev, merkle, t, bits, nonce = struct.unpack("<i32s32sIII", raw[:80])
            if merkle == bytes(32):
                return "bad-txnmrklroot"
            if prev[::-1].hex() != tpl["previousblockhash"]:
                return "inconclusive-not-best-prevblk"
            if raw[85:87] == b"\x00\x01" and not allow_witness:                 # Marker/Flag hinter der Coinbase-Version
                return "unexpected-witness"
            return None
        return tpl
    tpl = gbt(rules=list(rules))
    with FakeNode() as fake:
        synced_node(fake, chain=chain)
        fake.handlers["getblocktemplate"] = template
        rpc = RpcClient(fake.url, USER, PASSWORD, timeout=5)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = m.main(["--address", ADDR], rpc=rpc)
    return code, buf.getvalue(), seen


class MainnetProposalScriptTest(unittest.TestCase):
    def test_passes_and_never_submits(self):
        code, out, seen = run_script()
        self.assertEqual(code, 0, out)
        self.assertIn("GUELTIG", out)
        self.assertIn("Gegenprobe (falsche Merkle-Wurzel) wird abgelehnt", out)
        self.assertIn("Gegenprobe (falscher Vorgaengerhash) wird abgelehnt", out)
        self.assertIn("MIT Witness-Coinbase und Commitment", out)
        self.assertIn("nur zur Information", out)             # rules == ["csv"]: SegWit nicht aktiv
        self.assertEqual(len(seen), 4)                       # Pool-Block, zwei Gegenproben, Witness-Variante - nie submitblock

    def test_refuses_other_networks(self):
        code, out, seen = run_script(chain="regtest")
        self.assertEqual(code, 1)
        self.assertEqual(seen, [])

    def test_with_mainnet_style_rules_block_carries_witness(self):
        code, out, seen = run_script(rules=("csv", "!segwit"), allow_witness=True)
        self.assertEqual(code, 0, out)
        self.assertIn("Witness-Commitment im Block: ja", out)
        self.assertIn("GUELTIG", out)
        self.assertNotIn("nur zur Information", out)


if __name__ == "__main__":
    unittest.main()
