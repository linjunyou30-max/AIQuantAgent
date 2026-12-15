from __future__ import annotations

from dataclasses import dataclass, asdict


@dataclass
class AdapterStatus:
    name: str
    label: str
    available: bool
    connected: bool
    logged_in: bool
    live_trading_locked: bool
    mode: str
    message: str
    detail: dict

    def to_dict(self) -> dict:
        return asdict(self)


class TradingAdapter:
    name = "base"
    label = "基础适配器"

    def status(self) -> AdapterStatus:
        return AdapterStatus(
            name=self.name,
            label=self.label,
            available=False,
            connected=False,
            logged_in=False,
            live_trading_locked=True,
            mode="unknown",
            message="未实现",
            detail={},
        )
