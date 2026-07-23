"""Fill known careers_url for companies in companies.yaml.

One-shot script — fills URLs for ~60 companies with known career sites.
Prioritizes companies that can use existing platform adapters (Moka/Workday/Feishu).
"""

import yaml
from pathlib import Path

yaml_path = Path("config/companies.yaml")

# Read original
data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
name_map = {c["name"]: i for i, c in enumerate(data)}

# Known career URLs — organized by adapter type priority
url_map = {
    # === Has working adapter code (self_built) ===
    "腾讯": {
        "careers_url": "https://careers.tencent.com/",
        "adapter_type": "tencent",
        "adapter_config": {"language": "zh-cn"},
    },
    "字节跳动": {
        "careers_url": "https://jobs.bytedance.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "百度": {
        "careers_url": "https://talent.baidu.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "美团": {
        "careers_url": "https://zhaopin.meituan.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "京东": {
        "careers_url": "https://zhaopin.jd.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "阿里巴巴": {
        "careers_url": "https://talent.alibaba.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "网易": {
        "careers_url": "https://hr.163.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "拼多多": {
        "careers_url": "https://careers.pinduoduo.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "华为": {
        "careers_url": "https://career.huawei.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "快手": {
        "careers_url": "https://zhaopin.kuaishou.cn/",
        "adapter_type": "spa",
        "adapter_config": {"requires_js": True},
    },
    "B站": {
        "careers_url": "https://jobs.bilibili.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "携程": {
        "careers_url": "https://job.ctrip.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "滴滴出行": {
        "careers_url": "https://talent.didiglobal.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "小红书": {
        "careers_url": "https://job.xiaohongshu.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "唯品会": {
        "careers_url": "https://recruitment.vip.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "搜狐": {
        "careers_url": "https://careers.sohu.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "新浪微博": {
        "careers_url": "https://career.sina.com.cn/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "爱奇艺": {
        "careers_url": "https://zhaopin.iqiyi.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "OPPO": {
        "careers_url": "https://careers.oppo.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "vivo": {
        "careers_url": "https://hr.vivo.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "科大讯飞": {
        "careers_url": "https://campus.iflytek.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "米哈游": {
        "careers_url": "https://ats.openout.mihoyo.com/ats-portal/v1/job/list",
        "adapter_type": "mihoyo",
        "adapter_config": {"channel_id": 1, "hire_type": 0},
    },

    # === Feishu Recruit platform ===
    "小米": {
        "careers_url": "https://xiaomi.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "xiaomi"},
    },
    "360 安全": {
        "careers_url": "https://360.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "360"},
    },
    "莉莉丝": {
        "careers_url": "https://lilithgames.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "lilithgames"},
    },
    "鹰角网络": {
        "careers_url": "https://hypergryph.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "hypergryph"},
    },
    "叠纸游戏": {
        "careers_url": "https://papergames.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "papergames"},
    },
    "智谱华章": {
        "careers_url": "https://zhipu-ai.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "zhipu-ai"},
    },
    "月之暗面": {
        "careers_url": "https://moonshot.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "moonshot"},
    },
    "百川智能": {
        "careers_url": "https://baichuan.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "baichuan"},
    },
    "零一万物 01.AI": {
        "careers_url": "https://01ai.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "01ai"},
    },
    "MiniMax 稀宇科技": {
        "careers_url": "https://minimax.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "minimax"},
    },
    "深度求索（DeepSeek）": {
        "careers_url": "https://deepseek.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "deepseek"},
    },
    "蔚来": {
        "careers_url": "https://nio.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "nio"},
    },
    "小鹏汽车": {
        "careers_url": "https://xiaopeng.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "xiaopeng"},
    },
    "Momenta 魔门塔": {
        "careers_url": "https://momenta.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "momenta"},
    },
    "小马智行": {
        "careers_url": "https://pony.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "pony"},
    },

    # === Moka platform ===
    "知乎": {
        "careers_url": "https://app.mokahr.com/apply/zhihu",
        "adapter_type": "moka",
        "adapter_config": {"slug": "zhihu"},
    },
    "旷视科技": {
        "careers_url": "https://app.mokahr.com/apply/megvii",
        "adapter_type": "moka",
        "adapter_config": {"slug": "megvii"},
    },
    "理想汽车": {
        "careers_url": "https://app.mokahr.com/apply/lixiang",
        "adapter_type": "moka",
        "adapter_config": {"slug": "lixiang"},
    },
    "58 同城": {
        "careers_url": "https://app.mokahr.com/apply/58",
        "adapter_type": "moka",
        "adapter_config": {"slug": "58"},
    },

    # === Workday — remaining foreign companies ===
    "高通": {
        "careers_url": "https://qualcomm.wd5.myworkdayjobs.com/External",
        "adapter_type": "workday",
        "adapter_config": {
            "tenant": "qualcomm", "app": "External",
            "base_domain": "qualcomm.wd5.myworkdayjobs.com",
        },
    },
    "三星（中国）": {
        "careers_url": "https://sec.wd3.myworkdayjobs.com/Samsung_Careers",
        "adapter_type": "workday",
        "adapter_config": {
            "tenant": "sec", "app": "Samsung_Careers",
            "base_domain": "sec.wd3.myworkdayjobs.com",
        },
    },
    "戴尔科技（Dell）": {
        "careers_url": "https://dell.wd1.myworkdayjobs.com/External",
        "adapter_type": "workday",
        "adapter_config": {
            "tenant": "dell", "app": "External",
            "base_domain": "dell.wd1.myworkdayjobs.com",
        },
    },
    "惠普（HP）": {
        "careers_url": "https://hp.wd5.myworkdayjobs.com/External",
        "adapter_type": "workday",
        "adapter_config": {
            "tenant": "hp", "app": "External",
            "base_domain": "hp.wd5.myworkdayjobs.com",
        },
    },
    "甲骨文": {
        "careers_url": "https://eeho.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/",
        "adapter_type": "workday",
        "adapter_config": {},
    },
    "IBM": {
        "careers_url": "https://www.ibm.com/careers/search?field_category=Technology",
        "adapter_type": "workday",
        "adapter_config": {},
    },
    "SAP（思爱普）": {
        "careers_url": "https://jobs.sap.com/",
        "adapter_type": "workday",
        "adapter_config": {},
    },

    # === Beisen companies ===
    "度小满": {
        "careers_url": "https://duxiaoman.iyunjob.com/",
        "adapter_type": "beisen",
        "adapter_config": {},
    },
    "工商银行（工银科技）": {
        "careers_url": "https://job.icbc.com.cn/",
        "adapter_type": "beisen",
        "adapter_config": {},
    },

    # === Other notable companies ===
    "比亚迪": {
        "careers_url": "https://job.byd.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "猿辅导": {
        "careers_url": "https://hr.yuanfudao.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "中兴通讯": {
        "careers_url": "https://job.zte.com.cn/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "联想": {
        "careers_url": "https://jobs.lenovo.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "荣耀": {
        "careers_url": "https://www.hihonor.com/cn/careers/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "用友": {
        "careers_url": "https://careers.yonyou.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "金山办公": {
        "careers_url": "https://join.wps.cn/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "金山云": {
        "careers_url": "https://app.mokahr.com/apply/kingsoft",
        "adapter_type": "moka",
        "adapter_config": {"slug": "kingsoft"},
    },
    "商汤科技": {
        "careers_url": "https://app.mokahr.com/apply/sensetime",
        "adapter_type": "moka",
        "adapter_config": {"slug": "sensetime"},
    },
    "第四范式 4Paradigm": {
        "careers_url": "https://app.mokahr.com/apply/4paradigm",
        "adapter_type": "moka",
        "adapter_config": {"slug": "4paradigm"},
    },
    "地平线机器人": {
        "careers_url": "https://horizonrobotics.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "horizonrobotics"},
    },
    "禾赛科技": {
        "careers_url": "https://hesai.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "hesai"},
    },
    "文远知行": {
        "careers_url": "https://weride.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "weride"},
    },
    "歌尔股份": {
        "careers_url": "https://goertek.jobs.feishu.cn/",
        "adapter_type": "feishu_recruit",
        "adapter_config": {"slug": "goertek"},
    },
    "飞书 Lark（字节）": {
        "careers_url": "https://jobs.bytedance.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "钉钉 DingTalk（阿里）": {
        "careers_url": "https://talent.alibaba.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "高德（阿里）": {
        "careers_url": "https://talent.alibaba.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "百度地图": {
        "careers_url": "https://talent.baidu.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "蚂蚁集团": {
        "careers_url": "https://talent.antgroup.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "菜鸟网络": {
        "careers_url": "https://talent.alibaba.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "TikTok": {
        "careers_url": "https://careers.tiktok.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "Shopee（深圳）": {
        "careers_url": "https://careers.shopee.cn/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "顺丰": {
        "careers_url": "https://hr.sf-express.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "滴滴": {
        "careers_url": "https://talent.didiglobal.com/",
        "adapter_type": "self_built",
        "adapter_config": {},
    },
    "商汤": {
        "careers_url": "https://app.mokahr.com/apply/sensetime",
        "adapter_type": "moka",
        "adapter_config": {"slug": "sensetime"},
    },
}

