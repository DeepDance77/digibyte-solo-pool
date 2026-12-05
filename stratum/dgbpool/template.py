"""getblocktemplate lesen, pruefen und typisieren (Phase 4).

Verhalten laut DigiByte Core 9.26.7 (Quellcode gelesen, src/rpc/mining.cpp, node/miner.cpp):
- DigiByte hat fuenf Mining-Algorithmen. Der Algorithmus ist der ZWEITE Parameter von getblocktemplate
  (Name "sha256d"); ohne Angabe liefert der Core die Vorlage fuer seinen Standardalgorithmus (Scrypt).
  Dieser Pool fordert IMMER "sha256d" an und verwirft jede Vorlage, die nicht SHA256d ist.
- Aufruf mit {"rules": ["segwit"]}; ohne Regel antwortet der Core mit Fehler.
- `coinbasevalue` = Subsidy + Gebuehren (vout[0] der Vorlage). Der Pool zahlt genau diesen Wert aus.
- Der Algorithmus steckt in den Versionsbits (nVersion & 0x0F00; SHA256d = 2 << 8). Der Block-Hash ist
  ein normales SHA256d ueber den 80-Byte-Header.
- `target` = SetCompact(bits) als 64-stelliger Hex-String.
- Die Vorlage enthaelt eine Dummy-Coinbase (OP_TRUE); der Pool baut seine eigene.
- Auf Mainnet liefert der Core Fehler -9 (keine Peers) bzw. -10 (Initial Block Download).
- Long-Poll: `longpollid` mitsenden; der Core antwortet bei neuem Block oder, nach 1 Minute,
  bei geaenderten Transaktionen.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field

from dgbcommon.rpc import (RPC_CLIENT_IN_INITIAL_DOWNLOAD, RPC_CLIENT_NOT_CONNECTED, RpcClient,
                           RpcError, RpcWarmup)
from dgbcommon.units import COIN

from .target import check_pow_bits, compact_to_target, target_hex

ALGO_NAME = "sha256d"
BLOCK_VERSION_ALGO_MASK = 15 << 8     # primitives/block.h: BLOCK_VERSION_ALGO
BLOCK_VERSION_SHA256D = 2 << 8        # primitives/block.h: BLOCK_VERSION_SHA256D
MIN_BLOCK_VERSION = BLOCK_VERSION_SHA256D  # jede SHA256d-Version ist mindestens so gross; die genaue Pruefung steht in parse_template
MAX_REWARD_UNITS = 100_000 * COIN     # Regtest liefert 72.000 DGB; ueber 100.000 DGB warnt der Pool nur
WITNESS_COMMITMENT_PREFIX = bytes.fromhex("6a24aa21a9ed")
GBT_RULES = ["segwit"]


class TemplateError(Exception):
    """Vorlage unbrauchbar. `code` ist ein stabiler, maschinenlesbarer Grund."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code


class TemplateNotReady(Exception):
    """Node kann (noch) keine Vorlage liefern: Warmup, keine Peers oder IBD."""


@dataclass(frozen=True)
class TemplateTx:
    data: str   # komplette Transaktion als Hex (inkl. Witness)
    txid: str   # Anzeigeformat (Big-Endian-Hex)
    wtxid: str
    fee: int
    weight: int
    sigops: int


@dataclass(frozen=True)
class BlockTemplate:
    version: int
    prev_hash: str          # Anzeigeformat
    height: int
    bits: int
    bits_hex: str
    target: int
    coinbase_value: int     # Einheiten (COIN = 1.000.000), ohne Gebuehren
    curtime: int
    mintime: int
    longpollid: str
    transactions: tuple[TemplateTx, ...]
    witness_commitment: bytes | None
    template_id: str
    noncerange: str = "00000000ffffffff"
    sigoplimit: int | None = None
    sizelimit: int | None = None
    weightlimit: int | None = None
    mutable: tuple[str, ...] = ()
    rules: tuple[str, ...] = ()
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def target_hex(self) -> str:
        return target_hex(self.target)

    @property
    def total_fees(self) -> int:
        """Nur zur Anzeige. Gebuehren sind NICHT Teil des erlaubten Coinbase-Werts."""
        return sum(t.fee for t in self.transactions)


