"""64-bit 2D-DCT Perceptual Hash (pHash), MD5 & Embedded Metadata Extractor.
Adapted from legacy V2.1 compliance_gate.py with carousel/keyframe support.
"""
from __future__ import annotations

import hashlib
import math
import re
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


def _grid_from_pil_rgb(rgb_im) -> tuple[list[list[float]], tuple[int, int, int]]:
    small_rgb = rgb_im.resize((8, 8))
    px_rgb = list(getattr(small_rgb, "get_flattened_data", small_rgb.getdata)())
    mean_rgb = (
        sum(p[0] for p in px_rgb) // len(px_rgb),
        sum(p[1] for p in px_rgb) // len(px_rgb),
        sum(p[2] for p in px_rgb) // len(px_rgb),
    )
    gray = rgb_im.convert("L").resize((32, 32))
    px = list(getattr(gray, "get_flattened_data", gray.getdata)())
    grid = [[float(px[y * 32 + x]) for x in range(32)] for y in range(32)]
    return grid, mean_rgb


def _dhash_from_pil_rgb(rgb_im) -> str:
    """Compute 64-bit horizontal gradient dHash (9x8 grayscale) with solid-fill fallback."""
    gray9x8 = rgb_im.convert("L").resize((9, 8))
    px = list(getattr(gray9x8, "get_flattened_data", gray9x8.getdata)())
    diffs = []
    bits = 0
    for y in range(8):
        row_off = y * 9
        for x in range(8):
            diff = int(px[row_off + x]) - int(px[row_off + x + 1])
            diffs.append(abs(diff))
            bits = (bits << 1) | (1 if diff > 0 else 0)
    if max(diffs or [0]) <= 2:
        grid, mean_rgb = _grid_from_pil_rgb(rgb_im)
        return dct_hash_from_grid(grid, mean_rgb)
    return f"{bits:016x}"


