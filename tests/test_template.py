import unittest

from fake_node import FakeNode, FakeRpcError, PASSWORD, USER
from gbt_fixture import COMMITMENT, PREV_A, gbt
from dgbcommon.rpc import RpcClient, RpcError
from dgbpool.target import POW_LIMIT
from dgbpool.template import (TemplateError, TemplateNotReady, fetch_template, interpret_bip22_result,
                              parse_template, propose_block)


def code_of(fn):
    with unittest.TestCase().assertRaises(TemplateError) as ctx:
        fn()
    return ctx.exception.code


class ParseTest(unittest.TestCase):
    def test_valid_template(self):
        t = parse_template(gbt(txs=(1, 2)), pow_limit=POW_LIMIT["main"])
        self.assertEqual((t.version, t.height, t.bits_hex), (536871426, 1000, "1d00ffff"))
        self.assertEqual(t.target_hex, "00000000ffff" + "0" * 52)
        self.assertEqual(t.prev_hash, PREV_A)
        self.assertEqual(len(t.transactions), 2)
        self.assertEqual(t.witness_commitment, bytes.fromhex(COMMITMENT))
        self.assertEqual(t.warnings, ())

    def test_fees_are_never_added_to_coinbase_value(self):
        t = parse_template(gbt(txs=(1, 2, 3), coinbasevalue=1_700_000_000), pow_limit=POW_LIMIT["main"])
        self.assertEqual(t.total_fees, 300)
        self.assertEqual(t.coinbase_value, 1_700_000_000)

    def test_rejects_templates_of_other_algorithms(self):
        """DigiByte hat fuenf Algorithmen. Eine Scrypt-Vorlage (Algo-Bits 0x0100 bzw. 0, pow_algo scrypt) darf nie verwendet werden."""
        self.assertEqual(code_of(lambda: parse_template(gbt(version=0x20000002))), "wrong-algo")     # Scrypt-Version (gemessen, Regtest)
        self.assertEqual(code_of(lambda: parse_template(gbt(version=0x20000402))), "wrong-algo")     # andere Algo-Bits
        self.assertEqual(code_of(lambda: parse_template(gbt(pow_algo="scrypt"))), "wrong-algo")
        self.assertEqual(parse_template(gbt(pow_algo="sha256d")).version, 536871426)

    def test_rejects_old_version(self):
        self.assertEqual(code_of(lambda: parse_template(gbt(version=5))), "bad-version")

    def test_rejects_target_bits_mismatch(self):
        bad = gbt(target="00000000fffe" + "0" * 52)
        self.assertEqual(code_of(lambda: parse_template(bad)), "target-bits-mismatch")

    def test_rejects_bad_bits(self):
        for bits in ("1d00ff", "zzzzzzzz", "1d00ffff00"):
            d = gbt()
            d["bits"] = bits
            self.assertEqual(code_of(lambda d=d: parse_template(d)), "bad-bits", bits)

    def test_rejects_bits_above_powlimit_for_chain(self):
        # 0x20123456 ist fuer Mainnet ueber powLimit, fuer Regtest erlaubt
        self.assertEqual(code_of(lambda: parse_template(gbt(bits="20123456"), pow_limit=POW_LIMIT["main"])), "bad-bits")
        parse_template(gbt(bits="20123456"), pow_limit=POW_LIMIT["regtest"])

    def test_rejects_malformed_fields(self):
        cases = [
            gbt(previousblockhash="zz" * 32),
            gbt(previousblockhash="11" * 31),
            gbt(target="00"),
            gbt(coinbasevalue=0),
            gbt(height=0),
            gbt(curtime=10, mintime=20),
            gbt(noncerange="0000ffff"),
        ]
        for d in cases:
            with self.assertRaises(TemplateError):
                parse_template(d)

    def test_rejects_malformed_transaction(self):
        d = gbt(txs=(1,))
        d["transactions"][0]["txid"] = "abcd"
        self.assertEqual(code_of(lambda: parse_template(d)), "bad-tx")

    def test_witness_commitment_checks(self):
        d = gbt()
        del d["default_witness_commitment"]
        t = parse_template(d)
        self.assertIsNone(t.witness_commitment)
        self.assertIn("no-witness-commitment", t.warnings)
        self.assertEqual(code_of(lambda: parse_template(gbt(default_witness_commitment="6b24aa21a9ed" + "ab" * 32))),
                         "bad-witness-commitment")
        self.assertEqual(code_of(lambda: parse_template(gbt(default_witness_commitment="6a24aa21a9ed"))),
                         "bad-witness-commitment")

    def test_commitment_is_ignored_unless_segwit_is_active(self):
        """Gemessen an DigiByte Core 0.15.2 (Regtest): rules=["csv"] und trotzdem ein default_witness_commitment."""
        t = parse_template(gbt(rules=["csv"]))
        self.assertIsNone(t.witness_commitment)
        self.assertIn("segwit-not-in-rules", t.warnings)
        self.assertNotIn("no-witness-commitment", t.warnings)
        self.assertEqual(code_of(lambda: parse_template(gbt(rules=["csv"], default_witness_commitment="6a24aa21a9ed"))),
                         "bad-witness-commitment")
        self.assertIsNotNone(parse_template(gbt(rules=["csv", "segwit"])).witness_commitment)

    def test_mainnet_style_required_rule_with_exclamation_mark_counts_as_active(self):
        """Echter Mainnet-Core (2026-12-03): rules == ["csv", "!segwit"]. Das Ausrufezeichen heisst: aktiv UND verpflichtend."""
        t = parse_template(gbt(rules=["csv", "!segwit"]))
        self.assertIsNotNone(t.witness_commitment)
        self.assertNotIn("segwit-not-in-rules", t.warnings)

    def test_warnings(self):
        t = parse_template(gbt(coinbasevalue=20_000_000_000_000, rules=[]))
        self.assertIn("coinbasevalue-above-100000-dgb", t.warnings)
        self.assertIn("segwit-not-in-rules", t.warnings)

    def test_template_id_depends_on_content_not_time(self):
        a = parse_template(gbt(txs=(1,)))
        b = parse_template(gbt(txs=(1,), curtime=1_700_000_100))
        c = parse_template(gbt(txs=(1, 2)))
        d = parse_template(gbt(txs=(1,), coinbasevalue=16_000_000))
        self.assertEqual(a.template_id, b.template_id)
        self.assertNotEqual(a.template_id, c.template_id)
        self.assertNotEqual(a.template_id, d.template_id)

    def test_not_an_object(self):
        self.assertEqual(code_of(lambda: parse_template([])), "bad-template")


