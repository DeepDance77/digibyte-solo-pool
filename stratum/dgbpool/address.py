"""DigiByte-Adressen -> Auszahlscript (Phase 6).

Parameter verifiziert in kernel/chainparams.cpp (Core 9.26.7):
  main:    P2PKH 30 ('D'), P2SH 63 ('S') und alt 5 ('3'), Bech32-Praefix "dgb"
  test:    P2PKH 126,      P2SH 140,                      Bech32-Praefix "dgbt"
  regtest: P2PKH 126,      P2SH 140,                      Bech32-Praefix "dgbrt"
Es werden nur Skripte erzeugt, die der Core selbst als Standard-Adresse beschreibt:
P2PKH, P2SH, P2WPKH (Witness v0, 20 Byte), P2WSH (Witness v0, 32 Byte).
Witness v1+ (Taproot) wird bewusst abgelehnt, bis die Unterstuetzung im Pool geprueft ist.
Es werden NIE private Schluessel verarbeitet.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

from dgbcommon.rpc import RpcClient, RpcError

NETWORKS = {
    "main": {"p2pkh": 30, "p2sh": 63, "p2sh_old": 5, "hrp": "dgb"},
    "test": {"p2pkh": 126, "p2sh": 140, "hrp": "dgbt"},
    "regtest": {"p2pkh": 126, "p2sh": 140, "hrp": "dgbrt"},
}

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_INDEX = {c: i for i, c in enumerate(_B58)}
_BECH32_CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
_BECH32_CONST = 1
_BECH32M_CONST = 0x2BC830A3


class AddressError(Exception):
    pass


@dataclass(frozen=True)
class PayoutTarget:
    address: str
    network: str
    kind: str          # p2pkh | p2sh | p2wpkh | p2wsh
    script: bytes      # scriptPubKey

    @property
    def script_hex(self) -> str:
        return self.script.hex()


# -- Base58Check ------------------------------------------------------------
def base58check_decode(text: str) -> tuple[int, bytes]:
    """-> (Versionsbyte, Nutzdaten). Prueft die Pruefsumme (doppeltes SHA256)."""
    num = 0
    for ch in text:
        if ch not in _B58_INDEX:
            raise AddressError("invalid character in Base58 address")
        num = num * 58 + _B58_INDEX[ch]
    body = num.to_bytes((num.bit_length() + 7) // 8, "big")
    pad = len(text) - len(text.lstrip("1"))
    raw = b"\x00" * pad + body
    if len(raw) < 5:
        raise AddressError("address too short")
    payload, checksum = raw[:-4], raw[-4:]
    if hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4] != checksum:
        raise AddressError("bad Base58 checksum")
    return payload[0], payload[1:]


# -- Bech32 / Bech32m (BIP173, BIP350) --------------------------------------
def _polymod(values: list[int]) -> int:
    gen = [0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3]
    chk = 1
    for v in values:
        top = chk >> 25
        chk = (chk & 0x1FFFFFF) << 5 ^ v
        for i in range(5):
            chk ^= gen[i] if (top >> i) & 1 else 0
    return chk


def _hrp_expand(hrp: str) -> list[int]:
    return [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]


def bech32_decode(text: str) -> tuple[str, list[int], str]:
    """-> (hrp, Datenwerte ohne Pruefsumme, 'bech32'|'bech32m')."""
    if len(text) > 90 or any(ord(c) < 33 or ord(c) > 126 for c in text):
        raise AddressError("invalid Bech32 characters or length")
    if text.lower() != text and text.upper() != text:
        raise AddressError("mixed-case Bech32 address")
    text = text.lower()
    pos = text.rfind("1")
    if pos < 1 or pos + 7 > len(text):
        raise AddressError("invalid Bech32 separator position")
    hrp, data_part = text[:pos], text[pos + 1:]
    if any(c not in _BECH32_CHARSET for c in data_part):
        raise AddressError("invalid Bech32 data character")
    values = [_BECH32_CHARSET.index(c) for c in data_part]
    const = _polymod(_hrp_expand(hrp) + values)
    if const == _BECH32_CONST:
        spec = "bech32"
    elif const == _BECH32M_CONST:
        spec = "bech32m"
    else:
        raise AddressError("bad Bech32 checksum")
    return hrp, values[:-6], spec


def _convert_bits(data: list[int], frm: int, to: int, pad: bool) -> list[int] | None:
    acc = bits = 0
    out: list[int] = []
    maxv, max_acc = (1 << to) - 1, (1 << (frm + to - 1)) - 1
    for v in data:
        if v < 0 or v >> frm:
            return None
        acc = ((acc << frm) | v) & max_acc
        bits += frm
        while bits >= to:
            bits -= to
            out.append((acc >> bits) & maxv)
    if pad:
        if bits:
            out.append((acc << (to - bits)) & maxv)
    elif bits >= frm or ((acc << (to - bits)) & maxv):
        return None
    return out


# -- Oeffentliche API ---------------------------------------------------------
def decode_address(address: str, network: str = "main") -> PayoutTarget:
    if network not in NETWORKS:
        raise AddressError(f"unknown network {network!r}")
    if not isinstance(address, str):
        raise AddressError("address must be text")
    addr = address.strip()
    if not addr or any(c.isspace() for c in addr):
        raise AddressError("address is empty or contains whitespace")
    params = NETWORKS[network]

    # Bech32 versuchen, wenn das Praefix passt ("dgb1..."). Base58-Adressen beginnen auf Mainnet mit D, S oder 3 und
    # koennen nie mit "dgb1" anfangen. Schlaegt Bech32 fehl, wird trotzdem Base58 versucht.
    low = addr.lower()
    bech_err: AddressError | None = None
    for net, p in NETWORKS.items():
        if not low.startswith(p["hrp"] + "1"):
            continue
        try:
            hrp, _values, _spec = bech32_decode(addr)
        except AddressError as exc:
            bech_err = exc
            break
        if hrp != p["hrp"]:
            continue
        if net != network:
            raise AddressError(f"address belongs to network '{net}', not '{network}'")
        return _decode_bech32(addr, network, params["hrp"])

    try:
        version, payload = base58check_decode(addr)
    except AddressError as exc:
        raise (bech_err or exc) from None
    if len(payload) != 20:
        raise AddressError("Base58 payload must be 20 bytes")
    if version == params["p2pkh"]:
        return PayoutTarget(addr, network, "p2pkh", b"\x76\xa9\x14" + payload + b"\x88\xac")
    if version in (params["p2sh"], params.get("p2sh_old")):
        return PayoutTarget(addr, network, "p2sh", b"\xa9\x14" + payload + b"\x87")
    for net, p in NETWORKS.items():
        if net != network and version in (p["p2pkh"], p["p2sh"], p.get("p2sh_old")):
            raise AddressError(f"address belongs to network '{net}', not '{network}'")
    raise AddressError(f"unknown address version byte {version}")


def _decode_bech32(addr: str, network: str, hrp_expected: str) -> PayoutTarget:
    hrp, values, spec = bech32_decode(addr)
    if hrp != hrp_expected:
        raise AddressError("wrong Bech32 prefix for this network")
    if not values:
        raise AddressError("empty Bech32 data")
    witver = values[0]
    program = _convert_bits(values[1:], 5, 8, False)
    if program is None or not 2 <= len(program) <= 40:
        raise AddressError("invalid witness program")
    if witver == 0:
        if spec != "bech32":
            raise AddressError("witness v0 must use Bech32, not Bech32m")
        if len(program) == 20:
            return PayoutTarget(addr.lower(), network, "p2wpkh", b"\x00\x14" + bytes(program))
        if len(program) == 32:
            return PayoutTarget(addr.lower(), network, "p2wsh", b"\x00\x20" + bytes(program))
        raise AddressError("witness v0 program must be 20 or 32 bytes")
    raise AddressError(f"witness version {witver} is not supported (only v0, P2WPKH/P2WSH)")


def verify_with_node(rpc: RpcClient, target: PayoutTarget) -> tuple[bool, str]:
    """Gegenpruefung mit dem Core (`validateaddress`). Nur ein exakt gleiches scriptPubKey zaehlt.

    Wichtig, weil die Auszahlung an genau dieses Script geht. Bei jedem Zweifel: nicht bestaetigt.
    """
    try:
        res = rpc.call("validateaddress", [target.address])
    except RpcError as exc:
        return False, f"node error {exc.code}: {exc.message}"
    if not isinstance(res, dict) or res.get("isvalid") is not True:
        return False, "node says the address is invalid"
    spk = res.get("scriptPubKey")
    if not isinstance(spk, str):
        return False, "node response has no scriptPubKey (inconclusive)"
    if spk.lower() != target.script_hex:
        return False, "scriptPubKey from node differs from locally derived script"
    return True, "confirmed by node"
