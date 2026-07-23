"""Batch-update Workday companies with correct configs and recategorize non-Workday users.

Confirmed Workday (public myworkdayjobs.com API works):
  - Intel: intel.wd1.myworkdayjobs.com/External
  - Nvidia: nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite
  - Qualcomm: qualcomm.wd5.myworkdayjobs.com/External
  - Samsung: sec.wd3.myworkdayjobs.com/Samsung_Careers

Companies likely NOT using public Workday API (use own career sites):
  - Microsoft → already has microsoft adapter
  - Apple → jobs.apple.com (custom)
  - Amazon → amazon.jobs (custom)
  - Google → careers.google.com (custom)
  - Cisco → jobs.cisco.com (custom)
  - Oracle → oraclecloud.com HCM (custom)
  - IBM → careers.ibm.com (custom)
  - Booking → careers.booking.com
  - Stripe → stripe.com/jobs
  - LINE → linecorp.com
  - Mercari → mercari.com
  - Shopee → careers.shopee.cn
  - TikTok → careers.tiktok.com
  - Grab → grab.careers
  - Meta → metacareers.com
  - PayPal → paypal.com/careers

Companies that might use Workday but need investigation:
  - VMware/Broadcom, Sony, eBay, MongoDB, Red Hat, Motorola, Ericsson, SAP, Dyson, Epic Games
  These return 422 with guessed app names — need to find correct app or use their own sites.
"""

import yaml
from pathlib import Path

yaml_path = Path("config/companies.yaml")
data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))

# == Confirmed Workday configs ==
workday_configs = {
    "英特尔": {
        "careers_url": "https://intel.wd1.myworkdayjobs.com/External",
        "adapter_config": {
            "tenant": "intel", "app": "External",
            "base_domain": "intel.wd1.myworkdayjobs.com",
        },
    },
    "英伟达": {
        "careers_url": "https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite",
        "adapter_config": {
            "tenant": "nvidia", "app": "NVIDIAExternalCareerSite",
            "base_domain": "nvidia.wd5.myworkdayjobs.com",
        },
    },
    "高通": {
        "careers_url": "https://qualcomm.wd5.myworkdayjobs.com/External",
        "adapter_config": {
            "tenant": "qualcomm", "app": "External",
            "base_domain": "qualcomm.wd5.myworkdayjobs.com",
        },
    },
    "三星（中国）": {
        "careers_url": "https://sec.wd3.myworkdayjobs.com/Samsung_Careers",
        "adapter_config": {
            "tenant": "sec", "app": "Samsung_Careers",
            "base_domain": "sec.wd3.myworkdayjobs.com",
        },
    },
}

# == Companies to recategorize as self_built (don't use myworkdayjobs.com) ==
recategorize = {
    "苹果": {
        "careers_url": "https://jobs.apple.com/en-us/search?location=china",
        "adapter_type": "self_built",
    },
    "亚马逊 Amazon（AWS）": {
        "careers_url": "https://www.amazon.jobs/en/locations/beijing-china",
        "adapter_type": "self_built",
    },
    "谷歌": {
        "careers_url": "https://www.google.com/about/careers/applications/locations/beijing-china",
        "adapter_type": "self_built",
    },
    "思科": {
        "careers_url": "https://jobs.cisco.com/jobs/SearchJobs",
        "adapter_type": "self_built",
    },
    "甲骨文": {
        "careers_url": "https://eeho.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/",
        "adapter_type": "self_built",
    },
    "IBM": {
        "careers_url": "https://www.ibm.com/careers/search?field_category=Technology",
        "adapter_type": "self_built",
    },
    "索尼": {
        "careers_url": "https://www.sony.com/en/SonyInfo/Careers/",
        "adapter_type": "self_built",
    },
    "戴森（Dyson）": {
        "careers_url": "https://careers.dyson.com/",
        "adapter_type": "self_built",
    },
    "Booking": {
        "careers_url": "https://careers.booking.com/",
        "adapter_type": "self_built",
    },
    "Stripe": {
        "careers_url": "https://stripe.com/jobs",
        "adapter_type": "self_built",
    },
    "Meta": {
        "careers_url": "https://www.metacareers.com/",
        "adapter_type": "self_built",
    },
    "PayPal": {
        "careers_url": "https://careers.pypl.com/",
        "adapter_type": "self_built",
    },
    "TikTok（字节海外）": {
        "careers_url": "https://careers.tiktok.com/",
        "adapter_type": "self_built",
    },
    "Shopee（新加坡）": {
        "careers_url": "https://careers.shopee.sg/",
        "adapter_type": "self_built",
    },
    "Grab（新加坡）": {
        "careers_url": "https://www.grab.careers/",
        "adapter_type": "self_built",
    },
    "LINE（日本）": {
        "careers_url": "https://linecorp.com/en/careers/",
        "adapter_type": "self_built",
    },
    "Mercari（日本）": {
        "careers_url": "https://careers.mercari.com/",
        "adapter_type": "self_built",
    },
}

