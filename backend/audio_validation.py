"""How long a recording is, measured on the server without decoding the audio.

Transcription is billed by the minute, so the server does not believe the browser's timer, the size of the upload
(speech compresses so far that three megabytes can hold hours), or the timestamps a file declares about itself.

measured_seconds() counts the audio itself. For Opus (WebM and Ogg) every packet says in its first byte how much sound
it holds, and a decoder produces exactly that much; for AAC in MP4 every sample is one frame of a fixed length; for
uncompressed WAV the length follows from the number of bytes. The file has to be exactly what such a recording looks
like: one audio track, a codec this module can count, and every byte accounted for. Anything else raises
Unmeasurable and is refused, because a part this module did not count might still be decoded and billed.

duration_seconds() reads the declared timestamps as before. The caller takes the larger of the two, so that neither
many packets with small timestamps nor few packets with a long declared span gets through.

Both walk the file once, in a bounded number of steps, and never raise anything but Unmeasurable: the bytes come from
the network and may be anything. No dependency is needed, and nothing is decoded.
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


# ====================================================================================================================
# The length of the audio itself
# ====================================================================================================================

class Unmeasurable(Exception):
    """The recording is not one this module can count completely. `reason` names why, for the log."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def measured_seconds(data: bytes, container: Optional[str]) -> float:
    """Seconds of audio a decoder would produce from these bytes. Raises Unmeasurable for anything it cannot count."""
    counter = {"webm": _count_webm, "ogg": _count_ogg, "mp4": _count_mp4, "wav": _count_wav}.get(container or "")
    if counter is None:
        raise Unmeasurable("format_not_countable")
    try:
        seconds = counter(data)
    except Unmeasurable:
        raise
    except Exception:
        raise Unmeasurable("malformed") from None
    if not 0 < seconds < 86_400:
        raise Unmeasurable("no_audio")
    return seconds


# ---------- Opus ----------

def opus_packet_ms(packet: bytes) -> float:
    """What one Opus packet holds, from its first byte (RFC 6716, section 3.1): the frame length and how many frames."""
    if not packet:
        raise Unmeasurable("empty_opus_packet")
    config, code = packet[0] >> 3, packet[0] & 3
    if config < 12:
        frame = (10, 20, 40, 60)[config & 3]
    elif config < 16:
        frame = (10, 20)[config & 1]
    else:
        frame = (2.5, 5, 10, 20)[config & 3]
    if code == 0:
        frames = 1
    elif code in (1, 2):
        frames = 2
    else:
        if len(packet) < 2:
            raise Unmeasurable("truncated_opus_packet")
        frames = packet[1] & 0x3F
    if frames == 0 or frame * frames > 120:
        raise Unmeasurable("invalid_opus_packet")
    return frame * frames


# ---------- WebM with one Opus track ----------

_EBML_HEADER, _TRACKS, _TRACK_ENTRY = 0x1A45DFA3, 0x1654AE6B, 0xAE
_TRACK_NUMBER, _TRACK_TYPE, _CODEC_ID, _CONTENT_ENCODINGS, _DOC_TYPE = 0xD7, 0x83, 0x86, 0x6D80, 0x4282
_MASTERS = {_SEGMENT, _CLUSTER, _BLOCK_GROUP, _TRACKS, _TRACK_ENTRY}
_UNKNOWN_SIZE_ALLOWED = {_SEGMENT, _CLUSTER}
# What ends a cluster of unknown size: the next element that belongs directly to the segment.
_SEGMENT_CHILDREN = {_CLUSTER, _INFO, _TRACKS, 0x114D9B74, 0x1C53BB6B, 0x1254C367, 0x1941A469, 0x1043A770}


