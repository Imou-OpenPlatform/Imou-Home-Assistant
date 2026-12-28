"""Pure HLS media-playlist parsing for Imou recording playback."""

from __future__ import annotations

import logging
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import parse_qs, urljoin, urlsplit

_LOGGER = logging.getLogger(__name__)

_TS_PACKET_SIZE = 188
_TS_SYNC_BYTE = 0x47
_TS_NULL_PID = 0x1FFF
_REWIND_TOLERANCE_SECONDS = 0.5


@dataclass(frozen=True, slots=True)
class HlsByteRange:
    """One absolute byte range from an HLS media playlist."""

    start: int
    length: int

    @property
    def end(self) -> int:
        """Return the inclusive final byte."""
        return self.start + self.length - 1

    @property
    def request_header(self) -> str:
        """Return the corresponding HTTP Range header."""
        return f"bytes={self.start}-{self.end}"


@dataclass(frozen=True, slots=True)
class HlsSegment:
    """One upstream segment and its stable refresh identity."""

    url: str
    identity: str | None
    byte_range: HlsByteRange | None
    valid: bool = True
    # Content fingerprint (program date time or path + range) used to detect a
    # playlist that restarts or rewinds after a refresh.
    content: str | None = None


@dataclass(frozen=True, slots=True)
class HlsResource:
    """One encryption key or initialization map."""

    url: str
    identity: str
    byte_range: HlsByteRange | None = None


def _first_program_date_time(body: str) -> str | None:
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("#EXT-X-PROGRAM-DATE-TIME:"):
            return stripped.split(":", 1)[1]
    return None


def _is_sliding_playlist(body: str) -> bool:
    """A public playlist that keeps moving until the clip ends."""
    if "#EXT-X-ENDLIST" in body:
        return False
    return any(
        line.strip().startswith("#EXT-X-MEDIA-SEQUENCE:") for line in body.splitlines()
    )


_SEGMENT_PREFIX_TAGS = ("#EXTINF:", "#EXT-X-PROGRAM-DATE-TIME:")
_ENCRYPTION_TAGS = ("#EXT-X-KEY:", "#EXT-X-MAP:")


def _split_playlist_segments(
    body: str,
) -> tuple[list[str], list[list[str]], list[str]]:
    """Split a media playlist into header, per-segment tags, and trailer lines."""
    header: list[str] = []
    blocks: list[list[str]] = []
    pending: list[str] = []
    started = False
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            if not started and stripped.startswith(_SEGMENT_PREFIX_TAGS):
                started = True
            (pending if started else header).append(line)
            continue
        blocks.append(pending)
        pending = []
        started = True
    if not started or not blocks:
        return [], [], []
    return header, blocks, pending


def _is_encrypted_playlist(body: str) -> bool:
    return any(line.strip().startswith(_ENCRYPTION_TAGS) for line in body.splitlines())


def _first_presentation_time(body: bytes) -> float | None:
    """Return the earliest PES presentation time (seconds) in a TS segment."""
    earliest: float | None = None
    offset = 0
    limit = len(body) - _TS_PACKET_SIZE
    while offset <= limit:
        if body[offset] != _TS_SYNC_BYTE:
            offset += 1
            continue
        packet = body[offset : offset + _TS_PACKET_SIZE]
        offset += _TS_PACKET_SIZE
        if (
            not packet[1] & 0x40
            or ((packet[1] & 0x1F) << 8 | packet[2]) == _TS_NULL_PID
        ):
            continue
        adaptation = (packet[3] >> 4) & 0x03
        position = 4
        if adaptation & 0x02:
            position += 1 + packet[4]
        if not adaptation & 0x01 or position + 14 > _TS_PACKET_SIZE:
            continue
        payload = packet[position:]
        if payload[:3] != b"\x00\x00\x01" or not payload[7] & 0x80:
            continue
        stamp = payload[9:14]
        presentation_time = (
            ((stamp[0] >> 1) & 0x07) << 30
            | stamp[1] << 22
            | ((stamp[2] >> 1) << 15)
            | stamp[3] << 7
            | stamp[4] >> 1
        ) / 90000
        if earliest is None or presentation_time < earliest:
            earliest = presentation_time
    return earliest


def _drop_rewound_segments(
    segments: list[HlsSegment],
    blocks: list[list[str]],
    segment_prefetch: dict[int, bytes],
) -> tuple[list[HlsSegment], list[list[str]], dict[int, bytes], float | None]:
    """Remove opening segments whose presentation time repeats prior content."""
    kept: list[HlsSegment] = []
    kept_blocks: list[list[str]] = []
    kept_prefetch: dict[int, bytes] = {}
    latest: float | None = None
    dropped = 0
    for index, segment in enumerate(segments):
        body = segment_prefetch.get(index)
        start = _first_presentation_time(body) if body is not None else None
        if (
            start is not None
            and latest is not None
            and start <= latest + _REWIND_TOLERANCE_SECONDS
        ):
            dropped += 1
            continue
        if start is not None:
            latest = start
        if body is not None:
            kept_prefetch[len(kept)] = body
        kept.append(segment)
        if index < len(blocks):
            kept_blocks.append(blocks[index])
    if dropped:
        _LOGGER.debug("Imou live window dropped %s rewound opening segment(s)", dropped)
    return kept, kept_blocks, kept_prefetch, latest


