"""Fix remaining Workday companies with exact YAML names."""
import yaml
from pathlib import Path

yaml_path = Path("config/companies.yaml")
data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))

updates = {
    # Microsoft → use existing microsoft adapter
    "微软": {
        "careers_url": "https://careers.microsoft.com/",
        "adapter_type": "microsoft",
        "adapter_config": {},
    },
    # Samsung → use verified Workday config
    "三星": {
        "careers_url": "https://sec.wd3.myworkdayjobs.com/Samsung_Careers",
        "adapter_type": "workday",
        "adapter_config": {
            "tenant": "sec", "app": "Samsung_Careers",
            "base_domain": "sec.wd3.myworkdayjobs.com",
        },
    },
    # Samsung China → same Workday config
    "三星（中国）": {
        "careers_url": "https://sec.wd3.myworkdayjobs.com/Samsung_Careers",
        "adapter_type": "workday",
        "adapter_config": {
            "tenant": "sec", "app": "Samsung_Careers",
            "base_domain": "sec.wd3.myworkdayjobs.com",
        },
    },
    # VMware → recategorize as self_built (Broadcom acquisition, complex)
    "VMware（被博通收购）": {
        "careers_url": "https://www.broadcom.com/company/careers",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    # Sony → self_built
    "索尼": {
        "careers_url": "https://www.sony.com/en/SonyInfo/Careers/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    # Ericsson → maybe workday, fill placeholder
    "爱立信": {
        "careers_url": "https://ericsson.wd1.myworkdayjobs.com/External",
        "adapter_type": "workday",
        "adapter_config": {
            "tenant": "ericsson", "app": "External",
            "base_domain": "ericsson.wd1.myworkdayjobs.com",
        },
    },
    # SAP → maybe workday, fill placeholder
    "SAP（思爱普）": {
        "careers_url": "https://sap.wd1.myworkdayjobs.com/External",
        "adapter_type": "workday",
        "adapter_config": {
            "tenant": "sap", "app": "External",
            "base_domain": "sap.wd1.myworkdayjobs.com",
        },
    },
    # Dyson → self_built
    "戴森（Dyson）": {
        "careers_url": "https://careers.dyson.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    # LINE → self_built
    "LINE（日本）": {
        "careers_url": "https://linecorp.com/en/careers/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    # Mercari → self_built
    "Mercari（日本）": {
        "careers_url": "https://careers.mercari.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    # Epic Games → maybe workday, fill placeholder
    "Epic Games（美国）": {
        "careers_url": "https://epicgames.wd1.myworkdayjobs.com/External",
        "adapter_type": "workday",
        "adapter_config": {
            "tenant": "epicgames", "app": "External",
            "base_domain": "epicgames.wd1.myworkdayjobs.com",
        },
    },
}

stats = {"updated": 0, "not_found": []}
for name, cfg in updates.items():
    found = False
    for c in data:
        if c["name"] == name:
            c["careers_url"] = cfg["careers_url"]
            c["adapter_type"] = cfg["adapter_type"]
            c["adapter_config"] = cfg["adapter_config"]
            stats["updated"] += 1
            found = True
            break
    if not found:
        stats["not_found"].append(name)

yaml_path.write_text(
    yaml.dump(data, allow_unicode=True, default_flow_style=False, sort_keys=False),
    encoding="utf-8",
)

print(f"Updated: {stats['updated']}")
if stats["not_found"]:
    print(f"Not found: {stats['not_found']}")

# Final stats
with_url = sum(1 for c in data if c.get("careers_url"))
total = len(data)
adapter_counts = {}
for c in data:
    t = c.get("adapter_type", "?")
    adapter_counts[t] = adapter_counts.get(t, 0) + 1

print(f"\nFinal stats: {with_url}/{total} companies have URL")
print("By adapter type:")
for t, n in sorted(adapter_counts.items(), key=lambda x: -x[1]):
    has_url = sum(1 for c in data if c.get("adapter_type") == t and c.get("careers_url"))
    print(f"  {t:20s}: {n:3d} total, {has_url:3d} with URL")

# Show workday companies with their configs
print("\nFinal Workday companies:")
for c in data:
    if c.get("adapter_type") == "workday":
        cfg = c.get("adapter_config", {})
        has_cfg = bool(cfg and cfg.get("tenant") and cfg.get("app") and cfg.get("base_domain"))
        print(f"  [{'OK' if has_cfg else 'XX'}] {c['name'][:30]:30s} {str(cfg)[:80]}")
