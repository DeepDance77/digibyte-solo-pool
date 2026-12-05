import hashlib
import os
import unittest

from dgbpool import coinbase as C
from dgbpool.merkle import dsha256
from tx_decoder import DecodeError, decode_tx

PAYOUT = b"\x76\xa9\x14" + bytes(range(20)) + b"\x88\xac"          # P2PKH
COMMIT = bytes.fromhex("6a24aa21a9ed") + bytes(range(32))
EN1, EN2 = bytes.fromhex("0a0b0c0d"), bytes.fromhex("01020304")
VALUE = 1_700_000_000                                                   # 17 DGB in Einheiten (COIN = 1.000.000)


def parts(**kw):
    base = dict(height=1000, coinbase_value=VALUE, payout_script=PAYOUT, witness_commitment=COMMIT)
    base.update(kw)
    return C.build_coinbase_parts(**base)


def bip34_ok(script_sig: bytes, height: int) -> bool:
    """Spiegel der Core-Pruefung (validation.cpp, bad-cb-height): scriptSig beginnt mit CScript() << nHeight."""
    expect = C.script_push_int(height)
    return len(script_sig) >= len(expect) and script_sig[:len(expect)] == expect


class ScriptNumTest(unittest.TestCase):
    def test_push_int_vectors(self):
        vectors = {0: "00", 1: "51", 16: "60", -1: "4f", 17: "0111", 127: "017f", 128: "028000", 255: "02ff00",
                   256: "020001", 1000: "02e803", 32767: "02ff7f", 32768: "03008000", 455470: "032ef306"}
        for n, hexv in vectors.items():
            self.assertEqual(C.script_push_int(n).hex(), hexv, n)

    def test_scriptnum_roundtrip_property(self):
        def decode(b):
            if not b:
                return 0
            v = int.from_bytes(b, "little")
            if b[-1] & 0x80:
                return -(v & ~(0x80 << (8 * (len(b) - 1))))
            return v
        for n in list(range(-300, 300)) + [2**15, 2**23, 2**31 - 1, 10_000_000, -2**20]:
            self.assertEqual(decode(C.scriptnum_serialize(n)), n, n)

    def test_varint(self):
        self.assertEqual(C.varint(0xFC).hex(), "fc")
        self.assertEqual(C.varint(0xFD).hex(), "fdfd00")
        self.assertEqual(C.varint(0x10000).hex(), "fe00000100")


