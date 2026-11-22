"""Adding and removing a site dynamically (1..N sites, 1..M media buyers) without hand-editing ``config/buyers.toml``."""
from __future__ import annotations

import json
import os
import re
import tomllib
from datetime import date
from pathlib import Path

from . import config
from .config import Buyer
from .i18n import _

MAX_SITES = 500
EXPERIENCE = ("novice", "intermediate", "senior")
_DOMAIN = re.compile(r"(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")
_TABLE = re.compile(r"\s*\[")
_BUYER = re.compile(r"\s*\[\[\s*buyer\s*\]\]")

PROFILE_TEMPLATE = """# {name} · 投手盘感与操盘习惯档案

由系统与带教教练在每日复盘后持续追踪更新。自动记分卡考核投手的动作纪律，本档案记录其操盘性格画像与当前单点纠偏重心。

- 负责站点: {site}
- 资历阶段: {experience}
- 接入系统日期: {today}

## 核心优势
- （待首周投放数据沉淀后评估）

## 高频易犯盲点
- （待观察是否存在学习期手痒乱改、死扛亏损组或C端噱头词问题）

## 本周唯一带教重心
- （待首批 7 天数据入库后锁定）

## 复盘日志
- {today}: 独立站点与子账号档案已初始化。
"""

INBOX_README = """请将 {name} 负责站点的每日离线导出文件直接拖入本目录（文件名不限，系统自动按列识别）：

每日必传（纯离线物理防关联，严禁接 Meta 官方 API）：
  1. Meta Ads 广告导出表 —— 最近 7 天、广告（Ad）层级、按天（Day）细分（支持中/英文 CSV 或 XLSX）
  2. WooCommerce 订单导出表 —— 最近 7 天全状态订单（含 Completed / Processing / Pending / Failed，CSV）
每周选传：
  3. 站内落地页行为表（GA4 着陆页导出 CSV）
上新必检：
  4. 新广告素材原图 / 视频，文件名以创意编码开头（如 C108_IMG_coa-verified_bulk600_v1.png），自动过 3 秒防炸 BM 安检门与跨站 pHash 查重
  5. 可选：notes.txt 记录今日手动调价/换素材原因

若文件格式异常或触发防关联/敏感词红线，系统会自动移入 _rejected/ 并附带 .reason.txt 整改说明。
"""

BLOCK = """
[[buyer]]
id = {id}
name = {name}
site = {site}
ad_account_id = ""
pixel_id = ""
timezone = "America/New_York"
experience = {experience}
# gross_margin_pct = 0.64   # <- 请由超管确认扣除高风控通道费后的真实净贡献毛利率；未设置前按默认假设标黄提示
product = {product}
"""


class Refused(ValueError):
    """A request that cannot be carried out, in words for the person: which field, what to do, HTTP status."""

    def __init__(self, field: str, message: str, code: int = 400):
        super().__init__(message)
        self.field, self.message, self.code = field, message, code


def clean_name(raw) -> str:
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", str(raw or "")).split())[:40].strip()


def clean_site(raw) -> str:
    """'https://www.Store.Example/shop?x=1' -> 'store.example'."""
    s = re.sub(r"^[a-z][a-z0-9+.-]*://", "", str(raw or "").strip().lower())
    return re.split(r"[/?#:\s]", s, maxsplit=1)[0].strip(".").removeprefix("www.")


def _file(cfg) -> Path:
    return cfg.root / "config" / "buyers.toml"


def _folders(cfg, buyer_id: str):
    return ((cfg.inbox / buyer_id, "README.txt"), (cfg.creatives / buyer_id, None), (cfg.buyers_dir / buyer_id, "profile.md"))


def _write(path: Path, text: str) -> None:
    tomllib.loads(text)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _on_file(cfg) -> list[Buyer]:
    try:
        return config.load_buyers(_file(cfg))
    except ValueError as e:
        raise Refused(
            "",
            _("The list of sites on the server cannot be read, so nothing was changed. Tell Claude: "
              "config/buyers.toml needs a look ({error}).", error=e),
            500,
        ) from None


def next_id(cfg, taken: set[str]) -> str:
    """b6 after b5, supporting arbitrary 1..N sites."""
    numbers = [int(m.group(1)) for i in taken if (m := re.fullmatch(r"b(\d+)", i))]
    n = max(numbers or [len(taken)]) + 1
    while f"b{n}" in taken or any((d / f"b{n}").exists() for d in (cfg.inbox, cfg.creatives, cfg.buyers_dir, cfg.archive)):
        n += 1
    return f"b{n}"


