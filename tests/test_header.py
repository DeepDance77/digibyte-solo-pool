"""Header-/Hash-Tests gegen echte DigiByte-Daten.

Referenzdaten stammen vom echten digibyted 9.26.7: der Mainnet-Genesisblock (offline gestartete Mainnet-Node) und ein
von diesem Pool im Regtest gefundener SHA256d-Block (Hoehe 106, vom Core angenommen, `getblockheader`). Das ist eine
Referenz, die unabhaengig von diesem Projekt ist.
"""
import struct
import unittest

from dgbpool import coinbase as C
from dgbpool.header import (HEADER_SIZE, apply_version_bits, hash_display, hash_to_int, header_hash,
                            pack_header)
from dgbpool.merkle import dsha256, display_to_internal, internal_to_display
from dgbpool.shares import share_target
from dgbpool.target import DIFF1_TARGET, compact_to_target

# Mainnet-Genesisblock (getblockheader/getblock 0). Sein Proof-of-Work ist Scrypt; hier zaehlen nur Serialisierung und Merkle-Wurzel.
GENESIS_TX = ("01000000010000000000000000000000000000000000000000000000000000000000000000ffffffff4d04ffff001d01044555534120546f6461793a2031302f4a616e2f"
              "323031342c205461726765743a20446174612073746f6c656e2066726f6d20757020746f203131304d20637573746f6d657273ffffffff01401f0000000000000200ac00000000")
GENESIS_MERKLE = "72ddd9496b004221ed0557358846d9248ecd4c440ebd28ed901efc18757d0fad"
GENESIS_HEADER_HEX = ("010000000000000000000000000000000000000000000000000000000000000000000000ad0f7d7518fc1e90ed28bd0e444ccd8e24d94688355705ed2142006b49d9dd72"
                      "6a62d052f0ff0f1e24592500")

# SHA256d-Block aus dem Regtest (vom echten Core angenommen). Der Blockhash ist hier SHA256d des Headers.
MERKLE = "7b656b7c5a2776f17974451d1eb355f83c7ccb1e9e6cd53de9f57c0097d2db70"
PREV = "eef27feefd4841f0abe81f621645dfc12dac4b5f997302aada515d007e28a9c2"
SHA_BLOCK = (536871426, PREV, MERKLE, 1796463353, 0x207FFFFF, 2,
             "07e3bea02fbb5ebad1b7fd875a439c95249232e0785d1e74a0ac951fbc5343c4")
SHA_HEADER_HEX = ("02020020c2a9287e005d51daaa0273995f4bac2dc1df4516621fe8abf04148fdee7ff2ee70dbd297007cf5e93dd56c9e1ecb7c3cf855b31e1d457479f176275a7c6b657b"
                  "f9da136bffff7f2002000000")


def sha_header(**over) -> bytes:
    version, prev, merkle, ntime, bits, nonce, _ = SHA_BLOCK
    f = dict(version=version, prev_internal=display_to_internal(prev), merkle_internal=display_to_internal(merkle),
             ntime=ntime, nbits=bits, nonce=nonce)
    f.update(over)
    return pack_header(**f)


class ReferenceTest(unittest.TestCase):
    def test_genesis_merkle_root_matches_core(self):
        """Prueft SHA256d, Serialisierung und Byte-Reihenfolge gegen den echten Genesisblock."""
        self.assertEqual(internal_to_display(dsha256(bytes.fromhex(GENESIS_TX))), GENESIS_MERKLE)

    def test_genesis_header_layout_matches_core(self):
        h = pack_header(1, b"\x00" * 32, display_to_internal(GENESIS_MERKLE), 1389388394, 0x1E0FFFF0, 2447652)
        self.assertEqual(h.hex(), GENESIS_HEADER_HEX)

    def test_sha256d_block_header_and_hash_match_core(self):
        h = sha_header()
        self.assertEqual(len(h), HEADER_SIZE)
        self.assertEqual(h.hex(), SHA_HEADER_HEX)
        self.assertEqual(hash_display(header_hash(h)), SHA_BLOCK[6])

    def test_block_hash_meets_its_target(self):
        self.assertLessEqual(hash_to_int(header_hash(sha_header())), compact_to_target(SHA_BLOCK[4]).target)

    def test_changing_any_field_breaks_the_hash(self):
        for field, value in (("version", 2), ("ntime", SHA_BLOCK[3] + 1), ("nbits", SHA_BLOCK[4] - 1), ("nonce", SHA_BLOCK[5] + 1),
                             ("prev_internal", b"\x01" + b"\x00" * 31), ("merkle_internal", b"\x00" * 32)):
            self.assertNotEqual(hash_display(header_hash(sha_header(**{field: value}))), SHA_BLOCK[6], field)

    def test_wrong_byte_order_would_not_match(self):
        """Dokumentiert, warum die Reihenfolge wichtig ist: Anzeige-Merkle statt interner Reihenfolge."""
        wrong = sha_header(merkle_internal=bytes.fromhex(MERKLE))
        self.assertNotEqual(hash_display(header_hash(wrong)), SHA_BLOCK[6])