def _segment_descriptors(
    playlist_body: str, segment_urls: list[str]
) -> list[HlsSegment]:
    """Parse absolute byte ranges and stable identities for media segments."""
    media_sequence: int | None = None
    for line in playlist_body.splitlines():
        stripped = line.strip()
        if not stripped.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            continue
        try:
            media_sequence = int(stripped.split(":", 1)[1])
        except ValueError:
            break
        break

    metadata: list[tuple[HlsByteRange | None, str | None, bool]] = []
    pending_byte_range: str | None = None
    has_byte_range = False
    program_date_time: str | None = None
    previous_range: HlsByteRange | None = None
    previous_resource: tuple[str, str, str, str] | None = None
    segment_index = 0
    for line in playlist_body.splitlines():
        stripped = line.strip()
        if stripped.startswith("#EXT-X-BYTERANGE:"):
            pending_byte_range = stripped.split(":", 1)[1]
            has_byte_range = True
        elif stripped.startswith("#EXT-X-PROGRAM-DATE-TIME:"):
            program_date_time = stripped.split(":", 1)[1]
        elif stripped and not stripped.startswith("#"):
            if not urlsplit(stripped).path.lower().endswith(".m3u8"):
                path = (
                    urlsplit(segment_urls[segment_index]).path
                    if segment_index < len(segment_urls)
                    else urlsplit(stripped).path
                )
                parsed_resource = urlsplit(
                    segment_urls[segment_index]
                    if segment_index < len(segment_urls)
                    else stripped
                )
                resource = (
                    parsed_resource.scheme.lower(),
                    parsed_resource.netloc.lower(),
                    parsed_resource.path,
                    parsed_resource.query,
                )
                byte_range: HlsByteRange | None = None
                valid = True
                if has_byte_range:
                    match = re.fullmatch(
                        r"(?P<length>\d+)(?:@(?P<offset>\d+))?",
                        pending_byte_range or "",
                    )
                    if match is None or int(match.group("length")) <= 0:
                        valid = False
                    else:
                        length = int(match.group("length"))
                        if (offset := match.group("offset")) is not None:
                            start = int(offset)
                        elif (
                            previous_range is not None and previous_resource == resource
                        ):
                            start = previous_range.end + 1
                        else:
                            valid = False
                            start = 0
                        if valid:
                            byte_range = HlsByteRange(start, length)
                metadata.append((byte_range, program_date_time, valid))
                previous_range = byte_range
                previous_resource = resource if byte_range is not None else None
                segment_index += 1
            pending_byte_range = None
            has_byte_range = False
            program_date_time = None
    metadata.extend([(None, None, True)] * max(0, len(segment_urls) - len(metadata)))

    paths = [urlsplit(url).path for url in segment_urls]
    path_counts = Counter(paths)
    # Imou serves every segment from one path and names it in ``userid``; it is
    # the only stable discriminator once auth query tokens rotate.
    segment_ids = [
        (parse_qs(urlsplit(url).query).get("userid") or [""])[0] for url in segment_urls
    ]
    id_counts = Counter(segment_ids)
    segments: list[HlsSegment] = []
    for index, (url, path) in enumerate(zip(segment_urls, paths, strict=True)):
        segment_range, segment_time, valid = metadata[index]
        range_identity = (
            f"{segment_range.start}:{segment_range.length}"
            if segment_range is not None
            else ""
        )
        if not valid:
            identity = None
        elif media_sequence is not None:
            identity = f"sequence:{media_sequence + index}|range:{range_identity}"
        elif path_counts[path] == 1:
            identity = f"path:{path}|range:{range_identity}"
        elif segment_range is not None or segment_time is not None:
            identity = f"path:{path}|range:{range_identity}|time:{segment_time or ''}"
        else:
            identity = None
        if segment_time is not None:
            content = f"time:{segment_time}"
        elif segment_range is not None:
            content = f"path:{path}|range:{range_identity}"
        elif path_counts[path] == 1:
            content = f"path:{path}"
        elif segment_ids[index] and id_counts[segment_ids[index]] == 1:
            content = f"path:{path}|userid:{segment_ids[index]}"
        else:
            content = None
        segments.append(HlsSegment(url, identity, segment_range, valid, content))

    identity_counts = Counter(
        segment.identity for segment in segments if segment.identity is not None
    )
    duplicate_identities = {
        identity for identity, count in identity_counts.items() if count > 1
    }
    if duplicate_identities:
        segments = [
            HlsSegment(
                segment.url,
                None if segment.identity in duplicate_identities else segment.identity,
                segment.byte_range,
                segment.valid,
                segment.content,
            )
            for segment in segments
        ]
    return segments


