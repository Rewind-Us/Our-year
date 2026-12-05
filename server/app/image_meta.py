"""사진 파일 안의 메타데이터(EXIF 위치 등)를 지워요.

휴대폰 사진에는 EXIF라는 숨은 정보가 들어 있고, 그 안에 찍은 곳의 GPS 좌표가 있을 수 있어요.
친구에게 보여 줄 사진에 위치가 남지 않도록, 서버는 사진을 받자마자(POST /rooms/{id}/photos)
메타데이터를 지운 파일만 Storage에 저장해요. 그래서 미리보기로 나가는 파일에도 위치가 없어요.
촬영 시각은 앱이 captured_at 칸으로 따로 보내요.

이미지 라이브러리(Pillow 등) 없이 파일 구조만 읽어서 정보 덩어리를 빼요. 사진을 다시 압축하지 않아서 화질이 그대로예요.

    JPEG  APP1(EXIF, XMP), APP13(IPTC), 주석(COM), 다른 APP 덩어리, 뒤에 붙은 보조 사진(MPF)을 빼요.
          색 정보(APP0 JFIF, APP2 ICC, APP14 Adobe)는 남겨요.
    PNG   eXIf, tEXt, zTXt, iTXt 덩어리를 빼요.
    WebP  EXIF, XMP 덩어리를 빼고 VP8X 표시도 고쳐요.
    HEIC  Exif 항목은 빈 EXIF로, XMP(mime) 항목은 공백으로 덮어써요. 다른 내용의 위치(오프셋)가 바뀌지 않게 길이는 그대로 둬요.

구조를 읽지 못하는 파일은 지웠다고 장담할 수 없어서 받지 않아요(ImageMetadataError → 422 unsupported_image).
"""

import struct


class ImageMetadataError(Exception):
    """파일 구조를 읽지 못해 메타데이터를 지울 수 없어요."""


def strip_metadata(data: bytes, content_type: str) -> bytes:
    if content_type == "image/jpeg":
        return _strip_jpeg(data)
    if content_type == "image/png":
        return _strip_png(data)
    if content_type == "image/webp":
        return _strip_webp(data)
    if content_type == "image/heic":
        return _strip_heic(data)
    raise ImageMetadataError(f"모르는 형식이에요: {content_type}")


# --- JPEG ---

_SOI, _EOI, _SOS = 0xD8, 0xD9, 0xDA
# 남기는 덩어리: APP0(JFIF), APP2 중 ICC 색 정보, APP14(Adobe 색 변환). 나머지 APP와 주석은 빼요.
_JPEG_KEEP_APP = {0xE0, 0xEE}
_STANDALONE = {0x01, *range(0xD0, 0xD8)}  # 길이 칸이 없는 표시(TEM, RST0~7)


def _strip_jpeg(data: bytes) -> bytes:
    if not data.startswith(b"\xff\xd8"):
        raise ImageMetadataError("JPEG 시작 표시가 없어요.")
    out = bytearray(b"\xff\xd8")
    pos = 2
    while True:
        # 표시 사이의 채움 바이트(0xFF 여러 개)를 건너뛰어요.
        if pos >= len(data) or data[pos] != 0xFF:
            raise ImageMetadataError("JPEG 구조가 깨졌어요.")
        while pos < len(data) and data[pos] == 0xFF:
            pos += 1
        if pos >= len(data):
            raise ImageMetadataError("JPEG가 중간에 끝났어요.")
        marker = data[pos]
        pos += 1
        if marker == _EOI:
            out += b"\xff\xd9"
            return bytes(out)
        if marker in _STANDALONE:
            out += bytes((0xFF, marker))
            continue
        if pos + 2 > len(data):
            raise ImageMetadataError("JPEG가 중간에 끝났어요.")
        (length,) = struct.unpack(">H", data[pos : pos + 2])
        end = pos + length
        if length < 2 or end > len(data):
            raise ImageMetadataError("JPEG 덩어리 길이가 맞지 않아요.")
        segment = data[pos - 2 : end]
        payload = data[pos + 2 : end]
        pos = end

        if marker == _SOS:
            # 사진 내용(압축된 픽셀)이 시작돼요. 끝 표시(FFD9)까지 그대로 옮기고, 그 뒤에 붙은 보조 사진은 버려요.
            # 압축 데이터 안의 0xFF는 항상 0x00이나 RST 표시가 뒤따라서, 처음 나오는 FFD9가 끝 표시예요.
            out += segment
            eoi = data.find(b"\xff\xd9", pos)
            if eoi < 0:
                raise ImageMetadataError("JPEG 끝 표시가 없어요.")
            # 점진적(progressive) JPEG는 SOS가 여러 번 나와요. 그 사이 표(DHT 등)도 그대로 옮겨요.
            out += data[pos : eoi + 2]
            return bytes(out)
        if 0xE0 <= marker <= 0xEF or marker == 0xFE:
            keep = marker in _JPEG_KEEP_APP or (marker == 0xE2 and payload.startswith(b"ICC_PROFILE\x00"))
            if keep:
                out += segment
            continue
        out += segment