class StructureTest(unittest.TestCase):
    def decode(self, p=None, witness=True):
        p = p or parts()
        raw = C.coinbase_for_block(p, EN1, EN2) if witness else C.assemble_coinbase(p, EN1, EN2)
        return raw, decode_tx(raw)

    def test_core_rules_for_block_serialization(self):
        raw, tx = self.decode()
        self.assertEqual(tx["version"], 2)
        self.assertEqual(len(tx["vin"]), 1)
        vin = tx["vin"][0]
        self.assertEqual((vin["prev_hash"], vin["prev_n"]), (b"\x00" * 32, 0xFFFFFFFF))   # null prevout
        self.assertEqual(vin["sequence"], 0xFFFFFFFF)
        self.assertTrue(2 <= len(vin["script_sig"]) <= 100)       # bad-cb-length
        self.assertTrue(bip34_ok(vin["script_sig"], 1000))        # bad-cb-height
        self.assertEqual(tx["locktime"], 0)
        self.assertEqual(vin["witness"], [b"\x00" * 32])   # genau ein 32-Byte-Nullelement

    def test_outputs(self):
        _, tx = self.decode()
        self.assertEqual(len(tx["vout"]), 2)
        self.assertEqual((tx["vout"][0]["value"], tx["vout"][0]["script"]), (VALUE, PAYOUT))
        self.assertEqual((tx["vout"][1]["value"], tx["vout"][1]["script"]), (0, COMMIT))

    def test_value_is_exactly_coinbasevalue_no_fees(self):
        for value in (1, 6_000_000, 50_000_000):
            _, tx = self.decode(parts(coinbase_value=value))
            self.assertEqual(tx["vout"][0]["value"], value)

    def test_without_commitment_single_output_no_witness(self):
        raw, tx = self.decode(parts(witness_commitment=None))
        self.assertEqual(len(tx["vout"]), 1)
        self.assertEqual(tx["vin"][0]["witness"], [])
        self.assertEqual(raw, C.assemble_coinbase(parts(witness_commitment=None), EN1, EN2))

    def test_nonwitness_serialization_has_no_witness_and_is_valid(self):
        raw, tx = self.decode(witness=False)
        self.assertEqual(tx["vin"][0]["witness"], [])
        self.assertEqual(len(tx["vout"]), 2)

    def test_extranonce_sits_inside_scriptsig(self):
        p = parts()
        raw = C.assemble_coinbase(p, EN1, EN2)
        sig = decode_tx(raw)["vin"][0]["script_sig"]
        height_push = C.script_push_int(1000)
        self.assertEqual(sig[:len(height_push)], height_push)
        self.assertEqual(sig[len(height_push)], len(C.DEFAULT_TAG) + 8)          # Push-Laenge
        self.assertEqual(sig[-8:], EN1 + EN2)
        self.assertEqual(sig[len(height_push) + 1:-8], C.DEFAULT_TAG)
        self.assertEqual(p.coinb1 + EN1 + EN2 + p.coinb2, raw)

    def test_witness_serialization_equals_inserted_version(self):
        p = parts()
        raw = C.assemble_coinbase(p, EN1, EN2)
        w = C.to_witness_serialization(raw)
        self.assertEqual(w[4:6], b"\x00\x01")
        self.assertEqual(w[:4], raw[:4])
        self.assertEqual(w[-4:], raw[-4:])
        self.assertEqual(C.coinbase_for_block(p, EN1, EN2), w)

    def test_txid_ignores_witness(self):
        p = parts()
        raw = C.assemble_coinbase(p, EN1, EN2)
        w = C.to_witness_serialization(raw)
        stripped = w[:4] + w[6:-(1 + 1 + 32 + 4)] + w[-4:]
        self.assertEqual(stripped, raw)
        self.assertEqual(C.coinbase_txid(raw), dsha256(stripped))

    def test_bip34_for_many_heights(self):
        for h in (1, 2, 16, 17, 127, 128, 255, 256, 32767, 32768, 339_994, 455_470, 10_000_000):
            _, tx = self.decode(parts(height=h))
            self.assertTrue(bip34_ok(tx["vin"][0]["script_sig"], h), h)
            self.assertFalse(bip34_ok(tx["vin"][0]["script_sig"], h + 1), h)

    def test_decoder_rejects_superfluous_witness(self):
        p = parts()
        raw = C.assemble_coinbase(p, EN1, EN2)
        bad = raw[:4] + b"\x00\x01" + raw[4:-4] + b"\x00" + raw[-4:]   # Witness-Stack mit 0 Elementen
        with self.assertRaises(DecodeError):
            decode_tx(bad)


class GuardTest(unittest.TestCase):
    def test_total_size_within_1000_bytes_for_defaults(self):
        p = parts()
        size = len(C.coinbase_for_block(p, EN1, EN2))
        self.assertLessEqual(size, C.MAX_COINBASE_BYTES)
        self.assertLess(size, 250)

    def test_rejects_bad_values(self):
        bad = [dict(height=0), dict(coinbase_value=0), dict(coinbase_value=-5), dict(coinbase_value=2**63),
               dict(coinbase_value=True), dict(payout_script=b""), dict(payout_script=b"\x00" * 101),
               dict(extranonce2_size=1), dict(extranonce1_size=0), dict(extranonce2_size=9),
               dict(witness_commitment=b"\x00" * 38), dict(witness_commitment=COMMIT[:-1])]
        for kw in bad:
            with self.assertRaises(C.CoinbaseError, msg=kw):
                parts(**kw)

    def test_tag_validation(self):
        for tag in (b"\x00bad", b"\xffbad", b"x" * 41, "text"):
            with self.assertRaises(C.CoinbaseError, msg=tag):
                parts(tag=tag)
        parts(tag=b"")
        parts(tag=b"x" * 40)

    def test_scriptsig_never_exceeds_100(self):
        for h in (1, 100_000_000):
            for tag in (b"", b"x" * 40):
                p = parts(height=h, tag=tag, extranonce1_size=8, extranonce2_size=8) if len(tag) + 16 <= 75 else None
                if p:
                    sig = decode_tx(C.assemble_coinbase(p, b"\x00" * 8, b"\x00" * 8))["vin"][0]["script_sig"]
                    self.assertLessEqual(len(sig), 100)

    def test_assemble_checks_extranonce_sizes(self):
        p = parts()
        for en1, en2 in ((b"\x00" * 3, EN2), (EN1, b"\x00" * 5), (b"", b"")):
            with self.assertRaises(C.CoinbaseError):
                C.assemble_coinbase(p, en1, en2)

    def test_to_witness_rejects_garbage(self):
        with self.assertRaises(C.CoinbaseError):
            C.to_witness_serialization(b"\x00" * 5)


if __name__ == "__main__":
    unittest.main()
