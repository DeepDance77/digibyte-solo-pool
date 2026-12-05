"""Coinbase-Konstruktion fuer DigiByte-Bloecke (Phase 6).

Regeln aus DigiByte Core 9.26.7 (Quellcode gelesen, siehe docs/01-bestandsaufnahme.md
und docs/06-coinbase.md):
- Transaktionsversion 2 (CTransaction::CURRENT_VERSION), Standard-Bitcoin-Format ohne nTime-Feld.
- Eingang: prevout null (32 Nullbytes, Index 0xffffffff), Sequence 0xffffffff.
- scriptSig beginnt exakt mit `CScript() << nHeight` (BIP34, Fehler bad-cb-height) und ist
  2..100 Byte lang (Fehler bad-cb-length).
- vout[0] = Belohnung an das Auszahlscript, Wert = coinbasevalue der Vorlage (enthaelt bei DigiByte Subsidy + Gebuehren, node/miner.cpp).
- Mit SegWit: vout[1] = Witness-Commitment (Wert 0, 38 Byte, aus `default_witness_commitment`),
  Witness-Stack des Eingangs = ein Element aus 32 Nullbytes.
- Groesse: Der Pool haelt die Coinbase unter 1000 Byte (eigene, vorsichtige Grenze).
- nLockTime 0.
Die txid (Merkle-Blatt) ist der Hash der Serialisierung OHNE Witness.
"""
from __future__ import annotations

from dataclasses import dataclass

from .merkle import dsha256

TX_VERSION = 2
SEQUENCE_FINAL = 0xFFFFFFFF
MAX_SCRIPTSIG = 100
MIN_SCRIPTSIG = 2
MAX_COINBASE_BYTES = 1000      # eigene, vorsichtige Obergrenze des Pools
MAX_PUSH = 75                  # einfacher Push-Opcode
WITNESS_NONCE = b"\x00" * 32
DEFAULT_TAG = b"/dgb-solo/"


class CoinbaseError(Exception):
    pass


def varint(n: int) -> bytes:
    if n < 0xFD:
        return bytes([n])
    if n <= 0xFFFF:
        return b"\xfd" + n.to_bytes(2, "little")
    if n <= 0xFFFFFFFF:
        return b"\xfe" + n.to_bytes(4, "little")
    return b"\xff" + n.to_bytes(8, "little")


def scriptnum_serialize(n: int) -> bytes:
    """CScriptNum::serialize (little-endian, Vorzeichenbit im hoechsten Byte)."""
    if n == 0:
        return b""
    neg = n < 0
    absv = -n if neg else n
    out = bytearray()
    while absv:
        out.append(absv & 0xFF)
        absv >>= 8
    if out[-1] & 0x80:
        out.append(0x80 if neg else 0x00)
    elif neg:
        out[-1] |= 0x80
    return bytes(out)


def script_push_int(n: int) -> bytes:
    """CScript::push_int64 (script.h): OP_1NEGATE, OP_1..OP_16, OP_0, sonst Daten-Push."""
    if n == -1 or 1 <= n <= 16:
        return bytes([n + 0x50])
    if n == 0:
        return b"\x00"
    data = scriptnum_serialize(n)
    return bytes([len(data)]) + data


@dataclass(frozen=True)
class CoinbaseParts:
    coinb1: bytes
    coinb2: bytes
    extranonce1_size: int
    extranonce2_size: int
    has_witness_commitment: bool
    height: int
    value: int

    @property
    def extranonce_size(self) -> int:
        return self.extranonce1_size + self.extranonce2_size


def _validate_tag(tag: bytes) -> bytes:
    if not isinstance(tag, (bytes, bytearray)) or any(b < 0x20 or b > 0x7E for b in tag) or len(tag) > 40:
        raise CoinbaseError("tag must be printable ASCII, max 40 bytes")
    return bytes(tag)