# --- PNG ---

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_DROP = {b"eXIf", b"tEXt", b"zTXt", b"iTXt"}


def _strip_png(data: bytes) -> bytes:
    if not data.startswith(_PNG_SIGNATURE):
        raise ImageMetadataError("PNG 시작 표시가 없어요.")
    out = bytearray(_PNG_SIGNATURE)
    pos = len(_PNG_SIGNATURE)
    while pos + 8 <= len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        kind = data[pos + 4 : pos + 8]
        end = pos + 12 + length  # 길이 4 + 종류 4 + 내용 + CRC 4
        if end > len(data):
            raise ImageMetadataError("PNG 덩어리 길이가 맞지 않아요.")
        if kind not in _PNG_DROP:
            out += data[pos:end]
        pos = end
        if kind == b"IEND":
            return bytes(out)
    raise ImageMetadataError("PNG 끝 표시(IEND)가 없어요.")


# --- WebP ---

_WEBP_DROP = {b"EXIF", b"XMP "}
_VP8X_EXIF_FLAG = 0x08
_VP8X_XMP_FLAG = 0x04


def _strip_webp(data: bytes) -> bytes:
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ImageMetadataError("WebP 시작 표시가 없어요.")
    (riff_size,) = struct.unpack("<I", data[4:8])
    total = min(len(data), 8 + riff_size)
    chunks = bytearray()
    pos = 12
    while pos + 8 <= total:
        kind = data[pos : pos + 4]
        (size,) = struct.unpack("<I", data[pos + 4 : pos + 8])
        end = pos + 8 + size + (size & 1)  # 홀수 길이는 1바이트를 채워요.
        if pos + 8 + size > total:
            raise ImageMetadataError("WebP 덩어리 길이가 맞지 않아요.")
        chunk = bytearray(data[pos : min(end, total)])
        if kind == b"VP8X" and size >= 1:
            chunk[8] &= ~(_VP8X_EXIF_FLAG | _VP8X_XMP_FLAG) & 0xFF
        if kind not in _WEBP_DROP:
            chunks += chunk
            if len(chunk) % 2:
                chunks += b"\x00"
        pos = end
    if not chunks:
        raise ImageMetadataError("WebP 안에 사진이 없어요.")
    return b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WEBP" + bytes(chunks)


# --- HEIC (ISO BMFF 상자 구조) ---


def _boxes(data: bytes | bytearray, start: int, end: int):
    """[start, end) 안의 상자를 (종류, 내용 시작, 상자 끝)으로 하나씩 돌려줘요."""
    pos = start
    while pos + 8 <= end:
        size, kind = struct.unpack(">I4s", data[pos : pos + 8])
        header = 8
        if size == 1:
            if pos + 16 > end:
                raise ImageMetadataError("HEIC 상자 길이가 맞지 않아요.")
            (size,) = struct.unpack(">Q", data[pos + 8 : pos + 16])
            header = 16
        elif size == 0:
            size = end - pos
        if size < header or pos + size > end:
            raise ImageMetadataError("HEIC 상자 길이가 맞지 않아요.")
        yield kind, pos + header, pos + size
        pos += size


def _read_uint(data: bytes | bytearray, pos: int, size: int) -> tuple[int, int]:
    if size == 0:
        return 0, pos
    if pos + size > len(data):
        raise ImageMetadataError("HEIC 값이 중간에 끝났어요.")
    return int.from_bytes(data[pos : pos + size], "big"), pos + size


