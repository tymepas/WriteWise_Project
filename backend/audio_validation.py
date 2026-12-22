"""How long a recording is, read from its container without decoding the audio.

The size limit alone does not bound what a transcription costs: speech can be compressed so far that three megabytes
hold more than an hour. Transcription is billed by the minute, so the server measures the length itself and does not
rely on the browser's timer.

duration_seconds() returns the length in seconds, or None when it cannot be read with confidence. It never raises: the
bytes come from the network and may be anything. Each parser walks the file once and stops at the first thing it does
not understand.
"""
from typing import Optional

MAX_ELEMENTS = 200_000      # no recording within the size limit needs more steps than this


def duration_seconds(data: bytes, container: Optional[str]) -> Optional[float]:
    parser = {"webm": _webm, "ogg": _ogg, "wav": _wav, "mp4": _mp4, "flac": _flac}.get(container or "")
    if parser is None:
        return None             # for example MP3: no reliable length without reading every frame
    try:
        seconds = parser(data)
    except Exception:
        return None
    return seconds if seconds is not None and 0 < seconds < 86_400 else None


def _uint(data: bytes) -> int:
    return int.from_bytes(data, "big")


def _float(data: bytes) -> Optional[float]:
    """A big-endian IEEE 754 number of 4 or 8 bytes; None for infinities and NaN."""
    bits, exponent_bits, fraction_bits = (_uint(data), 8, 23) if len(data) == 4 else (_uint(data), 11, 52)
    exponent = (bits >> fraction_bits) & ((1 << exponent_bits) - 1)
    fraction = bits & ((1 << fraction_bits) - 1)
    if exponent == (1 << exponent_bits) - 1:
        return None
    bias = (1 << (exponent_bits - 1)) - 1
    value = (fraction / (1 << fraction_bits) + (1 if exponent else 0)) * 2.0 ** ((exponent or 1) - bias)
    return -value if bits >> (exponent_bits + fraction_bits) else value


# ---------- WebM (Matroska) ----------

_SEGMENT, _INFO, _CLUSTER, _BLOCK_GROUP = 0x18538067, 0x1549A966, 0x1F43B675, 0xA0
_TIMECODE_SCALE, _DURATION, _CLUSTER_TIME, _SIMPLE_BLOCK, _BLOCK = 0x2AD7B1, 0x4489, 0xE7, 0xA3, 0xA1
_ENTER = {_SEGMENT, _INFO, _CLUSTER, _BLOCK_GROUP}     # read what is inside; everything else is skipped by its size


def _vint(data: bytes, at: int, keep_marker: bool):
    """An EBML variable-length integer: (value, bytes used, all value bits set), or None."""
    if at >= len(data) or data[at] == 0:
        return None
    length = 9 - data[at].bit_length()
    if at + length > len(data):
        return None
    value = _uint(data[at:at + length])
    if keep_marker:
        return value, length, False
    bits = 7 * length
    value &= (1 << bits) - 1
    return value, length, value == (1 << bits) - 1


def _webm(data: bytes) -> Optional[float]:
    at, scale, cluster, last, declared = 0, 1_000_000, 0, None, None
    for _ in range(MAX_ELEMENTS):
        head = _vint(data, at, True)
        if head is None:
            break
        element, used, _ = head
        size = _vint(data, at + used, False)
        if size is None:
            break
        length, size_used, unknown = size
        start = at + used + size_used
        if element in _ENTER:
            at = start                      # also when the size is "unknown", as live recordings write it
            continue
        if unknown or start + length > len(data):
            break
        body = data[start:start + length]
        if element == _TIMECODE_SCALE and body:
            scale = _uint(body)
        elif element == _DURATION and len(body) in (4, 8):
            declared = _float(body)
        elif element == _CLUSTER_TIME:
            cluster = _uint(body)
        elif element in (_SIMPLE_BLOCK, _BLOCK):
            track = _vint(body, 0, False)
            if track is not None and len(body) >= track[1] + 2:
                relative = int.from_bytes(body[track[1]:track[1] + 2], "big", signed=True)
                last = max(last or 0, cluster + relative)
        at = start + length
    ticks = max(v for v in (last, declared) if v is not None) if (last is not None or declared is not None) else None
    if ticks is None or scale <= 0:
        return None
    return ticks * scale / 1_000_000_000 + 0.06      # the last block's own length is not written: allow one frame


# ---------- Ogg (Opus or Vorbis) ----------

def _ogg(data: bytes) -> Optional[float]:
    at, serial, rate, skip, last = 0, None, None, 0, None
    for _ in range(MAX_ELEMENTS):
        if data[at:at + 4] != b"OggS" or at + 27 > len(data):
            break
        granule = int.from_bytes(data[at + 6:at + 14], "little", signed=True)
        page_serial = data[at + 14:at + 18]
        segments = data[at + 26]
        table = data[at + 27:at + 27 + segments]
        if len(table) < segments:
            break
        payload_at = at + 27 + segments
        payload = data[payload_at:payload_at + sum(table)]
        if serial is None:
            serial = page_serial
            if payload[:8] == b"OpusHead" and len(payload) >= 12:
                rate, skip = 48_000, int.from_bytes(payload[10:12], "little")
            elif payload[:7] == b"\x01vorbis" and len(payload) >= 16:
                rate = int.from_bytes(payload[12:16], "little")
            else:
                return None
        elif page_serial == serial and granule >= 0:
            last = granule
        at = payload_at + sum(table)
    if not rate or last is None:
        return None
    return max(last - skip, 0) / rate


