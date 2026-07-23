"""Apply known adapter_type overrides to companies.yaml based on findings.

Run once after md_to_yaml.py to correct specific companies whose actual ATS
was discovered via probe. Keeps md_to_yaml.py clean (it only does heuristic
guessing) while this script carries ground-truth overrides.

Usage:
    python scripts/apply_known_overrides.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

# (company_name, adapter_type) overrides — discovered via live probe.
# Slugs/configs are left as {} for the user to fill from DevTools inspection.
OVERRIDES: dict[str, str] = {
    # Self-built ATS (verified live)
    "米哈游": "mihoyo",      # uses ats.openout.mihoyo.com, NOT Moka
    "微软": "microsoft",    # uses apply.careers.microsoft.com PCS, NOT Workday
    "Microsoft": "microsoft",
    # Moka tenants (confirmed by HTML scan of their career sites)
    "微博": "moka",
    "58 同城": "moka",
    "知乎": "moka",
    # SPA-only (need Playwright fallback)
    "360 集团": "spa",
    "快手": "spa",
    "BOSS 直聘": "spa",
}


def main(argv: list[str] | None = None) -> int:
    parser_path = Path("config/companies.yaml")
    if argv:
        parser_path = Path(argv[0])
    if not parser_path.exists():
        print(f"ERROR: {parser_path} not found", file=sys.stderr)
        return 1

    data = yaml.safe_load(parser_path.read_text(encoding="utf-8"))
    changes = 0
    for c in data:
        if c["name"] in OVERRIDES:
            new_type = OVERRIDES[c["name"]]
            if c.get("adapter_type") != new_type:
                print(f"  {c['name']}: {c.get('adapter_type')} → {new_type}")
                c["adapter_type"] = new_type
                changes += 1

    parser_path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    print(f"\nApplied {changes} override(s) → {parser_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