# == Companies that likely use Workday but need app name investigation ==
# Keep as workday, mark with placeholder config
maybe_workday = {
    "VMware（被博通收购）": {
        "careers_url": "https://broadcom.wd1.myworkdayjobs.com/External",
        "adapter_config": {"tenant": "broadcom", "app": "External", "base_domain": "broadcom.wd1.myworkdayjobs.com"},
    },
    "eBay": {
        "careers_url": "https://ebay.wd1.myworkdayjobs.com/External",
        "adapter_config": {"tenant": "ebay", "app": "External", "base_domain": "ebay.wd1.myworkdayjobs.com"},
    },
    "MongoDB": {
        "careers_url": "https://mongodb.wd1.myworkdayjobs.com/External",
        "adapter_config": {"tenant": "mongodb", "app": "External", "base_domain": "mongodb.wd1.myworkdayjobs.com"},
    },
    "Red Hat 红帽": {
        "careers_url": "https://redhat.wd1.myworkdayjobs.com/External",
        "adapter_config": {"tenant": "redhat", "app": "External", "base_domain": "redhat.wd1.myworkdayjobs.com"},
    },
    "摩托罗拉": {
        "careers_url": "https://motorolasolutions.wd1.myworkdayjobs.com/External",
        "adapter_config": {"tenant": "motorolasolutions", "app": "External", "base_domain": "motorolasolutions.wd1.myworkdayjobs.com"},
    },
    "爱立信": {
        "careers_url": "https://ericsson.wd1.myworkdayjobs.com/External",
        "adapter_config": {"tenant": "ericsson", "app": "External", "base_domain": "ericsson.wd1.myworkdayjobs.com"},
    },
    "SAP（思爱普）": {
        "careers_url": "https://sap.wd1.myworkdayjobs.com/External",
        "adapter_config": {"tenant": "sap", "app": "External", "base_domain": "sap.wd1.myworkdayjobs.com"},
    },
    "Epic Games（美国）": {
        "careers_url": "https://epicgames.wd1.myworkdayjobs.com/External",
        "adapter_config": {"tenant": "epicgames", "app": "External", "base_domain": "epicgames.wd1.myworkdayjobs.com"},
    },
}

stats = {"workday_confirmed": 0, "recategorized": 0, "maybe_workday": 0, "not_found": []}

# Apply confirmed Workday configs
for name, cfg in workday_configs.items():
    found = False
    for c in data:
        if c["name"] == name:
            c["careers_url"] = cfg["careers_url"]
            c["adapter_config"] = cfg["adapter_config"]
            c["adapter_type"] = "workday"
            stats["workday_confirmed"] += 1
            found = True
            break
    if not found:
        stats["not_found"].append(name)

# Recategorize non-Workday companies
for name, cfg in recategorize.items():
    found = False
    for c in data:
        if c["name"] == name:
            c["careers_url"] = cfg["careers_url"]
            if "adapter_type" in cfg:
                c["adapter_type"] = cfg["adapter_type"]
            c["adapter_config"] = {}  # clear broken workday config
            stats["recategorized"] += 1
            found = True
            break
    if not found:
        stats["not_found"].append(name)

# Fill maybe-workday configs
for name, cfg in maybe_workday.items():
    found = False
    for c in data:
        if c["name"] == name:
            c["careers_url"] = cfg["careers_url"]
            c["adapter_config"] = cfg["adapter_config"]
            stats["maybe_workday"] += 1
            found = True
            break
    if not found:
        stats["not_found"].append(name)

yaml_path.write_text(
    yaml.dump(data, allow_unicode=True, default_flow_style=False, sort_keys=False),
    encoding="utf-8",
)

print(f"Updated companies.yaml:")
print(f"  Workday confirmed (working API): {stats['workday_confirmed']}")
print(f"  Recategorized to self_built: {stats['recategorized']}")
print(f"  Maybe Workday (needs app verification): {stats['maybe_workday']}")
if stats["not_found"]:
    print(f"  NOT FOUND: {stats['not_found']}")

# Stats
with_url = sum(1 for c in data if c.get("careers_url"))
workday_count = sum(1 for c in data if c.get("adapter_type") == "workday")
print(f"  Total with URL: {with_url}")
print(f"  Total workday type: {workday_count}")
