from __future__ import annotations

from .base import AdapterStatus, TradingAdapter


class PaperAdapter(TradingAdapter):
    name = "paper"
    label = "模拟盘"

    def __init__(self, live_trading_locked: bool = True):
        self.live_trading_locked = live_trading_locked

    def status(self) -> AdapterStatus:
        return AdapterStatus(
            name=self.name,
            label=self.label,
            available=True,
            connected=True,
            logged_in=True,
            live_trading_locked=self.live_trading_locked,
            mode="paper",
            message="模拟盘适配器可用，真实交易未启用",
            detail={"supports_order": True, "supports_position": True},
        )