def _is_hex(s: object, nbytes: int | None = None) -> bool:
    if not isinstance(s, str) or len(s) % 2:
        return False
    try:
        raw = bytes.fromhex(s)
    except ValueError:
        return False
    return nbytes is None or len(raw) == nbytes


def _int(raw: dict, key: str, *, minimum: int | None = None) -> int:
    v = raw.get(key)
    if isinstance(v, bool) or not isinstance(v, int):
        raise TemplateError("bad-field", f"{key} missing or not an integer")
    if minimum is not None and v < minimum:
        raise TemplateError("bad-field", f"{key} below {minimum}")
    return v


def parse_template(raw: dict, *, pow_limit: int | None = None) -> BlockTemplate:
    if not isinstance(raw, dict):
        raise TemplateError("bad-template", "not an object")
    warnings: list[str] = []

    version = _int(raw, "version")
    if version < MIN_BLOCK_VERSION or version > 2**31 - 1:
        raise TemplateError("bad-version", f"version {version} out of range")
    if version & BLOCK_VERSION_ALGO_MASK != BLOCK_VERSION_SHA256D:
        raise TemplateError("wrong-algo", f"version {version:#x} does not carry the SHA256d algorithm bits")
    pow_algo = raw.get("pow_algo")
    if pow_algo is not None and pow_algo != ALGO_NAME:
        raise TemplateError("wrong-algo", f"template is for algorithm {pow_algo!r}, expected {ALGO_NAME!r}")
    height = _int(raw, "height", minimum=1)
    coinbase_value = _int(raw, "coinbasevalue", minimum=1)
    curtime = _int(raw, "curtime", minimum=1)
    mintime = _int(raw, "mintime", minimum=1)
    if curtime < mintime:
        raise TemplateError("bad-time", "curtime below mintime")

    prev = raw.get("previousblockhash")
    if not _is_hex(prev, 32):
        raise TemplateError("bad-field", "previousblockhash must be 64 hex chars")

    bits_hex = raw.get("bits")
    if not isinstance(bits_hex, str) or len(bits_hex) != 8 or not _is_hex(bits_hex):
        raise TemplateError("bad-bits", "bits must be 8 hex chars")
    bits = int(bits_hex, 16)
    comp = compact_to_target(bits)
    if pow_limit is not None:
        ok, why = check_pow_bits(bits, pow_limit)
        if not ok:
            raise TemplateError("bad-bits", f"bits fail CheckProofOfWork preconditions ({why})")
    elif comp.negative or comp.overflow or comp.target == 0:
        raise TemplateError("bad-bits", "negative, zero or overflowing target")

    tgt = raw.get("target")
    if not _is_hex(tgt, 32):
        raise TemplateError("bad-field", "target must be 64 hex chars")
    if int(tgt, 16) != comp.target:
        raise TemplateError("target-bits-mismatch", "target does not equal SetCompact(bits)")

    if raw.get("noncerange", "00000000ffffffff") != "00000000ffffffff":
        raise TemplateError("bad-field", "unexpected noncerange")

    longpollid = raw.get("longpollid", "")
    if not isinstance(longpollid, str):
        raise TemplateError("bad-field", "longpollid must be a string")

    txs: list[TemplateTx] = []
    for i, t in enumerate(raw.get("transactions") or []):
        if (not isinstance(t, dict) or not _is_hex(t.get("data")) or not _is_hex(t.get("txid"), 32)
                or not _is_hex(t.get("hash"), 32)):
            raise TemplateError("bad-tx", f"transaction {i} malformed")
        txs.append(TemplateTx(t["data"], t["txid"], t["hash"], int(t.get("fee", 0)),
                              int(t.get("weight", 0)), int(t.get("sigops", 0))))

    # Witness-Daten gehoeren nur in den Block, wenn die Node SegWit als AKTIV meldet ("segwit" in rules). Deshalb entscheidet allein `rules`.
    # Bitcoin-Core-Knoten melden eine verpflichtende aktive Regel mit Ausrufezeichen ("!segwit", BIP9). Auf dem Mainnet steht dort
    # deshalb ["csv", "!segwit"]; im Regtest nur ["csv"] (SegWit dort nicht aktiv).
    segwit_active = any(isinstance(r, str) and r.lstrip("!") == "segwit" for r in (raw.get("rules") or []))
    commitment: bytes | None = None
    dwc = raw.get("default_witness_commitment")
    if dwc is None:
        if segwit_active:
            warnings.append("no-witness-commitment")
    else:
        if not _is_hex(dwc, 38) or not bytes.fromhex(dwc).startswith(WITNESS_COMMITMENT_PREFIX):
            raise TemplateError("bad-witness-commitment", "expected 38 bytes starting with 6a24aa21a9ed")
        if segwit_active:
            commitment = bytes.fromhex(dwc)

    if coinbase_value > MAX_REWARD_UNITS:
        warnings.append("coinbasevalue-above-100000-dgb")
    if not segwit_active:
        warnings.append("segwit-not-in-rules")

    tid = hashlib.sha256(
        f"{prev}|{bits_hex}|{version}|{coinbase_value}|{','.join(t.txid for t in txs)}".encode()
    ).hexdigest()[:16]

    return BlockTemplate(
        version=version, prev_hash=prev, height=height, bits=bits, bits_hex=bits_hex, target=comp.target,
        coinbase_value=coinbase_value, curtime=curtime, mintime=mintime, longpollid=longpollid,
        transactions=tuple(txs), witness_commitment=commitment, template_id=tid,
        sigoplimit=raw.get("sigoplimit"), sizelimit=raw.get("sizelimit"), weightlimit=raw.get("weightlimit"),
        mutable=tuple(raw.get("mutable") or ()), rules=tuple(raw.get("rules") or ()), warnings=tuple(warnings),
    )