def prepare(cfg, buyer: Buyer) -> None:
    """Create the folders a buyer needs, with upload instructions and an initial coaching profile."""
    (cfg.inbox / buyer.id).mkdir(parents=True, exist_ok=True)
    (cfg.creatives / buyer.id).mkdir(parents=True, exist_ok=True)
    readme = cfg.inbox / buyer.id / "README.txt"
    if not readme.exists():
        readme.write_text(INBOX_README.format(name=buyer.label), encoding="utf-8")
    prof = cfg.buyers_dir / buyer.id / "profile.md"
    if not prof.exists():
        prof.parent.mkdir(parents=True, exist_ok=True)
        prof.write_text(
            PROFILE_TEMPLATE.format(
                name=buyer.label,
                site=buyer.site or "(not set)",
                experience=buyer.experience,
                today=date.today().isoformat(),
            ),
            encoding="utf-8",
        )


def add(cfg, name, site, experience="intermediate") -> Buyer:
    """Append one site to config/buyers.toml, create its folders, and bring ``cfg.buyers`` up to date."""
    name, site = clean_name(name), clean_site(site)
    if len(name) < 2:
        raise Refused("name", _("Enter the buyer's name."))
    if not _DOMAIN.fullmatch(site):
        raise Refused("site", _("Enter the store's address as a domain, for example store.example."))
    if experience not in EXPERIENCE:
        raise Refused("experience", _("Choose one of the three levels."))
    current = _on_file(cfg)
    for b in current:
        if b.site.strip().lower() == site:
            raise Refused("site", _("This store is already in the list, under {name}.", name=b.label), 409)
    if len(current) >= MAX_SITES:
        raise Refused(
            "",
            _("There are already {count} sites, the most these pages take. Tell Claude if more are needed.", count=len(current)),
            409,
        )
    bid = next_id(cfg, {b.id for b in current})
    products = {b.product for b in current if b.product}
    product = products.pop() if len(products) == 1 else "Lyophilized Research Peptides Kits (US & PR)"
    q = lambda v: json.dumps(v, ensure_ascii=False)
    path = _file(cfg)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    block = BLOCK.format(id=q(bid), name=q(name), site=q(site), experience=q(experience), product=q(product))
    _write(path, text.rstrip("\n") + "\n" + block if text.strip() else block.lstrip("\n"))
    cfg.buyers = _on_file(cfg)
    prepare(cfg, cfg.buyer(bid))
    return cfg.buyer(bid)


def is_empty(cfg, con, buyer_id: str) -> bool:
    """True while nothing has been stored for the site: no upload, note, forecast or analysis, no file of its own."""
    for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
        columns = [c[1] for c in con.execute(f'PRAGMA table_info("{table}")')]
        if "buyer_id" in columns and con.execute(f'SELECT 1 FROM "{table}" WHERE buyer_id=? LIMIT 1', (buyer_id,)).fetchone():
            return False
    for folder, ours in _folders(cfg, buyer_id):
        if folder.is_dir() and any(p.is_file() and p.name != ours for p in folder.rglob("*")):
            return False
    return True


def remove(cfg, con, buyer_id: str) -> Buyer:
    """Take a site that has nothing stored back out of the config file."""
    current = _on_file(cfg)
    index = next((i for i, b in enumerate(current) if b.id == buyer_id), None)
    if index is None:
        raise Refused("", _("That site is no longer there."), 404)
    if not is_empty(cfg, con, buyer_id):
        raise Refused(
            "",
            _("This site already has uploads, notes or analysis, so it stays on the record. Ask Claude to retire it."),
            409,
        )
    path = _file(cfg)
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    tables = [i for i, line in enumerate(lines) if _TABLE.match(line)]
    blocks = [i for i in tables if _BUYER.match(lines[i])]
    unsafe = Refused(
        "",
        _("The site could not be taken out of config/buyers.toml safely, so nothing was changed. Ask Claude to remove it."),
        500,
    )
    if len(blocks) != len(current):
        raise unsafe
    start = blocks[index]
    end = next((i for i in tables if i > start), len(lines))
    while end > start + 1 and (not lines[end - 1].strip() or lines[end - 1].lstrip().startswith("#")):
        end -= 1
    if start > 0 and not lines[start - 1].strip():
        start -= 1
    new = "".join(lines[:start] + lines[end:])
    before, after = tomllib.loads(text), tomllib.loads(new)
    expected = [b for b in before.get("buyer", []) if b.get("id") != buyer_id]
    if after.get("buyer", []) != expected or {k: v for k, v in after.items() if k != "buyer"} != {
        k: v for k, v in before.items() if k != "buyer"
    }:
        raise unsafe
    gone = current[index]
    _write(path, new)
    cfg.buyers = _on_file(cfg)
    for folder, ours in _folders(cfg, buyer_id):
        if ours:
            (folder / ours).unlink(missing_ok=True)
        if folder.is_dir():
            for sub in sorted((p for p in folder.rglob("*") if p.is_dir()), reverse=True):
                _rmdir(sub)
            _rmdir(folder)
    return gone


def _rmdir(folder: Path) -> None:
    try:
        folder.rmdir()
    except OSError:
        pass