def _resource_identity(kind: str, url: str, byte_range: HlsByteRange | None) -> str:
    parsed = urlsplit(url)
    range_identity = (
        f"{byte_range.start}:{byte_range.length}" if byte_range is not None else ""
    )
    return (
        f"{kind}:{parsed.scheme.lower()}://{parsed.netloc.lower()}{parsed.path}"
        f"|range:{range_identity}"
    )


def _playlist_resource_descriptors(
    playlist_body: str, base_url: str
) -> dict[str, list[HlsResource]]:
    resources: dict[str, list[HlsResource]] = {"key": [], "map": []}
    previous_map_range: HlsByteRange | None = None
    previous_map_url: str | None = None
    for line in playlist_body.splitlines():
        stripped = line.strip()
        if (
            not stripped.startswith(("#EXT-X-KEY:", "#EXT-X-MAP:"))
            and "URI=" not in stripped
        ):
            continue
        if stripped.startswith("#EXT-X-KEY:"):
            kind = "key"
            method = re.search(r"(?:^|,)METHOD=([^,]*)", stripped.split(":", 1)[1])
            if method is None:
                raise ValueError("Malformed HLS key")
            uri_match = re.search(r'(?:^|,)URI="([^"]*)"', stripped.split(":", 1)[1])
            if method.group(1) == "NONE":
                if uri_match is not None:
                    raise ValueError("METHOD=NONE must not have a URI")
                continue
            if uri_match is None:
                raise ValueError("HLS encryption key has no quoted URI")
            byte_range = None
        elif stripped.startswith("#EXT-X-MAP:"):
            kind = "map"
            uri_match = re.search(r'(?:^|,)URI="([^"]*)"', stripped.split(":", 1)[1])
            if uri_match is None:
                raise ValueError("HLS map has no quoted URI")
            uri = urljoin(base_url, uri_match.group(1))
            range_match = re.search(
                r'(?:^|,)BYTERANGE="(\d+)(?:@(\d+))?"',
                stripped.split(":", 1)[1],
            )
            if "BYTERANGE=" in stripped and range_match is None:
                raise ValueError("Malformed HLS map byte range")
            if range_match is not None:
                length = int(range_match.group(1))
                if length <= 0:
                    raise ValueError("Malformed HLS map byte range")
                if range_match.group(2) is not None:
                    start = int(range_match.group(2))
                elif previous_map_range is not None and previous_map_url == uri:
                    start = previous_map_range.end + 1
                else:
                    raise ValueError("HLS map byte range requires an offset")
                byte_range = HlsByteRange(start, length)
            else:
                byte_range = None
        else:
            raise ValueError("Unsupported HLS URI tag")
        if kind == "key":
            uri = urljoin(base_url, uri_match.group(1))
        resources[kind].append(
            HlsResource(uri, _resource_identity(kind, uri, byte_range), byte_range)
        )
        if kind == "map":
            previous_map_range = byte_range
            previous_map_url = uri if byte_range is not None else None
    return resources


def _url_expiry(url: str, now: float) -> float | None:
    """Return an expiry encoded in a signed URL when present."""
    query = parse_qs(urlsplit(url).query)
    for key in ("expire", "expires", "expiry", "exp", "expireTime"):
        values = query.get(key)
        if not values:
            continue
        try:
            value = float(values[0])
        except ValueError:
            continue
        if value >= 1_000_000_000:
            return max(now, value)
        return now + max(0, value)
    return None


def _upstream_range_header(segment: HlsSegment, client_range: str | None) -> str | None:
    """Return a safe upstream Range constrained to the HLS descriptor."""
    if not segment.valid:
        msg = "Malformed HLS byte range"
        raise ValueError(msg)
    if segment.byte_range is None:
        return client_range
    if client_range is None:
        return segment.byte_range.request_header
    match = re.fullmatch(r"bytes=(\d+)-(\d+)", client_range.strip())
    if match is None:
        msg = "Unsupported Range for HLS byte-range segment"
        raise ValueError(msg)
    start, end = (int(value) for value in match.groups())
    if start > end or start < segment.byte_range.start or end > segment.byte_range.end:
        msg = "Range exceeds HLS byte-range segment"
        raise ValueError(msg)
    return f"bytes={start}-{end}"


def _validate_byte_range_response(
    segment: HlsSegment | HlsResource,
    requested_range: str | None,
    status: int,
    headers: Mapping[str, str],
) -> None:
    """Reject upstream responses that could expose bytes outside a descriptor."""
    if segment.byte_range is None:
        return
    if status != 206 or requested_range is None:
        msg = "Upstream ignored HLS byte range"
        raise ValueError(msg)
    content_range = next(
        (value for name, value in headers.items() if name.lower() == "content-range"),
        None,
    )
    match = (
        re.fullmatch(r"bytes (\d+)-(\d+)/(?:\d+|\*)", content_range)
        if content_range is not None
        else None
    )
    requested = re.fullmatch(r"bytes=(\d+)-(\d+)", requested_range)
    if match is None or requested is None or match.groups() != requested.groups():
        msg = "Upstream returned the wrong HLS byte range"
        raise ValueError(msg)