def fetch_template(rpc: RpcClient, *, longpollid: str | None = None, timeout: float | None = None,
                   pow_limit: int | None = None) -> BlockTemplate:
    """Blockierend. Fuer asyncio: asyncio.to_thread(fetch_template, ...)."""
    req: dict = {"rules": list(GBT_RULES)}
    if longpollid:
        req["longpollid"] = longpollid
    try:
        raw = rpc.call("getblocktemplate", [req, ALGO_NAME], timeout=timeout)
    except RpcWarmup as exc:
        raise TemplateNotReady(f"node warming up: {exc.message}") from None
    except RpcError as exc:
        if exc.code == RPC_CLIENT_NOT_CONNECTED:
            raise TemplateNotReady(f"node not connected: {exc.message}") from None
        if exc.code == RPC_CLIENT_IN_INITIAL_DOWNLOAD:
            raise TemplateNotReady(f"initial block download: {exc.message}") from None
        raise
    return parse_template(raw, pow_limit=pow_limit)


def interpret_bip22_result(result: object) -> tuple[bool, str]:
    """BIP22-Ergebnis von getblocktemplate(mode=proposal) oder submitblock.

    None = gueltig. String = Ablehnungsgrund bzw. Zwischenzustand. Nur None ist Erfolg;
    'duplicate', 'inconclusive*' und alle anderen Strings sind KEIN Erfolg.
    """
    if result is None:
        return True, "valid"
    if isinstance(result, str):
        return False, result
    return False, f"unexpected-result-type:{type(result).__name__}"


def propose_block(rpc: RpcClient, block_hex: str) -> tuple[bool, str]:
    """Prueft einen kompletten Block ohne PoW gegen den Tip (Core: TestBlockValidity).

    Core liefert dabei auch 'duplicate*' und 'inconclusive-not-best-prevblk'.
    """
    result = rpc.call("getblocktemplate", [{"mode": "proposal", "data": block_hex, "rules": list(GBT_RULES)}, ALGO_NAME])
    return interpret_bip22_result(result)


def now() -> float:
    return time.time()
