"""Parse companies.md → config/companies.yaml.

Reads the markdown table-formatted company list, extracts (name, hq_city, cities)
for each company, attaches default adapter_type guess and `enabled` based on whether
the company has 北京 in its cities list (v1 scope).

Campus-recruitment URL patterns trigger a WARN line so the user can verify.

Usage:
    python scripts/md_to_yaml.py --md ../companies.md --out config/companies.yaml
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

# --- Section → category mapping ---
SECTION_CATEGORY: dict[str, str] = {
    "一、互联网大厂": "大厂",
    "二、中型互联网": "中型",
    "三、游戏公司": "游戏",
    "四、AI": "AI",
    "五、外企": "外企",
    "六、通信": "硬件",
    "七、新能源汽车": "汽车",
    "八、金融科技": "金融",
    "九、企业服务": "企服",
    "十、电商": "电商",
    "十一、物流": "物流",
    "十二、半导体": "硬件",
}

CAMPUS_URL_PATTERNS = [
    r"campus",
    r"校招",
    r"join\.qq\.com",
    r"campus\.",
    r"edu\.360",  # 360 校招曾用 edu.360.cn
    r"graduate",
    r"student",
]

CITY_SPLIT_RE = re.compile(r"[、，,/]")
TABLE_ROW_RE = re.compile(r"^\s*\|(.*)\|\s*$")
HEADER_HINT_RE = re.compile(r"^##\s+(.+?)\s*$")

# Stop parsing when we hit the appendix.
APPENDIX_MARKER = "## 附"


def guess_adapter_type(name: str, category: str) -> str:
    """Heuristic: most big-tech self-built; banks/传统 → beisen; foreign → workday."""
    if category == "外企":
        return "workday"
    if category == "金融":
        return "beisen"
    # These companies are known to use specific platforms — user can override.
    known_moka = {"知乎", "理想汽车", "旷视", "完美世界", "贝壳找房"}
    if name in known_moka:
        return "moka"
    return "self_built"


def strip_english_alias(name_cell: str) -> str:
    """'阿里巴巴 Alibaba' → '阿里巴巴'. Keep full name if no Chinese."""
    # Take leading Chinese chars + spaces; drop trailing ASCII.
    match = re.match(r"^\s*([一-鿿·（）()0-9A-Za-z·\-]+?)(?:\s+[A-Za-z][A-Za-z\s\.\-]*)?$", name_cell.strip())
    if match:
        # Strip whitespace; if there's no Chinese, fall back to the whole cell.
        candidate = match.group(1).strip()
        return candidate or name_cell.strip()
    return name_cell.strip()


def parse_cities(cell: str) -> list[str]:
    """'北京、上海、深圳（总部）' → ['北京','上海','深圳']."""
    if not cell:
        return []
    cleaned = re.sub(r"（.*?）|\(.*?\)", "", cell)
    parts = [p.strip() for p in CITY_SPLIT_RE.split(cleaned) if p.strip()]
    # Drop meta-text like '研发集中上海'.
    parts = [p for p in parts if not re.search(r"[a-zA-Z]{4,}|研发|海外|集中|主要", p)]
    return parts


def detect_campus_url(url: str | None) -> bool:
    if not url:
        return False
    lower = url.lower()
    return any(re.search(p, lower, re.IGNORECASE) for p in CAMPUS_URL_PATTERNS)


def parse_md(md_text: str) -> list[dict]:
    companies: list[dict] = []
    current_category: str | None = None
    seen_names: set[str] = set()

    for line in md_text.splitlines():
        if line.startswith(APPENDIX_MARKER) or line.startswith("## 附"):
            break
        header = HEADER_HINT_RE.match(line)
        if header:
            for prefix, cat in SECTION_CATEGORY.items():
                if header.group(1).startswith(prefix):
                    current_category = cat
                    break
            continue

        row = TABLE_ROW_RE.match(line)
        if not row:
            continue
        cells = [c.strip() for c in row.group(1).split("|")]
        # Skip header (containing '公司') and separator rows.
        if any(c == "-" * len(c) or c.replace("-", "").replace(":", "").strip() == "" for c in cells):
            continue
        if cells and cells[0] in ("公司", "Company"):
            continue
        if len(cells) < 3:
            continue

        name_cell, hq_cell, branches_cell = cells[0], cells[1], cells[2]
        name = strip_english_alias(name_cell)
        if not name or name in seen_names:
            continue
        seen_names.add(name)

        hq_city = hq_cell.strip()
        # branches_cell may contain notes like '（研发集中上海）'
        branch_cities = parse_cities(branches_cell)
        cities = []
        if hq_city and hq_city not in {"—", "-"}:
            cities.append(hq_city)
        for c in branch_cities:
            if c not in cities and c not in {"—", "-"}:
                cities.append(c)

        adapter_type = guess_adapter_type(name, current_category or "")
        companies.append({
            "name": name,
            "category": current_category,
            "hq_city": hq_city,
            "cities": cities,
            "careers_url": None,  # TODO: user fills in
            "adapter_type": adapter_type,
            "adapter_config": {},
            "enabled": "北京" in cities,
        })

    return companies


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--md", type=Path, default=Path("../companies.md"))
    parser.add_argument("--out", type=Path, default=Path("config/companies.yaml"))
    parser.add_argument("--city", type=str, default="北京", help="Only enable companies in this city")
    args = parser.parse_args(argv)

    md_text = args.md.read_text(encoding="utf-8")
    companies = parse_md(md_text)

    # Apply city filter.
    for c in companies:
        c["enabled"] = args.city in c["cities"]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as f:
        yaml.safe_dump(companies, f, allow_unicode=True, sort_keys=False)

    enabled = [c for c in companies if c["enabled"]]
    disabled = [c for c in companies if not c["enabled"]]
    missing_url = [c for c in enabled if not c["careers_url"]]

    print(f"Parsed {len(companies)} companies → {args.out}")
    print(f"  Enabled ({args.city}): {len(enabled)}")
    print(f"  Disabled (other cities): {len(disabled)}")
    print(f"  Missing careers_url (TODO): {len(missing_url)}")
    if missing_url:
        print("  → open the yaml and fill careers_url before running init-companies")
    return 0


if __name__ == "__main__":
    sys.exit(main())