def _count_webm(data: bytes) -> float:
    at, total_ms, steps = 0, 0.0, 0
    stack = []                      # (element, end offset or None when the size is unknown)
    tracks, track, seen_header, seen_segment = [], None, False, False
    while at < len(data):
        steps += 1
        if steps > MAX_ELEMENTS:
            raise Unmeasurable("too_many_elements")
        while stack and stack[-1][1] is not None and at == stack[-1][1]:
            stack.pop()             # a master of known size ends exactly where its last child ends
        if at == len(data):
            break
        head = _vint(data, at, True)
        size = _vint(data, at + head[1], False) if head else None
        if head is None or size is None:
            raise Unmeasurable("malformed_element")
        element, (length, size_used, unknown) = head[0], size
        start = at + head[1] + size_used
        if element in _SEGMENT_CHILDREN:
            while stack and stack[-1][0] != _SEGMENT:
                if stack[-1][1] is not None:
                    raise Unmeasurable("element_crosses_its_parent")
                stack.pop()         # an unknown-size cluster ends here
        parent = stack[-1][0] if stack else None
        if not seen_header:
            if element != _EBML_HEADER or unknown:
                raise Unmeasurable("not_webm")
        elif parent is None and element != _SEGMENT:
            raise Unmeasurable("data_outside_the_segment")
        if unknown and element not in _UNKNOWN_SIZE_ALLOWED:
            raise Unmeasurable("unknown_size")
        end = None if unknown else start + length
        if end is not None:
            limit = next((e for _, e in reversed(stack) if e is not None), len(data))
            if end > limit:
                raise Unmeasurable("element_crosses_its_parent")
        if element == _EBML_HEADER:
            if seen_header:
                raise Unmeasurable("second_header")
            seen_header = True
            body = data[start:end]
            if b"\x42\x82" in body and not any(kind in body for kind in (b"webm", b"matroska")):
                raise Unmeasurable("not_webm")
            at = end
            continue
        if element in _MASTERS:
            if element == _SEGMENT:
                if seen_segment or parent is not None:
                    raise Unmeasurable("second_segment")
                seen_segment = True
            elif (element in (_CLUSTER, _TRACKS) and parent != _SEGMENT) or (element == _TRACK_ENTRY and parent != _TRACKS) \
                    or (element == _BLOCK_GROUP and parent != _CLUSTER):
                raise Unmeasurable("misplaced_element")
            if element == _TRACK_ENTRY:
                tracks.append({})
            stack.append((element, end))
            at = start
            continue
        body = data[start:end]
        if parent == _TRACK_ENTRY:
            if element == _CONTENT_ENCODINGS:
                raise Unmeasurable("encoded_track")         # compression or encryption would hide the packets
            if element in (_TRACK_NUMBER, _TRACK_TYPE):
                tracks[-1][element] = _uint(body)
            elif element == _CODEC_ID:
                tracks[-1][element] = body
        elif element in (_SIMPLE_BLOCK, _BLOCK):
            if (element == _SIMPLE_BLOCK and parent != _CLUSTER) or (element == _BLOCK and parent != _BLOCK_GROUP):
                raise Unmeasurable("misplaced_block")
            if track is None:
                if len(tracks) != 1 or tracks[0].get(_TRACK_TYPE) != 2 or tracks[0].get(_CODEC_ID) != b"A_OPUS":
                    raise Unmeasurable("not_one_opus_track")
                track = tracks[0].get(_TRACK_NUMBER)
            number = _vint(body, 0, False)
            if number is None or number[0] != track or len(body) < number[1] + 3:
                raise Unmeasurable("block_of_another_track")
            if body[number[1] + 2] & 0x06:
                raise Unmeasurable("laced_block")           # several frames in one block: not what a recorder writes
            total_ms += opus_packet_ms(body[number[1] + 3:])
        at = end
    if any(end is not None and end != len(data) for _, end in stack):
        raise Unmeasurable("truncated")
    if track is None:
        raise Unmeasurable("no_audio")
    return total_ms / 1000


# ---------- Ogg with one Opus stream ----------

def _count_ogg(data: bytes) -> float:
    at, serial, sequence, steps = 0, None, 0, 0
    packets, total_ms = 0, 0.0
    start_of_packet, open_packet = b"", False            # the first bytes of a packet that continues on the next page
    while at < len(data):
        steps += 1
        if steps > MAX_ELEMENTS:
            raise Unmeasurable("too_many_elements")
        if data[at:at + 4] != b"OggS" or at + 27 > len(data) or data[at + 4] != 0:
            raise Unmeasurable("not_a_page")              # junk between pages could hide audio from this count
        page_serial = data[at + 14:at + 18]
        if serial is None:
            serial = page_serial
        if page_serial != serial or int.from_bytes(data[at + 18:at + 22], "little") != sequence:
            raise Unmeasurable("more_than_one_stream")
        continued = bool(data[at + 5] & 0x01)
        if continued != open_packet:
            raise Unmeasurable("broken_packet")
        sequence += 1
        segments = data[at + 26]
        table = data[at + 27:at + 27 + segments]
        body = at + 27 + segments
        if len(table) < segments or body + sum(table) > len(data):
            raise Unmeasurable("truncated")
        for lacing in table:
            piece = data[body:body + lacing]
            body += lacing
            if len(start_of_packet) < 8:
                start_of_packet += piece[:8 - len(start_of_packet)]
            open_packet = lacing == 255
            if open_packet:
                continue
            if packets == 0:
                if not start_of_packet.startswith(b"OpusHead"):
                    raise Unmeasurable("not_opus")
            elif packets == 1:
                if not start_of_packet.startswith(b"OpusTags"):
                    raise Unmeasurable("not_opus")
            else:
                total_ms += opus_packet_ms(start_of_packet)
            packets += 1
            start_of_packet = b""
        at = body
    if open_packet or packets < 3:
        raise Unmeasurable("truncated" if open_packet else "no_audio")
    return total_ms / 1000