# Apply updates
stats = {"url_added": 0, "type_changed": 0, "not_found": [], "skipped": []}
for name, updates in url_map.items():
    if name not in name_map:
        stats["not_found"].append(name)
        continue
    idx = name_map[name]
    c = data[idx]
    old_url = c.get("careers_url")
    new_url = updates["careers_url"]
    if old_url == new_url:
        stats["skipped"].append(name)
        continue
    c["careers_url"] = new_url
    stats["url_added"] += 1
    if updates.get("adapter_type") and c.get("adapter_type") != updates["adapter_type"]:
        c["adapter_type"] = updates["adapter_type"]
        stats["type_changed"] += 1
    if updates.get("adapter_config"):
        c["adapter_config"] = updates["adapter_config"]

# Save
yaml_path.write_text(
    yaml.dump(data, allow_unicode=True, default_flow_style=False, sort_keys=False),
    encoding="utf-8",
)

print(f"companies.yaml updated: {yaml_path}")
print(f"  URLs added: {stats['url_added']}")
print(f"  Adapter types changed: {stats['type_changed']}")
print(f"  Already had URL (skipped): {len(stats['skipped'])}")
if stats["not_found"]:
    print(f"  NOT FOUND in YAML ({len(stats['not_found'])}):")
    for n in stats["not_found"]:
        print(f"    - {n}")
total_with_url = sum(1 for c in data if c.get("careers_url"))
print(f"  Total companies: {len(data)}")
print(f"  Companies with URL now: {total_with_url} / {len(data)}")