# ---------- WAV ----------

def _wav(data: bytes) -> Optional[float]:
    at, byte_rate = 12, None
    for _ in range(MAX_ELEMENTS):
        if at + 8 > len(data):
            break
        name, size = data[at:at + 4], int.from_bytes(data[at + 4:at + 8], "little")
        if name == b"fmt " and at + 20 <= len(data):
            byte_rate = int.from_bytes(data[at + 16:at + 20], "little")
        elif name == b"data":
            if not byte_rate:
                return None
            available = len(data) - (at + 8)
            # A recorder that streams writes 0 or the largest number as the size: then what is there counts.
            return (available if size in (0, 0xFFFFFFFF) or size > available else size) / byte_rate
        at += 8 + size + (size & 1)
    return None


# ---------- FLAC ----------

def _flac(data: bytes) -> Optional[float]:
    if data[:4] != b"fLaC" or len(data) < 26 or data[4] & 0x7F != 0:
        return None
    info = _uint(data[18:26])                # sample rate (20 bits), channels (3), bits (5), total samples (36)
    rate, samples = info >> 44, info & ((1 << 36) - 1)
    return samples / rate if rate and samples else None


# ---------- MP4 / M4A ----------

def _boxes(data: bytes, start: int, end: int):
    at = start
    for _ in range(MAX_ELEMENTS):
        if at + 8 > end:
            return
        size, name = _uint(data[at:at + 4]), data[at + 4:at + 8]
        header = 8
        if size == 1:
            if at + 16 > end:
                return
            size, header = _uint(data[at + 8:at + 16]), 16
        elif size == 0:
            size = end - at
        if size < header or at + size > end:
            return
        yield name, at + header, at + size
        at += size


def _find(data: bytes, start: int, end: int, *path: bytes):
    for name, inner, stop in _boxes(data, start, end):
        if name == path[0]:
            if len(path) == 1:
                return inner, stop
            found = _find(data, inner, stop, *path[1:])
            if found:
                return found
    return None


def _mp4(data: bytes) -> Optional[float]:
    end = len(data)
    whole = None
    header = _find(data, 0, end, b"moov", b"mvhd")
    if header:
        at = header[0]
        wide = data[at] == 1
        timescale = _uint(data[at + 20:at + 24]) if wide else _uint(data[at + 12:at + 16])
        length = _uint(data[at + 24:at + 32]) if wide else _uint(data[at + 16:at + 20])
        if timescale and length and length not in (0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
            whole = length / timescale
    # A recording written in fragments (as browsers do) keeps its length in the fragments.
    media = _find(data, 0, end, b"moov", b"trak", b"mdia", b"mdhd")
    scale = None
    if media:
        at = media[0]
        scale = _uint(data[at + 20:at + 24]) if data[at] == 1 else _uint(data[at + 12:at + 16])
    default = 0
    extends = _find(data, 0, end, b"moov", b"mvex", b"trex")
    if extends:
        default = _uint(data[extends[0] + 12:extends[0] + 16])
    total, track = 0, None
    for name, inner, stop in _boxes(data, 0, end):
        if name != b"moof":
            continue
        for part, part_at, part_end in _boxes(data, inner, stop):
            if part != b"traf":
                continue
            fragment_default, this_track = default, None
            for box, at, box_end in _boxes(data, part_at, part_end):
                flags = _uint(data[at + 1:at + 4])
                if box == b"tfhd":
                    this_track = _uint(data[at + 4:at + 8])
                    offset = at + 8 + (8 if flags & 0x1 else 0) + (4 if flags & 0x2 else 0)
                    if flags & 0x8:
                        fragment_default = _uint(data[offset:offset + 4])
                elif box == b"trun":
                    if track is None:
                        track = this_track
                    if this_track != track:
                        continue
                    count = _uint(data[at + 4:at + 8])
                    offset = at + 8 + (4 if flags & 0x1 else 0) + (4 if flags & 0x4 else 0)
                    if flags & 0x100:
                        step = 4 + (4 if flags & 0x200 else 0) + (4 if flags & 0x400 else 0) + (4 if flags & 0x800 else 0)
                        if count > MAX_ELEMENTS or offset + count * step > box_end:
                            return None
                        total += sum(_uint(data[offset + i * step:offset + i * step + 4]) for i in range(count))
                    else:
                        total += count * fragment_default
    fragments = total / scale if total and scale else None
    lengths = [v for v in (whole, fragments) if v]
    return max(lengths) if lengths else None
