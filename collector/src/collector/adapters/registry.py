"""Adapter registry — map adapter_type string → adapter class.

Concrete adapter classes self-register via `register()`. The registry is
intentionally simple — adapter_type is a free-form string in company config,
so unknown types raise a clear error pointing back to the misconfigured company.
"""

from __future__ import annotations

from typing import Any

import structlog

from collector.adapters.base import JobAdapter
from collector.models import Company


class UnknownAdapterError(KeyError):
    def __init__(self, adapter_type: str, company_name: str | None = None) -> None:
        msg = f"unknown adapter_type={adapter_type!r}"
        if company_name:
            msg += f" (company={company_name!r})"
        super().__init__(msg)
        self.adapter_type = adapter_type
        self.company_name = company_name


class AdapterRegistry:
    def __init__(self) -> None:
        self._registry: dict[str, type[JobAdapter]] = {}
        self._log = structlog.get_logger("adapter_registry")

    def register(self, adapter_type: str, cls: type[JobAdapter]) -> None:
        if adapter_type in self._registry and self._registry[adapter_type] is not cls:
            self._log.warning(
                "adapter_overwritten", adapter_type=adapter_type,
                old=self._registry[adapter_type].__name__, new=cls.__name__,
            )
        self._registry[adapter_type] = cls

    def is_registered(self, adapter_type: str) -> bool:
        return adapter_type in self._registry

    def known_types(self) -> list[str]:
        return sorted(self._registry.keys())

    def build(self, company: Company, **deps: Any) -> JobAdapter:
        cls = self._registry.get(company.adapter_type)
        if cls is None:
            raise UnknownAdapterError(company.adapter_type, company.name)
        return cls(
            company_id=company.id,
            adapter_config=dict(company.adapter_config or {}),
            **deps,
        )


def default_registry() -> AdapterRegistry:
    """Construct a registry populated with built-in adapters."""
    from collector.adapters.echo import EchoAdapter
    from collector.adapters.platforms.beisen import BeisenAdapter
    from collector.adapters.platforms.feishu_recruit import FeishuRecruitAdapter
    from collector.adapters.platforms.moka import MokaAdapter
    from collector.adapters.platforms.workday import WorkdayAdapter
    from collector.adapters.self_built.alibaba import AlibabaAdapter
    from collector.adapters.self_built.antgroup import AntGroupAdapter
    from collector.adapters.self_built.ctrip import CtripAdapter
    from collector.adapters.self_built.baidu import BaiduAdapter
    from collector.adapters.self_built.bilibili import BilibiliAdapter
    from collector.adapters.self_built.bytedance import BytedanceAdapter
    from collector.adapters.self_built.jd import JDAdapter
    from collector.adapters.self_built.meituan import MeituanAdapter
    from collector.adapters.self_built.microsoft import MicrosoftAdapter
    from collector.adapters.self_built.mihoyo import MihoyoAdapter
    from collector.adapters.self_built.spa import SpaAdapter
    from collector.adapters.self_built.tencent import TencentAdapter

    registry = AdapterRegistry()
    registry.register("echo", EchoAdapter)
    # Platforms
    registry.register("workday", WorkdayAdapter)
    registry.register("moka", MokaAdapter)
    registry.register("feishu_recruit", FeishuRecruitAdapter)
    registry.register("beisen", BeisenAdapter)
    # Self-built
    registry.register("tencent", TencentAdapter)
    registry.register("bilibili", BilibiliAdapter)
    registry.register("bytedance", BytedanceAdapter)
    registry.register("baidu", BaiduAdapter)
    registry.register("meituan", MeituanAdapter)
    registry.register("antgroup", AntGroupAdapter)
    registry.register("ctrip", CtripAdapter)
    registry.register("alibaba", AlibabaAdapter)
    registry.register("jd", JDAdapter)
    registry.register("mihoyo", MihoyoAdapter)
    registry.register("microsoft", MicrosoftAdapter)
    registry.register("spa", SpaAdapter)
    return registry
