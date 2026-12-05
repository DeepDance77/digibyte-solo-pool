"""Kompletten Block aus einem Blockkandidaten bauen (Phase 8).

Serialisierung laut DigiByte Core 9.26.7 (Bitcoin-Format, primitives/block.h):
  Header (80 Byte) | Anzahl Transaktionen (Varint) | Transaktionen
Es gibt keine Blocksignatur. Der Algorithmus (SHA256d) steckt in den Versionsbits des Headers (nVersion & 0x0F00).
Die Coinbase steht mit Witness im Block, sobald die Vorlage ein Witness-Commitment hat. Die
Transaktionen der Vorlage (`data`) sind bereits vollstaendig serialisiert und werden unveraendert
uebernommen, in der Reihenfolge der Vorlage (== Reihenfolge im Merkle-Baum).

Vor der Ausgabe wird der Block mit einem ZWEITEN, unabhaengigen Weg gegengeprueft
(naiver Merkle-Baum statt Zweig, Hash erneut gegen das Netzwerk-Target).
"""
from __future__ import annotations

from .coinbase import assemble_coinbase, to_witness_serialization, varint
from .header import hash_to_int, header_hash
from .merkle import dsha256, display_to_internal, merkle_root
from .shares import BlockCandidate


class BlockBuildError(Exception):
    pass


def build_block(cand: BlockCandidate) -> bytes:
    job, tpl = cand.job, cand.job.template
    coinbase_plain = assemble_coinbase_from_job(cand)
    coinbase = to_witness_serialization(coinbase_plain) if tpl.witness_commitment is not None else coinbase_plain

    # --- Gegenpruefung auf unabhaengigem Weg ---
    ids = [dsha256(coinbase_plain)] + [display_to_internal(t.txid) for t in tpl.transactions]
    if merkle_root(ids) != cand.header[36:68]:
        raise BlockBuildError("merkle root in header does not match coinbase and template transactions")
    if cand.header[4:36] != display_to_internal(tpl.prev_hash):
        raise BlockBuildError("previous block hash in header does not match the template")
    if header_hash(cand.header) != cand.hash_digest:
        raise BlockBuildError("hash digest does not match header")
    if hash_to_int(cand.hash_digest) > tpl.target:
        raise BlockBuildError("hash does not reach the network target")

    try:
        txs = b"".join(bytes.fromhex(t.data) for t in tpl.transactions)
    except ValueError:
        raise BlockBuildError("invalid transaction data in template") from None
    return (cand.header + varint(1 + len(tpl.transactions)) + coinbase + txs)


def assemble_coinbase_from_job(cand: BlockCandidate) -> bytes:
    job = cand.job
    expected = len(cand.extranonce1) + len(cand.extranonce2)
    if expected < 3:
        raise BlockBuildError("extranonce too short")
    return job.coinb1 + cand.extranonce1 + cand.extranonce2 + job.coinb2
