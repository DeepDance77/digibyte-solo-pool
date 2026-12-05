"""Test-only: unabhaengiger Decoder, der DigiByte Cores UnserializeTransaction nachbildet
(primitives/transaction.h, 9.26.7; Bitcoin-Format ohne nTime). Wirft bei allem, was der Core ablehnen wuerde."""
import struct


class DecodeError(Exception):
    pass


class Reader:
    def __init__(self, data):
        self.d, self.i = data, 0

    def take(self, n):
        if self.i + n > len(self.d):
            raise DecodeError("unexpected end of data")
        out = self.d[self.i:self.i + n]
        self.i += n
        return out

    def u8(self):
        return self.take(1)[0]

    def u32(self):
        return struct.unpack("<I", self.take(4))[0]

    def i32(self):
        return struct.unpack("<i", self.take(4))[0]

    def i64(self):
        return struct.unpack("<q", self.take(8))[0]

    def compact(self):
        b = self.u8()
        if b < 0xFD:
            return b
        if b == 0xFD:
            return struct.unpack("<H", self.take(2))[0]
        if b == 0xFE:
            return self.u32()
        return struct.unpack("<Q", self.take(8))[0]

    def vbytes(self):
        return self.take(self.compact())


def _vin(r):
    out = []
    for _ in range(r.compact()):
        h, n = r.take(32), r.u32()
        out.append({"prev_hash": h, "prev_n": n, "script_sig": r.vbytes(), "sequence": r.u32(), "witness": []})
    return out


def _vout(r):
    return [{"value": r.i64(), "script": r.vbytes()} for _ in range(r.compact())]


def decode_tx(raw: bytes) -> dict:
    r = Reader(raw)
    tx = read_tx(r)
    if r.i != len(raw):
        raise DecodeError("trailing bytes")
    return tx


def serialize_nonwitness(tx: dict) -> bytes:
    """Serialisierung OHNE Witness (Grundlage der txid), aus einer decodierten Transaktion."""
    def cs(n):
        return bytes([n]) if n < 0xFD else b"\xfd" + struct.pack("<H", n)
    out = struct.pack("<i", tx["version"])
    out += cs(len(tx["vin"]))
    for i in tx["vin"]:
        out += i["prev_hash"] + struct.pack("<I", i["prev_n"]) + cs(len(i["script_sig"])) + i["script_sig"] \
            + struct.pack("<I", i["sequence"])
    out += cs(len(tx["vout"]))
    for o in tx["vout"]:
        out += struct.pack("<q", o["value"]) + cs(len(o["script"])) + o["script"]
    return out + struct.pack("<I", tx["locktime"])


def read_tx(r):
    version = r.i32()
    flags = 0
    vin = _vin(r)
    if len(vin) == 0:                      # Dummy-Marker gelesen
        flags = r.u8()
        if flags != 0:
            vin = _vin(r)
            vout = _vout(r)
        else:
            vout = []
    else:
        vout = _vout(r)
    if flags & 1:
        flags ^= 1
        for txin in vin:
            txin["witness"] = [r.vbytes() for _ in range(r.compact())]
        if not any(txin["witness"] for txin in vin):
            raise DecodeError("Superfluous witness record")
    if flags:
        raise DecodeError("Unknown transaction optional data")
    locktime = r.u32()
    return {"version": version, "vin": vin, "vout": vout, "locktime": locktime}
