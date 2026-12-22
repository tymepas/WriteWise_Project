"""Small synthetic recordings for the tests, built byte by byte in the shapes browsers record: WebM and Ogg with one
Opus track, MP4 with one AAC track (plain and in fragments), and uncompressed WAV. The audio packets are valid in
form and silent in content. Nothing here is a recording of a person."""
import struct


def _size(n: int) -> bytes:
    """An EBML element size."""
    if n < 127:
        return bytes([0x80 | n])
    if n < 16383:
        return (0x4000 | n).to_bytes(2, "big")
    return (0x10000000 | n).to_bytes(4, "big")


def _element(ident: bytes, body: bytes) -> bytes:
    return ident + _size(len(body)) + body


UNKNOWN = b"\x01\xff\xff\xff\xff\xff\xff\xff"
OPUS_60_MS, OPUS_20_MS = b"\x18", b"\x08"          # first byte of a packet: one frame of 60 or of 20 milliseconds


def webm_opus(seconds: float, *, packet: bytes = OPUS_60_MS, packet_ms: int = 60, codec: bytes = b"A_OPUS", track_type: int = 2,
              tracks: int = 1, declared_seconds: float = None, lacing: int = 0, pad_to: int = None, extra_track_entry: bytes = b"") -> bytes:
    """A live-recording-shaped WebM: unknown-size segment and clusters, one block per Opus packet.
    declared_seconds stretches or shrinks the timestamps without changing the audio."""
    count = round(seconds * 1000 / packet_ms)
    step = packet_ms if declared_seconds is None else declared_seconds * 1000 / max(count, 1)
    entries = b"".join(_element(b"\xae", _element(b"\xd7", bytes([n + 1])) + _element(b"\x83", bytes([track_type]))
                                + _element(b"\x86", codec) + extra_track_entry) for n in range(tracks))
    out = [_element(b"\x1a\x45\xdf\xa3", _element(b"\x42\x82", b"webm")), b"\x18\x53\x80\x67" + UNKNOWN,
           _element(b"\x15\x49\xa9\x66", _element(b"\x2a\xd7\xb1", (1_000_000).to_bytes(3, "big"))), _element(b"\x16\x54\xae\x6b", entries)]
    cluster_start = None
    for i in range(count):
        at = int(i * step)
        if cluster_start is None or at - cluster_start > 30_000:
            cluster_start = at
            out.append(b"\x1f\x43\xb6\x75" + UNKNOWN + _element(b"\xe7", struct.pack(">I", at)))
        out.append(_element(b"\xa3", b"\x81" + struct.pack(">h", at - cluster_start) + bytes([0x80 | lacing]) + packet + (b"\x00\x00" if packet else b"")))
    data = b"".join(out)
    if pad_to is not None:                            # a Void element, which every reader skips
        room = pad_to - len(data) - 5
        data += b"\xec" + (0x10000000 | room).to_bytes(4, "big") + b"\x00" * room
    return data