def build_coinbase_parts(*, height: int, coinbase_value: int, payout_script: bytes,
                         witness_commitment: bytes | None, extranonce1_size: int = 4,
                         extranonce2_size: int = 4, tag: bytes = DEFAULT_TAG) -> CoinbaseParts:
    if not isinstance(height, int) or height < 1:
        raise CoinbaseError("height must be >= 1")
    if not isinstance(coinbase_value, int) or isinstance(coinbase_value, bool) or not 0 < coinbase_value < 2**63:
        raise CoinbaseError("coinbase value out of range")
    if not payout_script or len(payout_script) > 100:
        raise CoinbaseError("invalid payout script")
    if not 1 <= extranonce1_size <= 8 or not 2 <= extranonce2_size <= 8:
        raise CoinbaseError("invalid extranonce sizes")
    tag = _validate_tag(tag)
    if witness_commitment is not None and (len(witness_commitment) != 38 or
                                           witness_commitment[:6] != bytes.fromhex("6a24aa21a9ed")):
        raise CoinbaseError("invalid witness commitment")

    pushed = len(tag) + extranonce1_size + extranonce2_size
    if pushed > MAX_PUSH:
        raise CoinbaseError("tag plus extranonce too long for a single push")
    height_push = script_push_int(height)
    script_sig_len = len(height_push) + 1 + pushed
    if not MIN_SCRIPTSIG <= script_sig_len <= MAX_SCRIPTSIG:
        raise CoinbaseError(f"scriptSig length {script_sig_len} outside {MIN_SCRIPTSIG}..{MAX_SCRIPTSIG}")

    coinb1 = (TX_VERSION.to_bytes(4, "little") + b"\x01" + b"\x00" * 32 + b"\xff\xff\xff\xff"
              + varint(script_sig_len) + height_push + bytes([pushed]) + tag)
    outputs = [(coinbase_value, payout_script)]
    if witness_commitment is not None:
        outputs.append((0, witness_commitment))
    coinb2 = SEQUENCE_FINAL.to_bytes(4, "little") + varint(len(outputs))
    for value, script in outputs:
        coinb2 += value.to_bytes(8, "little") + varint(len(script)) + script
    coinb2 += b"\x00\x00\x00\x00"

    parts = CoinbaseParts(coinb1, coinb2, extranonce1_size, extranonce2_size,
                          witness_commitment is not None, height, coinbase_value)
    total = len(coinb1) + parts.extranonce_size + len(coinb2)
    if witness_commitment is not None:
        total += 2 + 2 + len(WITNESS_NONCE) + 1  # Marker/Flag + Witness-Stack
    if total > MAX_COINBASE_BYTES:
        raise CoinbaseError(f"coinbase {total} bytes exceeds {MAX_COINBASE_BYTES}")
    return parts


def assemble_coinbase(parts: CoinbaseParts, extranonce1: bytes, extranonce2: bytes) -> bytes:
    """Serialisierung OHNE Witness (Grundlage der txid und des Merkle-Blatts)."""
    if len(extranonce1) != parts.extranonce1_size or len(extranonce2) != parts.extranonce2_size:
        raise CoinbaseError("extranonce size mismatch")
    return parts.coinb1 + extranonce1 + extranonce2 + parts.coinb2


def to_witness_serialization(nonwitness_tx: bytes) -> bytes:
    """Fuegt Marker/Flag und den Witness-Stack (32 Nullbytes) ein, wie ihn der Block braucht.

    Aufbau nach Core (SerializeTransaction): Version | 00 01 | vin | vout | Witness | nLockTime.
    """
    if len(nonwitness_tx) < 10:
        raise CoinbaseError("transaction too short")
    return (nonwitness_tx[:4] + b"\x00\x01" + nonwitness_tx[4:-4]
            + b"\x01" + bytes([len(WITNESS_NONCE)]) + WITNESS_NONCE + nonwitness_tx[-4:])


def coinbase_for_block(parts: CoinbaseParts, extranonce1: bytes, extranonce2: bytes) -> bytes:
    """Coinbase, wie sie im Block stehen muss (mit Witness, wenn ein Commitment existiert)."""
    raw = assemble_coinbase(parts, extranonce1, extranonce2)
    return to_witness_serialization(raw) if parts.has_witness_commitment else raw


def coinbase_txid(nonwitness_tx: bytes) -> bytes:
    """txid in interner Byte-Reihenfolge."""
    return dsha256(nonwitness_tx)