class FetchTest(unittest.TestCase):
    def client(self, fake):
        return RpcClient(fake.url, USER, PASSWORD, timeout=3)

    def test_sends_segwit_rule_and_longpollid(self):
        with FakeNode() as fake:
            fake.handlers["getblocktemplate"] = lambda p: gbt()
            fetch_template(self.client(fake))
            self.assertEqual(fake.calls[-1][1], [{"rules": ["segwit"]}, "sha256d"])
            fetch_template(self.client(fake), longpollid="abc")
            self.assertEqual(fake.calls[-1][1], [{"rules": ["segwit"], "longpollid": "abc"}, "sha256d"])

    def test_not_connected_and_ibd_are_not_ready(self):
        with FakeNode() as fake:
            for code in (-9, -10, -28):
                def boom(_p, code=code):
                    raise FakeRpcError(code, "x")
                fake.handlers["getblocktemplate"] = boom
                with self.assertRaises(TemplateNotReady):
                    fetch_template(self.client(fake))

    def test_other_errors_propagate(self):
        with FakeNode() as fake:
            def boom(_p):
                raise FakeRpcError(-8, "bad")
            fake.handlers["getblocktemplate"] = boom
            with self.assertRaises(RpcError):
                fetch_template(self.client(fake))


class Bip22Test(unittest.TestCase):
    def test_only_null_is_success(self):
        self.assertEqual(interpret_bip22_result(None), (True, "valid"))
        for r in ("duplicate", "inconclusive", "inconclusive-not-best-prevblk", "duplicate-inconclusive",
                  "high-hash", "bad-cb-amount"):
            self.assertEqual(interpret_bip22_result(r), (False, r))
        self.assertFalse(interpret_bip22_result({"a": 1})[0])
        self.assertFalse(interpret_bip22_result(True)[0])

    def test_propose_block_request_shape(self):
        with FakeNode() as fake:
            fake.handlers["getblocktemplate"] = lambda p: "bad-cb-amount"
            ok, why = propose_block(RpcClient(fake.url, USER, PASSWORD, timeout=3), "00ff")
            self.assertEqual((ok, why), (False, "bad-cb-amount"))
            self.assertEqual(fake.calls[-1][1], [{"mode": "proposal", "data": "00ff", "rules": ["segwit"]}, "sha256d"])


if __name__ == "__main__":
    unittest.main()