class HeaderLayoutTest(unittest.TestCase):
    def test_field_positions_little_endian(self):
        prev, merkle = bytes(range(32)), bytes(range(32, 64))
        h = pack_header(6, prev, merkle, 0x65A1B2C3, 0x1D00FFFF, 0xDEADBEEF)
        self.assertEqual(h[0:4], b"\x06\x00\x00\x00")
        self.assertEqual(h[4:36], prev)
        self.assertEqual(h[36:68], merkle)
        self.assertEqual(h[68:72], bytes.fromhex("c3b2a165"))
        self.assertEqual(h[72:76], bytes.fromhex("ffff001d"))
        self.assertEqual(h[76:80], bytes.fromhex("efbeadde"))

    def test_hash_value_and_display(self):
        digest = bytes(range(32))
        self.assertEqual(hash_display(digest), bytes(reversed(range(32))).hex())
        self.assertEqual(hash_to_int(digest), int.from_bytes(digest, "little"))
        zeros_first = b"\xff" * 28 + b"\x00" * 4     # hohe Bytes null -> kleiner Wert, Anzeige beginnt mit Nullen
        self.assertTrue(hash_display(zeros_first).startswith("00000000"))
        self.assertLess(hash_to_int(zeros_first), 2**224)

    def test_input_validation(self):
        ok = dict(version=6, prev_internal=b"\x00" * 32, merkle_internal=b"\x00" * 32, ntime=1, nbits=1, nonce=1)
        pack_header(**ok)
        for bad in (dict(version=-1), dict(version=2**31), dict(prev_internal=b"\x00" * 31),
                    dict(merkle_internal=b""), dict(ntime=2**32), dict(nbits=-1), dict(nonce=2**32)):
            with self.assertRaises(ValueError, msg=bad):
                pack_header(**{**ok, **bad})
        with self.assertRaises(ValueError):
            header_hash(b"\x00" * 79)


class VersionBitsTest(unittest.TestCase):
    MASK = 0x1FFFE000

    def test_none_keeps_job_version(self):
        self.assertEqual(apply_version_bits(6, None, self.MASK), 6)

    def test_rolled_bits_replace_only_masked_bits(self):
        self.assertEqual(apply_version_bits(6, 0x00002000, self.MASK), 0x2006)
        self.assertEqual(apply_version_bits(6, 0x1FFFE000, self.MASK), 0x1FFFE006)
        self.assertEqual(apply_version_bits(6, 0xFFFFFFFF, self.MASK), 0x1FFFE006)   # ausserhalb der Maske ignoriert

    def test_rolling_never_drops_below_version_6(self):
        for vb in (0, 0x2000, 0x1FFFE000, 0xFFFFFFFF, 0x12345678):
            self.assertGreaterEqual(apply_version_bits(6, vb, self.MASK), 6)

    def test_zero_mask_ignores_bits(self):
        self.assertEqual(apply_version_bits(6, 0x2000, 0), 6)


class ShareTargetTest(unittest.TestCase):
    def test_reference_points(self):
        self.assertEqual(share_target(1), DIFF1_TARGET)
        self.assertEqual(share_target(2), DIFF1_TARGET // 2)
        self.assertEqual(share_target(0.5), DIFF1_TARGET * 2)
        self.assertEqual(share_target(256), DIFF1_TARGET >> 8)

    def test_exact_for_large_values_no_float_rounding(self):
        self.assertEqual(share_target(2**40), DIFF1_TARGET >> 40)
        self.assertEqual(share_target(1_000_000), DIFF1_TARGET // 1_000_000)

    def test_monotonic_and_capped(self):
        values = [share_target(d) for d in (0.001, 0.5, 1, 7, 1000, 1e9)]
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertEqual(share_target(1e-300), 2**256 - 1)

    def test_invalid(self):
        for bad in (0, -1, float("nan"), float("inf"), "1", None, True):
            with self.assertRaises(ValueError, msg=bad):
                share_target(bad)


if __name__ == "__main__":
    unittest.main()