# ---------- Uncompressed WAV ----------

def _count_wav(data: bytes) -> float:
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise Unmeasurable("not_wav")
    at, rate, block = 12, None, None
    for _ in range(MAX_ELEMENTS):
        if at + 8 > len(data):
            break
        name, size = data[at:at + 4], int.from_bytes(data[at + 4:at + 8], "little")
        if name == b"fmt ":
            if size < 16 or at + 24 > len(data):
                raise Unmeasurable("truncated")
            kind = int.from_bytes(data[at + 8:at + 10], "little")
            if kind == 0xFFFE and size >= 26:
                kind = int.from_bytes(data[at + 32:at + 34], "little")
            channels = int.from_bytes(data[at + 10:at + 12], "little")
            rate = int.from_bytes(data[at + 12:at + 16], "little")
            block = int.from_bytes(data[at + 20:at + 22], "little")
            bits = int.from_bytes(data[at + 22:at + 24], "little")
            # Uncompressed only: then the number of bytes is the length. A compressed WAV would only declare a rate.
            if kind not in (1, 3) or not 1 <= channels <= 8 or not 8_000 <= rate <= 192_000 or bits not in (8, 16, 24, 32) \
                    or block != channels * bits // 8:
                raise Unmeasurable("wav_not_uncompressed")
        elif name == b"data":
            if not rate:
                raise Unmeasurable("wav_without_format")
            return (len(data) - (at + 8)) / (rate * block)   # everything after the header counts, whatever size it declares
        at += 8 + size + (size & 1)
    raise Unmeasurable("no_audio")


# ---------- MP4 with one AAC track ----------

_AAC_RATES = (96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000, 7350)
# The boxes a recording has at its top level. Anything else there, such as stray bytes after the end, is refused.
_MP4_TOP = {b"ftyp", b"styp", b"moov", b"moof", b"mdat", b"free", b"skip", b"sidx", b"mfra", b"wide"}


def _children(data: bytes, start: int, end: int) -> list:
    """The boxes between start and end. They have to fill that range exactly."""
    found, at = [], start
    while at < end:
        if at + 8 > end or len(found) > MAX_ELEMENTS:
            raise Unmeasurable("malformed_box")
        size, name, header = _uint(data[at:at + 4]), data[at + 4:at + 8], 8
        if size == 1:
            if at + 16 > end:
                raise Unmeasurable("malformed_box")
            size, header = _uint(data[at + 8:at + 16]), 16
        elif size == 0:
            size = end - at
        if size < header or at + size > end:
            raise Unmeasurable("malformed_box")
        found.append((name, at + header, at + size))
        at += size
    return found


def _only(boxes: list, name: bytes, what: str):
    matching = [b for b in boxes if b[0] == name]
    if len(matching) != 1:
        raise Unmeasurable(what)
    return matching[0][1], matching[0][2]


def _aac_frame(config: bytes):
    """Sample rate and samples per frame from an AudioSpecificConfig (ISO 14496-3, 1.6.2.1)."""
    bits, at = int.from_bytes(config, "big"), [len(config) * 8]

    def take(count: int) -> int:
        if at[0] < count:
            raise Unmeasurable("truncated_audio_config")
        at[0] -= count
        return (bits >> at[0]) & ((1 << count) - 1)

    def rate() -> int:
        index = take(4)
        if index == 15:
            return take(24)
        if index >= len(_AAC_RATES):
            raise Unmeasurable("unknown_sample_rate")
        return _AAC_RATES[index]

    kind = take(5)
    core_rate = rate()
    take(4)                                                   # channels
    if kind in (5, 29):                                       # SBR or parametric stereo wrapped around a core codec
        rate()                                                # the output rate; the frames are counted at the core rate
        kind = take(5)
    if kind != 2:                                             # AAC LC, the only kind a browser records
        raise Unmeasurable("not_aac_lc")
    samples = 960 if take(1) else 1024
    if not 7_000 <= core_rate <= 96_000:
        raise Unmeasurable("unknown_sample_rate")
    return core_rate, samples


