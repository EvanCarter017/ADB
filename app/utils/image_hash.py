"""64-bit 2D-DCT Perceptual Hash (pHash), MD5 & Embedded Metadata Extractor.
Adapted from legacy V2.1 compliance_gate.py with carousel/keyframe support.
"""
from __future__ import annotations

import hashlib
import math
import struct
import zlib
from pathlib import Path

_COS_32_8 = [
    [math.cos((2 * x + 1) * u * math.pi / 64.0) for x in range(32)]
    for u in range(8)
]


def dct_hash_from_grid(grid_32x32: list[list[float]], mean_rgb: tuple[int, int, int] = (128, 128, 128)) -> str:
    row_dct = [[0.0] * 8 for _ in range(32)]
    for y in range(32):
        row = grid_32x32[y]
        for v in range(8):
            cos_v = _COS_32_8[v]
            row_dct[y][v] = sum(row[x] * cos_v[x] for x in range(32))

    coeffs: list[float] = []
    for u in range(8):
        cos_u = _COS_32_8[u]
        for v in range(8):
            coeffs.append(sum(row_dct[y][v] * cos_u[y] for y in range(32)))

    ac = coeffs[1:]
    spread = max(abs(x) for x in ac) if ac else 0.0
    if spread < 1e-2:
        digest = hashlib.sha256(f"solid:{mean_rgb[0]}:{mean_rgb[1]}:{mean_rgb[2]}".encode()).digest()
        return digest[:8].hex()

    sorted_ac = sorted(ac)
    median = sorted_ac[len(sorted_ac) // 2]
    bits = 0
    for c in coeffs:
        bits = (bits << 1) | (1 if c > median else 0)
    return f"{bits:016x}"


def _grid_via_pil_bytes(raw: bytes) -> tuple[list[list[float]], tuple[int, int, int]] | None:
    try:
        import io
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as im:
            rgb = im.convert("RGB")
            small_rgb = rgb.resize((8, 8))
            px_rgb = list(getattr(small_rgb, "get_flattened_data", small_rgb.getdata)())
            mean_rgb = (
                sum(p[0] for p in px_rgb) // len(px_rgb),
                sum(p[1] for p in px_rgb) // len(px_rgb),
                sum(p[2] for p in px_rgb) // len(px_rgb),
            )
            gray = rgb.convert("L").resize((32, 32))
            px = list(getattr(gray, "get_flattened_data", gray.getdata)())
            grid = [[float(px[y * 32 + x]) for x in range(32)] for y in range(32)]
            return grid, mean_rgb
    except Exception:
        return None


def compute_bytes_md5_and_phash(raw: bytes) -> tuple[str, str | None]:
    md5_hex = hashlib.md5(raw).hexdigest()
    decoded = _grid_via_pil_bytes(raw)
    if decoded is None:
        return md5_hex, None
    grid, mean_rgb = decoded
    return md5_hex, dct_hash_from_grid(grid, mean_rgb)


def compute_file_md5_and_phash(path: Path) -> tuple[str, str | None]:
    return compute_bytes_md5_and_phash(path.read_bytes())


def phash_similarity(h1: str | None, h2: str | None) -> float:
    if not h1 or not h2 or len(h1) != 16 or len(h2) != 16:
        return 0.0
    try:
        xor = int(h1, 16) ^ int(h2, 16)
    except ValueError:
        return 0.0
    return (64 - xor.bit_count()) / 64.0


MAX_UPLOAD_IMAGE_BYTES = 15 * 1024 * 1024
_DISALLOWED_UPLOAD_EXTENSIONS = {
    ".svg",
    ".svgz",
    ".html",
    ".htm",
    ".xml",
    ".js",
    ".mjs",
    ".xhtml",
    ".css",
    ".php",
    ".jsp",
    ".asp",
    ".aspx",
    ".pdf",
}
_CANONICAL_RASTER_EXT_BY_FORMAT = {
    "JPEG": ".jpg",
    "JPG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
    "GIF": ".gif",
}


def validate_raster_image_upload(raw_bytes: bytes, filename: str = "") -> str:
    """Validate uploaded image bytes as a genuine raster image (<=15MB) and return canonical safe extension."""
    if not raw_bytes:
        raise ValueError("仅支持上传 JPG/PNG/WebP/GIF 位图文件")
    if len(raw_bytes) > MAX_UPLOAD_IMAGE_BYTES:
        raise ValueError("图片大小超出 15MB 上限")
    ext = Path(filename or "").suffix.lower()
    if ext in _DISALLOWED_UPLOAD_EXTENSIONS:
        raise ValueError("仅支持上传 JPG/PNG/WebP/GIF 位图文件")

    import io
    from PIL import Image

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = str(img.format or "").upper()
            img.verify()
    except Exception as exc:
        raise ValueError("仅支持上传 JPG/PNG/WebP/GIF 位图文件") from exc

    canon_ext = _CANONICAL_RASTER_EXT_BY_FORMAT.get(fmt)
    if not canon_ext:
        raise ValueError("仅支持上传 JPG/PNG/WebP/GIF 位图文件")
    return canon_ext


def extract_embedded_text(raw: bytes, filename: str = "") -> str:
    parts: list[str] = []
    if filename:
        stem = Path(filename).stem.replace("_", " ").replace("-", " ")
        parts.append(stem)
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        pos = 8
        while pos + 8 <= len(raw):
            try:
                length, tag = struct.unpack(">I4s", raw[pos : pos + 8])
            except struct.error:
                break
            chunk = raw[pos + 8 : pos + 8 + length]
            pos += 12 + length
            if tag == b"tEXt":
                parts.append(chunk.replace(b"\x00", b": ").decode("utf-8", errors="ignore"))
            elif tag == b"zTXt" and b"\x00" in chunk:
                key, rest = chunk.split(b"\x00", 1)
                if len(rest) > 1:
                    try:
                        parts.append(
                            key.decode("latin1", errors="ignore")
                            + ": "
                            + zlib.decompress(rest[1:]).decode("utf-8", errors="ignore")
                        )
                    except Exception:
                        pass
            elif tag == b"iTXt":
                parts.append(chunk.replace(b"\x00", b" ").decode("utf-8", errors="ignore"))
            elif tag == b"IEND":
                break
    try:
        import io
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as im:
            for k, v in (im.info or {}).items():
                if isinstance(v, str):
                    parts.append(f"{k}: {v}")
    except Exception:
        pass
    return "\n".join(parts)