def _metadata_item_ids(data: bytearray, start: int, end: int) -> dict[int, bytes]:
    """iinf 상자에서 Exif 항목과 XMP(mime) 항목의 번호와 종류를 찾아요."""
    version = data[start]
    pos = start + 4
    _, pos = _read_uint(data, pos, 2 if version == 0 else 4)  # 항목 수
    ids: dict[int, bytes] = {}
    for kind, body, _box_end in _boxes(data, pos, end):
        if kind != b"infe":
            continue
        infe_version = data[body]
        p = body + 4
        if infe_version < 2:
            continue  # 옛 형식에는 항목 종류가 없어요(사진 메타데이터는 버전 2 이상에 있어요).
        item_id, p = _read_uint(data, p, 2 if infe_version == 2 else 4)
        p += 2  # protection index
        item_type = bytes(data[p : p + 4])
        if item_type in (b"Exif", b"mime"):
            ids[item_id] = item_type
    return ids


# 빈 EXIF: 앞 4바이트(TIFF 머리까지 거리 0) + TIFF 머리(빅엔디언) + 항목 0개인 IFD. 나머지는 0으로 채워요.
_EMPTY_EXIF = b"\x00\x00\x00\x00" + b"MM\x00\x2a\x00\x00\x00\x08" + b"\x00\x00" + b"\x00\x00\x00\x00"


def _blank(item_type: bytes, size: int) -> bytes:
    if item_type == b"Exif" and size >= len(_EMPTY_EXIF):
        return _EMPTY_EXIF + bytes(size - len(_EMPTY_EXIF))
    if item_type == b"mime":
        return b" " * size  # 빈 XMP. XML 읽는 쪽이 공백만 있는 내용을 빈 값으로 봐요.
    return bytes(size)


def _zero_items(
    data: bytearray, iloc_start: int, iloc_end: int, item_ids: dict[int, bytes], idat: tuple[int, int] | None
):
    """iloc 상자에서 항목의 위치를 찾아 내용을 빈 값으로 덮어요. 항목이 여러 조각이면 첫 조각에 머리를 넣어요."""
    version = data[iloc_start]
    pos = iloc_start + 4
    sizes = data[pos : pos + 2]
    offset_size, length_size = sizes[0] >> 4, sizes[0] & 0x0F
    base_offset_size = sizes[1] >> 4
    index_size = sizes[1] & 0x0F if version in (1, 2) else 0
    pos += 2
    item_count, pos = _read_uint(data, pos, 2 if version < 2 else 4)
    for _ in range(item_count):
        item_id, pos = _read_uint(data, pos, 2 if version < 2 else 4)
        construction = 0
        if version in (1, 2):
            raw, pos = _read_uint(data, pos, 2)
            construction = raw & 0x0F
        pos += 2  # data reference index
        base_offset, pos = _read_uint(data, pos, base_offset_size)
        extent_count, pos = _read_uint(data, pos, 2)
        for extent_index in range(extent_count):
            _, pos = _read_uint(data, pos, index_size)
            offset, pos = _read_uint(data, pos, offset_size)
            length, pos = _read_uint(data, pos, length_size)
            if item_id not in item_ids:
                continue
            if construction == 0:
                begin = base_offset + offset
            elif construction == 1 and idat is not None:
                begin = idat[0] + base_offset + offset
            else:
                raise ImageMetadataError("HEIC 메타데이터 위치를 읽지 못했어요.")
            stop = len(data) if length == 0 else begin + length
            if begin > len(data) or stop > len(data):
                raise ImageMetadataError("HEIC 메타데이터 위치가 파일 밖이에요.")
            size = stop - begin
            data[begin:stop] = _blank(item_ids[item_id], size) if extent_index == 0 else _blank(b"", size)
        if pos > iloc_end:
            raise ImageMetadataError("HEIC iloc 상자가 중간에 끝났어요.")


def _strip_heic(data: bytes) -> bytes:
    buffer = bytearray(data)
    meta = next(((body, end) for kind, body, end in _boxes(buffer, 0, len(buffer)) if kind == b"meta"), None)
    if meta is None:
        raise ImageMetadataError("HEIC meta 상자가 없어요.")
    inner = {kind: (body, end) for kind, body, end in _boxes(buffer, meta[0] + 4, meta[1])}
    if b"iinf" not in inner or b"iloc" not in inner:
        raise ImageMetadataError("HEIC 항목 목록이 없어요.")
    item_ids = _metadata_item_ids(buffer, *inner[b"iinf"])
    if item_ids:
        _zero_items(buffer, *inner[b"iloc"], item_ids, inner.get(b"idat"))
    return bytes(buffer)
