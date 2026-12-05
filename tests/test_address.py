import hashlib
import os
import unittest

from fake_node import FakeNode, FakeRpcError, PASSWORD, USER
from dgbcommon.rpc import RpcClient
from dgbpool import address as A

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def b58encode(version: int, payload: bytes) -> str:
    raw = bytes([version]) + payload
    raw += hashlib.sha256(hashlib.sha256(raw).digest()).digest()[:4]
    num = int.from_bytes(raw, "big")
    out = ""
    while num:
        num, rem = divmod(num, 58)
        out = B58[rem] + out
    return "1" * (len(raw) - len(raw.lstrip(b"\x00"))) + out


def _polymod(values):
    gen = [0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3]
    chk = 1
    for v in values:
        b = chk >> 25
        chk = (chk & 0x1FFFFFF) << 5 ^ v
        for i in range(5):
            chk ^= gen[i] if (b >> i) & 1 else 0
    return chk


def to5(data):
    acc = bits = 0
    out = []
    for v in data:
        acc = (acc << 8) | v
        bits += 8
        while bits >= 5:
            bits -= 5
            out.append((acc >> bits) & 31)
    if bits:
        out.append((acc << (5 - bits)) & 31)
    return out


def bech32_encode(hrp, witver, program, spec="bech32"):
    const = 1 if spec == "bech32" else 0x2BC830A3
    data = [witver] + to5(program)
    expand = [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]
    pm = _polymod(expand + data + [0] * 6) ^ const
    chk = [(pm >> 5 * (5 - i)) & 31 for i in range(6)]
    return hrp + "1" + "".join(CHARSET[d] for d in data + chk)


HASH = bytes.fromhex("010966776006953d5567439e5e39f86a0d273bee")


class OfficialVectorsTest(unittest.TestCase):
    """Bekannte Vektoren (Bitcoin-Wiki, BIP173) pruefen die Decoder selbst."""

    def test_base58_wiki_example(self):
        self.assertEqual(A.base58check_decode("16UwLL9Risc3QfPqBUvKofHmBQ7wMtjvM"), (0, HASH))

    def test_base58_bad_checksum_and_chars(self):
        for bad in ("16UwLL9Risc3QfPqBUvKofHmBQ7wMtjvN", "16UwLL9Risc3QfPqBUvKofHmBQ7wMtjv0", "1", ""):
            with self.assertRaises(A.AddressError):
                A.base58check_decode(bad)

    def test_bech32_bip173_valid_vectors(self):
        hrp, values, spec = A.bech32_decode("BC1QW508D6QEJXTDG4Y5R3ZARVARY0C5XW7KV8F3T4")
        self.assertEqual((hrp, spec, values[0]), ("bc", "bech32", 0))
        self.assertEqual(bytes(A._convert_bits(values[1:], 5, 8, False)).hex(), "751e76e8199196d454941c45d1b3a323f1433bd6")
        hrp, values, _ = A.bech32_decode("tb1qrp33g0q5c5txsp9arysrx4k6zdkfs4nce4xj0gdcccefvpysxf3q0sl5k7")
        self.assertEqual(hrp, "tb")
        self.assertEqual(bytes(A._convert_bits(values[1:], 5, 8, False)).hex(),
                         "1863143c14c5166804bd19203356da136c985678cd4d27a1b8c6329604903262")

    def test_bech32_bip173_invalid_vectors(self):
        for bad in ("bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t5",      # Pruefsumme
                    "BC1QW508D6QEJXTDG4Y5R3ZARVARY0C5XW7kv8f3t4",       # gemischte Schreibweise
                    "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4" + "q" * 60,  # zu lang
                    "1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4",          # kein HRP
                    "bc1", "bc1qq"):
            with self.assertRaises(A.AddressError, msg=bad):
                A.bech32_decode(bad)