def _page(granule: int, sequence: int, packets: list, *, serial: bytes = b"\x01\x00\x00\x00", continued: bool = False) -> bytes:
    table = b"".join(bytes([255] * (len(p) // 255) + [len(p) % 255]) for p in packets)
    return (b"OggS\x00" + bytes([1 if continued else 0]) + struct.pack("<q", granule) + serial + struct.pack("<I", sequence)
            + b"\x00" * 4 + bytes([len(table)]) + table + b"".join(packets))


def ogg_opus(seconds: float, *, packet: bytes = OPUS_20_MS, packet_ms: int = 20, declared_seconds: float = None, skip: int = 312) -> bytes:
    """Ogg with one Opus stream, as Firefox records it: head, tags, then pages of packets."""
    head = b"OpusHead\x01\x01" + struct.pack("<H", skip) + struct.pack("<I", 48_000) + b"\x00\x00\x00"
    count = round(seconds * 1000 / packet_ms)
    pages, sequence = [_page(0, 0, [head]), _page(0, 1, [b"OpusTags" + b"\x00" * 8])], 2
    per_packet = (packet_ms if declared_seconds is None else declared_seconds * 1000 / max(count, 1)) * 48
    for first in range(0, count, 50):
        batch = min(50, count - first)
        pages.append(_page(int((first + batch) * per_packet) + skip, sequence, [packet + b"\x00\x00"] * batch))
        sequence += 1
    return b"".join(pages)


def _box(name: bytes, body: bytes) -> bytes:
    return struct.pack(">I", 8 + len(body)) + name + body


AAC_LC_48K_MONO = b"\x11\x88"                         # AudioSpecificConfig: AAC LC, 48,000 Hz, one channel, 1,024 samples a frame


def mp4_aac(seconds: float, *, fragments: bool = True, config: bytes = AAC_LC_48K_MONO, rate: int = 48_000, handler: bytes = b"soun",
            entry: bytes = b"mp4a", tracks: int = 1, fragment_track: int = 1, declared_seconds: float = None) -> bytes:
    """MP4 with one AAC track, written in fragments as Safari records it (or plain, with every sample in the movie)."""
    frames = round(seconds * rate / 1024)
    shown = seconds if declared_seconds is None else declared_seconds
    descriptor = lambda tag, body: bytes([tag, len(body)]) + body
    esds = b"\x00" * 4 + descriptor(0x03, b"\x00\x01\x00" + descriptor(0x04, b"\x40\x15" + b"\x00" * 11 + descriptor(0x05, config)))
    sample_entry = _box(entry, b"\x00" * 6 + b"\x00\x01" + b"\x00" * 8 + b"\x00\x01\x00\x10" + b"\x00" * 4 + struct.pack(">I", rate << 16) + _box(b"esds", esds))
    stbl = _box(b"stbl", _box(b"stsd", b"\x00" * 4 + struct.pack(">I", 1) + sample_entry)
                + _box(b"stsz", b"\x00" * 8 + struct.pack(">I", 0 if fragments else frames)))
    mdia = _box(b"mdia", _box(b"mdhd", b"\x00" * 12 + struct.pack(">II", rate, 0 if fragments else int(shown * rate)) + b"\x00" * 4)
                + _box(b"hdlr", b"\x00" * 8 + handler + b"\x00" * 13) + _box(b"minf", stbl))
    trak = _box(b"trak", _box(b"tkhd", b"\x00" * 12 + struct.pack(">I", 1) + b"\x00" * 68) + mdia)
    mvhd = _box(b"mvhd", b"\x00" * 12 + struct.pack(">II", 1000, 0 if fragments else int(shown * 1000)) + b"\x00" * 80)
    extends = _box(b"mvex", _box(b"trex", b"\x00" * 4 + struct.pack(">IIIII", 1, 1, int(1024 * shown / seconds) if seconds else 1024, 0, 0))) if fragments else b""
    out = _box(b"ftyp", b"isom\x00\x00\x02\x00isomiso5") + _box(b"moov", mvhd + trak * tracks + extends)
    if fragments:
        half = frames // 2
        for count in (half, frames - half):
            out += _box(b"moof", _box(b"mfhd", b"\x00" * 8) + _box(b"traf", _box(b"tfhd", b"\x00" * 4 + struct.pack(">I", fragment_track))
                                                                  + _box(b"trun", b"\x00" * 4 + struct.pack(">I", count)))) + _box(b"mdat", b"\x00" * 16)
    else:
        out += _box(b"mdat", b"\x00" * 16)
    return out


def wav_pcm(seconds: float, *, kind: int = 1, streaming: bool = False, rate: int = 16_000) -> bytes:
    data = b"\x00" * int(seconds * rate * 2)
    fmt = struct.pack("<HHIIHH", kind, 1, rate, rate * 2, 2, 16)
    size = 0xFFFFFFFF if streaming else len(data)
    return b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt + b"data" + struct.pack("<I", size) + data