def _descriptor(data: bytes, at: int, end: int):
    """One MPEG-4 descriptor: (tag, start of its content, end of its content)."""
    if at + 2 > end:
        raise Unmeasurable("truncated_audio_config")
    tag, length, at = data[at], 0, at + 1
    for _ in range(4):
        if at >= end:
            raise Unmeasurable("truncated_audio_config")
        length, more, at = (length << 7) | (data[at] & 0x7F), data[at] & 0x80, at + 1
        if not more:
            break
    if at + length > end:
        raise Unmeasurable("truncated_audio_config")
    return tag, at, at + length


def _count_mp4(data: bytes) -> float:
    top = _children(data, 0, len(data))
    if any(name not in _MP4_TOP for name, _, _ in top):
        raise Unmeasurable("unknown_top_level_box")
    moov = _children(data, *_only(top, b"moov", "not_one_movie"))
    trak = _children(data, *_only(moov, b"trak", "not_one_track"))
    header = _only(trak, b"tkhd", "malformed_track")[0]
    track_id = _uint(data[header + 20:header + 24]) if data[header] == 1 else _uint(data[header + 12:header + 16])
    mdia = _children(data, *_only(trak, b"mdia", "malformed_track"))
    handler = _only(mdia, b"hdlr", "malformed_track")[0]
    if data[handler + 8:handler + 12] != b"soun":
        raise Unmeasurable("not_an_audio_track")
    minf = _children(data, *_only(mdia, b"minf", "malformed_track"))
    stbl = _children(data, *_only(minf, b"stbl", "malformed_track"))
    stsd, stsd_end = _only(stbl, b"stsd", "malformed_track")
    if _uint(data[stsd + 4:stsd + 8]) != 1:
        raise Unmeasurable("not_one_sample_description")
    name, entry, entry_end = _children(data, stsd + 8, stsd_end)[0]
    if name != b"mp4a" or _uint(data[entry + 8:entry + 10]) != 0:
        raise Unmeasurable("not_aac")
    esds, esds_end = _only(_children(data, entry + 28, entry_end), b"esds", "not_aac")
    tag, at, end = _descriptor(data, esds + 4, esds_end)
    if tag != 0x03 or at + 3 > end:
        raise Unmeasurable("not_aac")
    flags = data[at + 2]
    at += 3 + (2 if flags & 0x80 else 0)
    if flags & 0x40:
        at += 1 + data[at]
    at += 2 if flags & 0x20 else 0
    tag, at, end = _descriptor(data, at, end)
    if tag != 0x04 or data[at] not in (0x40, 0x66, 0x67, 0x68):  # MPEG-4 and MPEG-2 AAC
        raise Unmeasurable("not_aac")
    tag, at, end = _descriptor(data, at + 13, end)
    if tag != 0x05:
        raise Unmeasurable("not_aac")
    rate, per_frame = _aac_frame(data[at:end])

    frames = 0
    sizes = [b for b in stbl if b[0] in (b"stsz", b"stz2")]
    if len(sizes) != 1:
        raise Unmeasurable("malformed_track")
    frames += _uint(data[sizes[0][1] + 8:sizes[0][1] + 12])   # samples listed in the movie itself
    for name, start, end in top:                              # and those in fragments, as browsers write them
        if name != b"moof":
            continue
        for part, part_at, part_end in _children(data, start, end):
            if part != b"traf":
                continue
            boxes = _children(data, part_at, part_end)
            tfhd = _only(boxes, b"tfhd", "malformed_fragment")[0]
            if _uint(data[tfhd + 4:tfhd + 8]) != track_id:
                raise Unmeasurable("fragment_of_another_track")
            for box, box_at, _ in boxes:
                if box == b"trun":
                    frames += _uint(data[box_at + 4:box_at + 8])
    if frames > MAX_ELEMENTS * 10:
        raise Unmeasurable("too_many_elements")
    return frames * per_frame / rate