def _auto_trim_uniform_border(rgb_im):
    """Strip added solid/uniform outer frame borders (up to 35% per side) before inner hashing."""
    w, h = rgb_im.size
    if w < 24 or h < 24:
        return rgb_im
    px = rgb_im.load()

    def _row_uniform(y: int, ref: tuple[int, int, int]) -> bool:
        step = max(1, w // 32)
        samples = [px[x, y] for x in range(0, w, step)]
        return (sum(max(abs(c[0] - ref[0]), abs(c[1] - ref[1]), abs(c[2] - ref[2])) <= 12 for c in samples) / len(samples)) >= 0.90

    def _col_uniform(x: int, ref: tuple[int, int, int]) -> bool:
        step = max(1, h // 32)
        samples = [px[x, y] for y in range(0, h, step)]
        return (sum(max(abs(c[0] - ref[0]), abs(c[1] - ref[1]), abs(c[2] - ref[2])) <= 12 for c in samples) / len(samples)) >= 0.90

    max_y = int(h * 0.35)
    max_x = int(w * 0.35)
    top_ref = px[w // 2, 0]
    bot_ref = px[w // 2, h - 1]
    left_ref = px[0, h // 2]
    right_ref = px[w - 1, h // 2]

    top = 0
    while top < max_y and _row_uniform(top, top_ref):
        top += 1
    bottom = h
    while (h - bottom) < max_y and bottom > top + 16 and _row_uniform(bottom - 1, bot_ref):
        bottom -= 1
    left = 0
    while left < max_x and _col_uniform(left, left_ref):
        left += 1
    right = w
    while (w - right) < max_x and right > left + 16 and _col_uniform(right - 1, right_ref):
        right -= 1

    # Only apply auto-trim if at least two opposite sides had >=4% uniform border frame added
    trimmed_tb = top >= max(2, int(h * 0.04)) and (h - bottom) >= max(2, int(h * 0.04))
    trimmed_lr = left >= max(2, int(w * 0.04)) and (w - right) >= max(2, int(w * 0.04))
    if (trimmed_tb or trimmed_lr) and (right - left) >= 16 and (bottom - top) >= 16:
        return rgb_im.crop((left, top, right, bottom))
    return rgb_im


def compute_anti_lazy_hashes(raw: bytes) -> dict[str, str | None]:
    """Compute MD5 + 3 anti-lazy-edit perceptual hashes:
    1) `image_phash`: 64-bit 2D-DCT pHash of full image
    2) `flipped_phash`: 64-bit 2D-DCT pHash of horizontally mirrored image (catches mirror-flip edits)
    3) `center_crop_dhash`: 64-bit gradient dHash of border-trimmed center 70% crop (strips outer 15% edges & added solid frames)
    4) `trimmed_phash`: 64-bit 2D-DCT pHash after stripping uniform outer frame borders (catches 20%+ frame padding)
    """
    md5_hex = hashlib.md5(raw).hexdigest()
    try:
        import io
        from PIL import Image

        with Image.open(io.BytesIO(raw)) as im:
            rgb = im.convert("RGB")
            grid_full, mean_full = _grid_from_pil_rgb(rgb)
            phash_full = dct_hash_from_grid(grid_full, mean_full)

            flipped = rgb.transpose(Image.FLIP_LEFT_RIGHT)
            grid_flip, mean_flip = _grid_from_pil_rgb(flipped)
            phash_flip = dct_hash_from_grid(grid_flip, mean_flip)

            core_rgb = _auto_trim_uniform_border(rgb)
            grid_trim, mean_trim = _grid_from_pil_rgb(core_rgb)
            phash_trim = dct_hash_from_grid(grid_trim, mean_trim)

            cw, ch = core_rgb.size
            mx = int(round(cw * 0.15))
            my = int(round(ch * 0.15))
            if cw - 2 * mx >= 12 and ch - 2 * my >= 12:
                center_crop = core_rgb.crop((mx, my, cw - mx, ch - my))
            else:
                center_crop = core_rgb
            center_dhash = _dhash_from_pil_rgb(center_crop)

            return {
                "md5": md5_hex,
                "image_phash": phash_full,
                "flipped_phash": phash_flip,
                "center_crop_dhash": center_dhash,
                "trimmed_phash": phash_trim,
            }
    except Exception:
        return {
            "md5": md5_hex,
            "image_phash": None,
            "flipped_phash": None,
            "center_crop_dhash": None,
            "trimmed_phash": None,
        }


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


_WP_THUMB_SIZE_SUFFIX_RE = re.compile(
    r"-\d{2,4}x\d{2,4}(?=\.(?:png|jpe?g|webp|gif)(?:[?#].*)?$)",
    re.IGNORECASE,
)


def upgrade_wp_thumb_to_full_url(url: str | None) -> str:
    """Strip WordPress `-150x150` / `-300x300` thumbnail suffix to obtain full-resolution media URL."""
    u = str(url or "").strip()
    if not u:
        return ""
    if "/wp-content/uploads/" in u:
        return _WP_THUMB_SIZE_SUFFIX_RE.sub("", u)
    return u


def resolve_creative_media_urls(
    global_cr_id: str,
    file_path: str | None,
    thumb_url: str | None,
) -> tuple[str, str]:
    """Return `(primary_hd_url, fallback_thumb_url)` prioritizing local full-resolution files over 150x150 WP thumbs."""
    fp = str(file_path or "").strip().replace("\\", "/")
    tu = str(thumb_url or "").strip()
    full_wp = upgrade_wp_thumb_to_full_url(tu)
    if fp.startswith("data/"):
        return f"/api/media/creative/{global_cr_id}", (tu or f"/api/media/creative/{global_cr_id}")
    if full_wp.startswith(("http://", "https://", "/")):
        return full_wp, (tu or full_wp)
    if fp.startswith(("http://", "https://")):
        up_fp = upgrade_wp_thumb_to_full_url(fp)
        return up_fp, fp
    return f"/api/media/creative/{global_cr_id}", (tu or "")