class DigiByteAddressTest(unittest.TestCase):
    def test_prefix_letters_match_core_parameters(self):
        for _ in range(300):
            h = os.urandom(20)
            self.assertEqual(b58encode(30, h)[0], "D")    # PUBKEY_ADDRESS 30
            self.assertEqual(b58encode(63, h)[0], "S")    # SCRIPT_ADDRESS 63
            self.assertEqual(b58encode(5, h)[0], "3")     # SCRIPT_ADDRESS_OLD 5

    def test_mainnet_p2pkh_and_p2sh_scripts(self):
        pk = A.decode_address(b58encode(30, HASH), "main")
        self.assertEqual((pk.kind, pk.script), ("p2pkh", b"\x76\xa9\x14" + HASH + b"\x88\xac"))
        sh = A.decode_address(b58encode(63, HASH), "main")
        self.assertEqual((sh.kind, sh.script), ("p2sh", b"\xa9\x14" + HASH + b"\x87"))

    def test_old_p2sh_prefix_is_accepted_on_mainnet(self):
        sh = A.decode_address(b58encode(5, HASH), "main")
        self.assertEqual((sh.kind, sh.script), ("p2sh", b"\xa9\x14" + HASH + b"\x87"))

    def test_known_mainnet_address_checked_with_real_core(self):
        """Gegen digibyted 9.26.7 (validateaddress, Mainnet) geprueft: scriptPubKey stimmt."""
        t = A.decode_address("DAzY8UGC1uKqAYuzVCrgYgkekutP6PtRhh", "main")
        self.assertEqual((t.kind, t.script_hex), ("p2pkh", "76a91440325f552f4f388f31531d1a024d3af445b1215088ac"))

    def test_mainnet_segwit_v0_scripts(self):
        wpkh = A.decode_address(bech32_encode("dgb", 0, HASH), "main")
        self.assertEqual((wpkh.kind, wpkh.script), ("p2wpkh", b"\x00\x14" + HASH))
        prog = hashlib.sha256(b"x").digest()
        wsh = A.decode_address(bech32_encode("dgb", 0, prog), "main")
        self.assertEqual((wsh.kind, wsh.script), ("p2wsh", b"\x00\x20" + prog))
        up = A.decode_address(bech32_encode("dgb", 0, HASH).upper(), "main")
        self.assertEqual(up.script, wpkh.script)
        self.assertEqual(up.address, wpkh.address)

    def test_testnet_and_regtest(self):
        self.assertEqual(A.decode_address(b58encode(126, HASH), "test").kind, "p2pkh")
        self.assertEqual(A.decode_address(b58encode(140, HASH), "regtest").kind, "p2sh")
        self.assertEqual(A.decode_address(bech32_encode("dgbt", 0, HASH), "test").kind, "p2wpkh")
        self.assertEqual(A.decode_address(bech32_encode("dgbrt", 0, HASH), "regtest").kind, "p2wpkh")

    def test_wrong_network_is_reported(self):
        cases = [(b58encode(126, HASH), "main"), (b58encode(30, HASH), "test"),
                 (bech32_encode("dgbt", 0, HASH), "main"), (bech32_encode("dgb", 0, HASH), "regtest"),
                 (bech32_encode("dgbrt", 0, HASH), "test")]
        for addr, net in cases:
            with self.assertRaises(A.AddressError) as ctx:
                A.decode_address(addr, net)
            self.assertIn("network", str(ctx.exception), addr)

    def test_bitcoin_and_peercoin_addresses_are_rejected(self):
        for addr in ("16UwLL9Risc3QfPqBUvKofHmBQ7wMtjvM", "BC1QW508D6QEJXTDG4Y5R3ZARVARY0C5XW7KV8F3T4",
                     b58encode(55, HASH), bech32_encode("pc", 0, HASH)):
            with self.assertRaises(A.AddressError):
                A.decode_address(addr, "main")

    def test_taproot_and_v0_wrong_spec_rejected(self):
        prog = os.urandom(32)
        with self.assertRaises(A.AddressError) as ctx:
            A.decode_address(bech32_encode("dgb", 1, prog, "bech32m"), "main")
        self.assertIn("not supported", str(ctx.exception))
        with self.assertRaises(A.AddressError):
            A.decode_address(bech32_encode("dgb", 0, HASH, "bech32m"), "main")   # v0 mit Bech32m ist ungueltig
        with self.assertRaises(A.AddressError):
            A.decode_address(bech32_encode("dgb", 0, os.urandom(25)), "main")   # v0 mit 25 Byte

    def test_garbage_and_whitespace(self):
        good = b58encode(30, HASH)
        self.assertEqual(A.decode_address("  " + good + "\n", "main").address, good)
        for bad in ("", "   ", good[:-1], good + "x", "D 1234", "D" + "1" * 30, None, 5):
            with self.assertRaises(A.AddressError, msg=repr(bad)):
                A.decode_address(bad, "main")
        with self.assertRaises(A.AddressError):
            A.decode_address(good, "signet")

    def test_base58_address_that_looks_like_a_bech32_prefix_still_works(self):
        """Ein gueltiges Base58-P2PKH kann mit 'DGb1' beginnen und gleicht dann (kleingeschrieben) dem Bech32-Praefix.
        Weil Gross-/Kleinschreibung gemischt ist, scheitert Bech32 und der Decoder faellt auf Base58 zurueck."""
        addr = b58encode(30, bytes.fromhex("7d8fef0b9bb627e438e5b1d7b4ff0f265b14de89"))
        self.assertEqual(addr[:4], "DGb1")
        t = A.decode_address(addr, "main")
        self.assertEqual((t.kind, t.script[3:23].hex()), ("p2pkh", "7d8fef0b9bb627e438e5b1d7b4ff0f265b14de89"))

    def test_bech32_failure_falls_back_to_base58(self):
        good = b58encode(30, HASH)
        weird = b58encode(200, HASH)
        with self.assertRaises(A.AddressError) as ctx:
            A.decode_address(weird, "main")
        self.assertIn("version byte", str(ctx.exception))
        self.assertEqual(A.decode_address(good, "main").kind, "p2pkh")


class VerifyWithNodeTest(unittest.TestCase):
    def setUp(self):
        self.target = A.decode_address(b58encode(30, HASH), "main")

    def run_with(self, handler):
        with FakeNode() as fake:
            fake.handlers["validateaddress"] = handler
            return A.verify_with_node(RpcClient(fake.url, USER, PASSWORD, timeout=3), self.target)

    def test_confirmed(self):
        ok, why = self.run_with(lambda p: {"isvalid": True, "address": p[0], "scriptPubKey": self.target.script_hex,
                                           "isscript": False, "iswitness": False})
        self.assertTrue(ok, why)

    def test_script_mismatch_is_not_confirmed(self):
        ok, why = self.run_with(lambda p: {"isvalid": True, "scriptPubKey": "a914" + "00" * 20 + "87"})
        self.assertFalse(ok)
        self.assertIn("differs", why)

    def test_invalid_missing_field_and_errors(self):
        self.assertFalse(self.run_with(lambda p: {"isvalid": False, "error": "x"})[0])
        self.assertFalse(self.run_with(lambda p: {"isvalid": True})[0])
        self.assertFalse(self.run_with(lambda p: None)[0])

        def boom(p):
            raise FakeRpcError(-5, "bad")
        self.assertFalse(self.run_with(boom)[0])


if __name__ == "__main__":
    unittest.main()
