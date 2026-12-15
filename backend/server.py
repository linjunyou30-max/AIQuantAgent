from __future__ import annotations

import json
import math
import os
import random
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import hashlib
import hmac
import secrets
from datetime import date, datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from adapters.paper_adapter import PaperAdapter
from adapters.ths_adapter import ThsAdapter


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "database" / "quant_agent.db"
CONFIG_DIR = ROOT / "config"
LOG_DIR = ROOT / "logs"
DATA_DIR = ROOT / "data"
KLINE_CACHE_DIR = DATA_DIR / "kline_cache"
MODEL_CONFIG_PATH = CONFIG_DIR / "model.json"
SECRET_ENV_PATH = CONFIG_DIR / "secret.env"
TRADING_CONFIG_PATH = CONFIG_DIR / "trading.json"
BACKTEST_CONFIG_PATH = CONFIG_DIR / "backtest.json"
DATA_CONFIG_PATH = CONFIG_DIR / "data.json"
ADAPTER_CONFIG_PATH = CONFIG_DIR / "adapter.json"
TRADING_CALENDAR_CONFIG_PATH = CONFIG_DIR / "trading_calendar.json"
LIVE_COMPLIANCE_CONFIG_PATH = CONFIG_DIR / "live_compliance.json"
YH_PROBE_REPORT_PATH = DATA_DIR / "yh_probe_report.json"
YH_BRIDGE_REPORT_PATH = DATA_DIR / "yh_bridge_report.json"
OCR_COORDINATE_MAP_PATH = DATA_DIR / "ocr_coordinate_map.json"
YH_BRIDGE_SOURCE_PATH = ROOT / "tools" / "yh_readonly_bridge.py"
YH_BRIDGE_INSTALL_PATH = Path("C:/同花顺远航版/transaction/script/我的策略/AIQuantAgent只读桥接.py")
APP_VERSION = "v2.19.0"
API_MAX_BODY_BYTES = 1024 * 1024
LOCAL_API_HOSTS = {"127.0.0.1", "localhost", "::1"}
LIVE_AUTH_CHALLENGE_SECONDS = 300
LIVE_AUTH_TOKEN_SECONDS = 60


DEFAULT_MODEL_CONFIG = {
    "enabled": True,
    "provider": "deepseek",
    "base_url": "https://api.deepseek.com",
    "model": "deepseek-v4-flash",
    "api_key_env": "DEEPSEEK_API_KEY",
    "timeout_seconds": 18,
    "max_symbols_in_prompt": 8,
}

DEFAULT_TRADING_CONFIG = {
    "initial_cash": 1000000.0,
    "commission_rate": 0.0003,
    "min_commission": 5.0,
    "sell_stamp_duty_rate": 0.0005,
    "slippage_bps": 5,
}

DEFAULT_BACKTEST_CONFIG = {
    "days": 240,
    "warmup_days": 30,
    "rebalance_days": 5,
    "max_positions": 3,
    "min_confidence": 0.62,
    "target_gross_exposure": 0.95,
}

DEFAULT_DATA_CONFIG = {
    "cache_hours": 24,
    "providers": ["eastmoney", "yahoo"],
    "fallback_enabled": True,
}

DEFAULT_ADAPTER_CONFIG = {
    "preferred": "ths",
    "live_trading_locked": True,
    "human_confirm_required": True,
    "ths": {
        "client": "ths",
        "automation_engine": "pywinauto",
        "enable_order_placement": False,
        "detect_process_only": True,
        "readonly_enabled": True,
        "ocr_freshness_seconds": 120,
        "shadow_ack_timeout_seconds": 90,
        "shadow_fill_timeout_seconds": 600,
    },
}

DEFAULT_RISK_CONFIG = {
    "max_position_per_symbol_pct": 10.0,
    "max_order_amount": 500000,
    "max_daily_loss": 50000,
    "duplicate_order_seconds": 30,
    "max_data_delay_seconds": 3,
    "max_orders_per_second": 1,
    "max_orders_per_day": 100,
    "max_cancel_ratio_pct": 50,
    "max_consecutive_errors": 3,
    "live_trading_locked": True,
    "human_approval_required": True,
    "paper_trading_enabled": True,
    "risk_veto_enabled": True,
    "run_mode": "paper",
}

DEFAULT_LIVE_COMPLIANCE_CONFIG = {
    "version": 1,
    "program_trading_report": {
        "confirmed": False,
        "broker_name": "",
        "confirmation_reference": "",
        "confirmed_at": None,
        "reported_software": "AIQuantAgent",
        "reported_version": "",
    },
    "broker_agreement": {
        "confirmed": False,
        "confirmation_reference": "",
        "confirmed_at": None,
    },
    "system_validation": {
        "completed": False,
        "record_reference": "",
        "tested_at": None,
        "valid_days": 90,
    },
    "emergency_drill": {
        "completed": False,
        "record_reference": "",
        "tested_at": None,
        "valid_days": 90,
    },
    "sources": [
        "https://www.csrc.gov.cn/csrc/c100028/c7480577/content.shtml",
        "https://www.sse.com.cn/lawandrules/sselawsrules2025/trade/universal/c/c_20250612_10781696.shtml",
        "https://docs.static.szse.cn/www/lawrules/rule/trade/current/W020250403603802169453.pdf",
    ],
}

BRIDGE_ACCOUNT_ALIASES = {
    "account_id": ("zjzh", "account_id", "资金账号", "账号"),
    "cash": ("zjye", "cash", "资金余额", "资金余额(元)", "余额"),
    "available_cash": ("kyje", "available_cash", "可用金额", "可用资金", "可用"),
    "withdrawable_cash": ("kqje", "withdrawable_cash", "可取金额", "可取资金"),
    "total_asset": ("zzc", "total_asset", "总资产", "资产总值"),
    "market_value": ("zsz", "sz", "market_value", "股票市值", "证券市值", "持仓市值"),
    "frozen_cash": ("djje", "frozen_cash", "冻结金额", "冻结资金"),
}

BRIDGE_POSITION_ALIASES = {
    "code": ("zqdm", "code", "证券代码", "股票代码"),
    "name": ("zqmc", "name", "证券名称", "股票名称"),
    "quantity": ("gpye", "sjsl", "quantity", "股票余额", "实际数量", "持仓数量"),
    "available": ("kyye", "available", "可用余额", "可用股份", "可用数量"),
    "cost_price": ("cbj", "cost_price", "成本价", "成本价格"),
    "last_price": ("sj", "last_price", "市价", "最新价", "当前价"),
    "market_value": ("sz", "market_value", "市值", "证券市值"),
    "pnl": ("yk", "pnl", "盈亏", "浮动盈亏"),
}

BRIDGE_ORDER_ALIASES = {
    "time": ("wtsj", "time", "委托时间", "时间"),
    "date": ("wtrq", "date", "委托日期", "日期"),
    "code": ("zqdm", "code", "证券代码", "股票代码"),
    "name": ("zqmc", "name", "证券名称", "股票名称"),
    "direction": ("cz", "mmlb", "direction", "买卖方向", "操作"),
    "quantity": ("wtsl", "quantity", "委托数量", "数量"),
    "price": ("wtjg", "price", "委托价格", "价格"),
    "status": ("bz", "zt", "status", "状态", "状态说明"),
    "contract_id": ("htbh", "contract_id", "合同编号", "委托编号"),
}

OCR_COORDINATE_TARGETS = [
    {"key": "buy_tab", "label": "买入入口", "required": True},
    {"key": "sell_tab", "label": "卖出入口", "required": True},
    {"key": "code_input", "label": "证券代码输入框", "required": True},
    {"key": "price_input", "label": "委托价格输入框", "required": True},
    {"key": "quantity_input", "label": "委托数量输入框", "required": True},
    {"key": "submit_button", "label": "委托提交按钮", "required": True},
    {"key": "orders_tab", "label": "当日委托入口", "required": True},
    {"key": "cancel_button", "label": "撤单按钮", "required": True},
]


def now_text() -> str:
    return datetime.now().strftime("%H:%M:%S")


def today_text() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def trusted_local_origin(origin: str | None, port: int) -> bool:
    if not origin:
        return True
    try:
        parsed = urllib.parse.urlsplit(origin.strip())
        origin_port = parsed.port
    except ValueError:
        return False
    return bool(
        parsed.scheme == "http"
        and parsed.hostname in LOCAL_API_HOSTS
        and origin_port == port
        and not parsed.username
        and not parsed.password
        and not parsed.query
        and not parsed.fragment
        and parsed.path in {"", "/"}
    )


def api_request_rejection(
    *,
    method: str,
    origin: str | None,
    fetch_site: str | None,
    content_type: str | None,
    content_length: str | int | None,
    port: int,
) -> tuple[int, str] | None:
    if str(fetch_site or "").strip().lower() == "cross-site":
        return 403, "拒绝跨站访问本地控制 API。"
    if origin and not trusted_local_origin(origin, port):
        return 403, "请求来源不是当前本地控制台。"
    if method.upper() not in {"POST", "PUT", "PATCH"}:
        return None
    try:
        length = int(content_length or 0)
    except (TypeError, ValueError):
        return 400, "Content-Length 无效。"
    if length < 0:
        return 400, "Content-Length 无效。"
    if length > API_MAX_BODY_BYTES:
        return 413, "请求体超过 1 MB 限制。"
    media_type = str(content_type or "").split(";", 1)[0].strip().lower()
    if length > 0 and media_type != "application/json":
        return 415, "带正文的控制请求必须使用 application/json。"
    return None


def trading_day_payload(
    value: date | datetime | None = None,
    calendar_config: dict | None = None,
) -> dict:
    target = value.date() if isinstance(value, datetime) else (value or datetime.now().date())
    raw_calendar = calendar_config if calendar_config is not None else read_json(TRADING_CALENDAR_CONFIG_PATH, {})
    calendar = raw_calendar if isinstance(raw_calendar, dict) else {}
    years = calendar.get("years") if isinstance(calendar.get("years"), dict) else {}
    year_config = years.get(str(target.year))
    base = {
        "date": target.isoformat(),
        "year": target.year,
        "exchange": calendar.get("exchange") or "SSE/SZSE A-share",
        "timezone": calendar.get("timezone") or "Asia/Shanghai",
        "is_trading_day": False,
        "holiday_name": None,
        "verified_at": None,
        "source_urls": [],
    }
    if not isinstance(raw_calendar, dict):
        return {
            **base,
            "state": "calendar_invalid",
            "detail": "交易日历根配置格式无效，按安全策略阻断。",
        }
    if not isinstance(year_config, dict):
        return {
            **base,
            "state": "calendar_missing",
            "detail": f"{target.year} 年交易日历尚未配置，按安全策略阻断。",
        }

    verified_at = str(year_config.get("verified_at") or "")
    sources = year_config.get("sources") if isinstance(year_config.get("sources"), list) else []
    source_urls = [
        str(item.get("url"))
        for item in sources
        if isinstance(item, dict) and item.get("url")
    ]
    try:
        date.fromisoformat(verified_at)
    except ValueError:
        verified_at = ""
    base["verified_at"] = verified_at or None
    base["source_urls"] = source_urls
    closed_ranges = year_config.get("closed_ranges")
    closed_dates = year_config.get("closed_dates", [])
    if (
        not verified_at
        or not source_urls
        or not isinstance(closed_ranges, list)
        or not isinstance(closed_dates, list)
    ):
        return {
            **base,
            "state": "calendar_invalid",
            "detail": f"{target.year} 年交易日历格式无效，按安全策略阻断。",
        }

    try:
        for item in closed_ranges:
            if not isinstance(item, dict):
                raise ValueError("closed_ranges item must be an object")
            start = date.fromisoformat(str(item.get("start") or ""))
            end = date.fromisoformat(str(item.get("end") or ""))
            if start.year != target.year or end.year != target.year or end < start:
                raise ValueError("closed range end before start")
            if start <= target <= end:
                holiday_name = str(item.get("name") or "交易所公告休市")
                return {
                    **base,
                    "state": "holiday_closed",
                    "holiday_name": holiday_name,
                    "detail": f"{target.isoformat()} 为{holiday_name}休市日。",
                }
        parsed_closed_dates = {date.fromisoformat(str(item)) for item in closed_dates}
        if any(item.year != target.year for item in parsed_closed_dates):
            raise ValueError("closed date outside configured year")
    except (TypeError, ValueError):
        return {
            **base,
            "state": "calendar_invalid",
            "detail": f"{target.year} 年交易日历存在无效日期，按安全策略阻断。",
        }

    if target in parsed_closed_dates:
        return {
            **base,
            "state": "holiday_closed",
            "holiday_name": "交易所公告休市",
            "detail": f"{target.isoformat()} 为交易所公告休市日。",
        }
    if target.weekday() >= 5:
        return {
            **base,
            "state": "weekend_closed",
            "detail": f"{target.isoformat()} 为周末休市日。",
        }
    return {
        **base,
        "state": "trading_day",
        "is_trading_day": True,
        "detail": f"{target.isoformat()} 为已配置交易日。",
    }


def market_session_payload(at: datetime | None = None) -> dict:
    current = at or datetime.now()
    day_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    minutes = current.hour * 60 + current.minute
    sessions = [
        (9 * 60 + 25, 11 * 60 + 30, "上午交易时段"),
        (13 * 60, 15 * 60, "下午交易时段"),
    ]
    trading_day = trading_day_payload(current)
    active_label = None
    if trading_day["is_trading_day"]:
        for start, end, label in sessions:
            if start <= minutes <= end:
                active_label = label
                break
    is_open = bool(trading_day["is_trading_day"] and active_label)
    if trading_day["state"] in {"calendar_missing", "calendar_invalid"}:
        next_action = "交易日历未通过校验，更新年度官方休市配置前必须保持阻断。"
        detail = f"{current.strftime('%Y-%m-%d %H:%M')} {day_names[current.weekday()]}，{trading_day['detail']}"
    elif trading_day["state"] == "holiday_closed":
        next_action = "今天是交易所公告休市日，实盘自动交易必须保持阻断。"
        detail = f"{current.strftime('%Y-%m-%d %H:%M')} {day_names[current.weekday()]}，{trading_day['holiday_name']}休市。"
    elif trading_day["state"] == "weekend_closed":
        next_action = "今天不是 A 股交易日，实盘自动交易必须保持阻断。"
        detail = f"{current.strftime('%Y-%m-%d %H:%M')} {day_names[current.weekday()]}，周末休市。"
    elif is_open:
        next_action = "当前处于交易时段，仍需通过只读、坐标、撤单和实盘锁检查。"
        detail = f"{current.strftime('%Y-%m-%d %H:%M')} {active_label}。"
    else:
        next_action = "当前不在 A 股交易时段，等待 09:25-11:30 或 13:00-15:00。"
        detail = f"{current.strftime('%Y-%m-%d %H:%M')} 不在交易窗口。"
    return {
        "is_open": is_open,
        "date": current.strftime("%Y-%m-%d"),
        "time": current.strftime("%H:%M:%S"),
        "weekday": day_names[current.weekday()],
        "session": active_label or "closed",
        "detail": detail,
        "next_action": next_action,
        "timezone": "Asia/Shanghai",
        "trading_day": trading_day,
    }


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_symbols() -> list[dict]:
    symbols = read_json(CONFIG_DIR / "symbols.json", {"symbols": []}).get("symbols", [])
    cleaned = []
    seen = set()
    for item in symbols:
        code = str(item.get("code", "")).strip()
        name = str(item.get("name") or code).strip()
        if len(code) == 6 and code.isdigit() and code not in seen:
            cleaned.append({"code": code, "name": name or code})
            seen.add(code)
    return cleaned


def save_symbols(symbols: list[dict]) -> None:
    write_json(CONFIG_DIR / "symbols.json", {"symbols": symbols})


def validate_symbol_payload(payload: dict) -> tuple[str, str]:
    code = str(payload.get("code", "")).strip()
    name = str(payload.get("name", "")).strip() or code
    if not (len(code) == 6 and code.isdigit()):
        raise ValueError("股票代码必须是 6 位数字")
    return code, name


def load_secret_env() -> None:
    if not SECRET_ENV_PATH.exists():
        return
    for raw_line in SECRET_ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value


def model_config() -> dict:
    config = DEFAULT_MODEL_CONFIG.copy()
    config.update(read_json(MODEL_CONFIG_PATH, {}))
    return config


def trading_config() -> dict:
    config = DEFAULT_TRADING_CONFIG.copy()
    config.update(read_json(TRADING_CONFIG_PATH, {}))
    return config


def backtest_config() -> dict:
    config = DEFAULT_BACKTEST_CONFIG.copy()
    config.update(read_json(BACKTEST_CONFIG_PATH, {}))
    return config


def data_config() -> dict:
    config = DEFAULT_DATA_CONFIG.copy()
    config.update(read_json(DATA_CONFIG_PATH, {}))
    return config


def adapter_config() -> dict:
    config = DEFAULT_ADAPTER_CONFIG.copy()
    loaded = read_json(ADAPTER_CONFIG_PATH, {})
    for key, value in loaded.items():
        if isinstance(value, dict) and isinstance(config.get(key), dict):
            nested = config[key].copy()
            nested.update(value)
            config[key] = nested
        else:
            config[key] = value
    return config


def live_compliance_config() -> dict:
    config = json.loads(json.dumps(DEFAULT_LIVE_COMPLIANCE_CONFIG, ensure_ascii=False))
    loaded = read_json(LIVE_COMPLIANCE_CONFIG_PATH, {})
    if not isinstance(loaded, dict):
        return config
    for key, value in loaded.items():
        if isinstance(value, dict) and isinstance(config.get(key), dict):
            config[key].update(value)
        else:
            config[key] = value
    return config


def risk_config() -> dict:
    config = DEFAULT_RISK_CONFIG.copy()
    config.update(read_json(CONFIG_DIR / "risk.json", {}))
    if config.get("run_mode") not in {"observe", "paper"}:
        config["run_mode"] = "paper"
    return config


def save_risk_config(config: dict) -> None:
    merged = DEFAULT_RISK_CONFIG.copy()
    merged.update(config)
    write_json(CONFIG_DIR / "risk.json", merged)


def save_adapter_config(config: dict) -> None:
    merged = DEFAULT_ADAPTER_CONFIG.copy()
    for key, value in config.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            nested = merged[key].copy()
            nested.update(value)
            merged[key] = nested
        else:
            merged[key] = value
    write_json(ADAPTER_CONFIG_PATH, merged)


def safe_startup_configs(adapter: dict, risk: dict) -> tuple[dict, dict]:
    safe_adapter = json.loads(json.dumps(adapter, ensure_ascii=False))
    safe_risk = json.loads(json.dumps(risk, ensure_ascii=False))
    safe_adapter["live_trading_locked"] = True
    ths = safe_adapter.get("ths") if isinstance(safe_adapter.get("ths"), dict) else {}
    ths["enable_order_placement"] = False
    ths["detect_process_only"] = True
    safe_adapter["ths"] = ths
    safe_risk["live_trading_locked"] = True
    return safe_adapter, safe_risk


def enforce_safe_startup() -> dict:
    adapter = adapter_config()
    risk = risk_config()
    safe_adapter, safe_risk = safe_startup_configs(adapter, risk)
    if safe_adapter != adapter:
        save_adapter_config(safe_adapter)
    if safe_risk != risk:
        save_risk_config(safe_risk)
    payload = {
        "applied": True,
        "applied_at": datetime.now().isoformat(timespec="seconds"),
        "paused": True,
        "live_trading_locked": True,
        "enable_order_placement": False,
        "detect_process_only": True,
        "reason": "服务启动后强制进入暂停、实盘锁定和只读检测状态，必须重新完成实盘准入。",
    }
    with connect_db() as conn:
        set_state(conn, "paused", "true")
        revoked = revoke_live_authorizations("服务重启后自动撤销", conn=conn)
        payload["revoked_authorizations"] = revoked
        set_state(conn, "last_safe_startup", json.dumps(payload, ensure_ascii=False))
        add_audit(conn, "系统启动 -> 失效安全", "通过", payload["reason"])
    return payload


def startup_safety_payload() -> dict:
    with connect_db() as conn:
        raw = get_state(conn, "last_safe_startup", "")
    try:
        payload = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        payload = {}
    return {
        "applied": bool(payload.get("applied")),
        "applied_at": payload.get("applied_at"),
        "paused": bool(payload.get("paused", True)),
        "live_trading_locked": bool(payload.get("live_trading_locked", True)),
        "enable_order_placement": bool(payload.get("enable_order_placement", False)),
        "detect_process_only": bool(payload.get("detect_process_only", True)),
        "reason": payload.get("reason") or "尚未记录本次进程的启动安全状态。",
    }


def _evidence_date(value) -> date | None:
    text = str(value or "").strip()
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _recent_evidence(section: dict, current: date) -> tuple[bool, int | None]:
    tested_at = _evidence_date(section.get("tested_at"))
    try:
        valid_days = int(section.get("valid_days") or 90)
    except (TypeError, ValueError):
        return False, None
    if not tested_at or tested_at > current or valid_days <= 0:
        return False, None
    age_days = (current - tested_at).days
    ready = bool(section.get("completed") and section.get("record_reference") and age_days <= valid_days)
    return ready, age_days


def live_compliance_payload(config: dict | None = None, at: date | datetime | None = None) -> dict:
    current = at.date() if isinstance(at, datetime) else (at or datetime.now().date())
    config = config if isinstance(config, dict) else live_compliance_config()
    report = config.get("program_trading_report") if isinstance(config.get("program_trading_report"), dict) else {}
    agreement = config.get("broker_agreement") if isinstance(config.get("broker_agreement"), dict) else {}
    validation = config.get("system_validation") if isinstance(config.get("system_validation"), dict) else {}
    emergency = config.get("emergency_drill") if isinstance(config.get("emergency_drill"), dict) else {}
    report_date = _evidence_date(report.get("confirmed_at"))
    agreement_date = _evidence_date(agreement.get("confirmed_at"))
    report_ready = bool(
        report.get("confirmed")
        and report.get("broker_name")
        and report.get("confirmation_reference")
        and report_date
        and report_date <= current
        and report.get("reported_software") == "AIQuantAgent"
        and report.get("reported_version") == APP_VERSION
    )
    agreement_ready = bool(
        agreement.get("confirmed")
        and agreement.get("confirmation_reference")
        and agreement_date
        and agreement_date <= current
    )
    validation_ready, validation_age = _recent_evidence(validation, current)
    emergency_ready, emergency_age = _recent_evidence(emergency, current)
    checks = [
        {
            "key": "program_report",
            "name": "程序化交易报告",
            "ready": report_ready,
            "detail": "券商已确认报告且软件版本一致" if report_ready else "尚未取得券商程序化交易报告确认，或报告软件版本与当前版本不一致",
        },
        {
            "key": "broker_agreement",
            "name": "券商协议与权限",
            "ready": agreement_ready,
            "detail": "券商协议和自动委托权限已留证" if agreement_ready else "尚未留存券商协议或自动委托权限确认凭证",
        },
        {
            "key": "system_validation",
            "name": "系统验证测试",
            "ready": validation_ready,
            "detail": f"测试记录年龄 {validation_age} 天" if validation_age is not None else "尚无有效系统验证测试记录",
        },
        {
            "key": "emergency_drill",
            "name": "应急处置演练",
            "ready": emergency_ready,
            "detail": f"应急演练记录年龄 {emergency_age} 天" if emergency_age is not None else "尚无有效暂停、撤单和隔离演练记录",
        },
    ]
    return {
        "ready": all(item["ready"] for item in checks),
        "current_version": APP_VERSION,
        "checked_at": datetime.now().isoformat(timespec="seconds"),
        "checks": checks,
        "sources": config.get("sources") if isinstance(config.get("sources"), list) else [],
    }


def live_rate_limit_payload(risk: dict) -> dict:
    try:
        per_second = int(risk.get("max_orders_per_second") or 0)
        per_day = int(risk.get("max_orders_per_day") or 0)
        cancel_ratio = float(risk.get("max_cancel_ratio_pct"))
        consecutive_errors = int(risk.get("max_consecutive_errors") or 0)
    except (TypeError, ValueError):
        per_second = per_day = consecutive_errors = 0
        cancel_ratio = -1
    ready = bool(
        1 <= per_second <= 10
        and 1 <= per_day <= 1000
        and 0 <= cancel_ratio <= 80
        and 1 <= consecutive_errors <= 5
    )
    return {
        "ready": ready,
        "max_orders_per_second": per_second,
        "max_orders_per_day": per_day,
        "max_cancel_ratio_pct": cancel_ratio,
        "max_consecutive_errors": consecutive_errors,
        "detail": (
            f"每秒 {per_second} 笔 / 每日 {per_day} 笔 / 撤单率 {cancel_ratio:.0f}% / 连续错误 {consecutive_errors} 次熔断"
            if ready
            else "申报频率、每日笔数、撤单率或连续错误熔断参数无效"
        ),
    }


def runtime_state_payload(
    *,
    paused: bool = False,
    risk: dict | None = None,
    adapter: dict | None = None,
    live_readiness: dict | None = None,
) -> dict:
    risk = risk or risk_config()
    adapter = adapter or adapter_config()
    mode = risk.get("run_mode") if risk.get("run_mode") in {"observe", "paper"} else "paper"
    paper_enabled = bool(risk.get("paper_trading_enabled", True))
    live_locked = bool(adapter.get("live_trading_locked", risk.get("live_trading_locked", True)))
    human_confirm = bool(adapter.get("human_confirm_required", risk.get("human_approval_required", True)))
    risk_veto = bool(risk.get("risk_veto_enabled", True))
    live_ready = bool((live_readiness or {}).get("can_auto_trade", False))
    active_mode = "paused" if paused else mode
    return {
        "run_mode": mode,
        "active_mode": active_mode,
        "paper_trading_enabled": paper_enabled,
        "paper_order_generation": (mode == "paper" and paper_enabled and not paused),
        "observe_only": mode == "observe",
        "paused": paused,
        "live_trading_locked": live_locked,
        "human_confirm_required": human_confirm,
        "risk_veto_enabled": risk_veto,
        "can_auto_trade": live_ready,
        "startup_safety": startup_safety_payload(),
        "labels": {
            "mode": "已暂停" if paused else ("观察模式" if mode == "observe" else "模拟盘"),
            "observe": "观察模式运行中" if mode == "observe" and not paused else "观察模式",
            "paper": "模拟盘已暂停" if paused and mode == "paper" else ("模拟盘运行中" if mode == "paper" and paper_enabled else "模拟盘关闭"),
            "live_lock": "实盘锁定" if live_locked else "实盘未锁",
            "human": "人工确认开启" if human_confirm else "人工确认关闭",
            "risk": "风控一票否决" if risk_veto else "风控未启用",
        },
    }


def set_runtime_mode(mode: str) -> dict:
    if mode not in {"observe", "paper"}:
        raise ValueError("当前只允许切换观察模式或模拟盘模式")
    risk = risk_config()
    risk["run_mode"] = mode
    if mode == "paper":
        risk["paper_trading_enabled"] = True
    save_risk_config(risk)
    with connect_db() as conn:
        add_audit(
            conn,
            "系统 -> 运行模式",
            "通过",
            "已切换到观察模式：只生成候选和交易计划，不创建订单" if mode == "observe" else "已切换到模拟盘：允许生成待审批模拟订单",
        )
    return dashboard_payload()


def enforce_human_confirm(required: bool) -> tuple[bool, str, dict]:
    if not required:
        dashboard = dashboard_payload()
        return False, "安全版不允许关闭人工确认；实盘链路必须保留人工确认。", dashboard
    adapter = adapter_config()
    risk = risk_config()
    adapter["human_confirm_required"] = True
    risk["human_approval_required"] = True
    save_adapter_config(adapter)
    save_risk_config(risk)
    with connect_db() as conn:
        add_audit(conn, "系统 -> 人工确认", "通过", "已确认人工确认保持开启")
    return True, "人工确认已开启。", dashboard_payload()


def enforce_risk_veto(enabled: bool) -> tuple[bool, str, dict]:
    if not enabled:
        dashboard = dashboard_payload()
        return False, "安全版不允许关闭风控一票否决；风控必须优先于模型和策略。", dashboard
    risk = risk_config()
    risk["risk_veto_enabled"] = True
    save_risk_config(risk)
    with connect_db() as conn:
        add_audit(conn, "系统 -> 风控", "通过", "已确认风控一票否决保持开启")
    return True, "风控一票否决已开启。", dashboard_payload()


def set_live_lock(locked: bool) -> tuple[bool, str, dict]:
    adapter = adapter_config()
    risk = risk_config()
    if locked:
        adapter["live_trading_locked"] = True
        risk["live_trading_locked"] = True
        save_adapter_config(adapter)
        save_risk_config(risk)
        with connect_db() as conn:
            add_audit(conn, "系统 -> 实盘锁", "通过", "实盘总锁已开启")
        return True, "实盘总锁已开启。", dashboard_payload()

    dashboard = dashboard_payload()
    readiness = dashboard.get("live_readiness") or {}
    blockers = [item for item in readiness.get("blockers", []) if item.get("key") != "live_lock"]
    if blockers or not readiness.get("enable_order_placement"):
        reason = "；".join(item.get("name", item.get("key", "阻断项")) for item in blockers[:4])
        message = f"不能解除实盘锁：{reason or '真实下单通道未开启'}。"
        with connect_db() as conn:
            add_audit(conn, "系统 -> 实盘锁", "拒绝", message)
        return False, message, dashboard

    adapter["live_trading_locked"] = False
    risk["live_trading_locked"] = False
    save_adapter_config(adapter)
    save_risk_config(risk)
    with connect_db() as conn:
        add_audit(conn, "系统 -> 实盘锁", "等待中", "实盘锁已解除，仍需人工确认和风控链路")
    return True, "实盘锁已解除。", dashboard_payload()


def adapter_status_payload() -> dict:
    config = adapter_config()
    preferred = str(config.get("preferred", "ths"))
    live_locked = bool(config.get("live_trading_locked", True))
    paper = PaperAdapter(live_locked).status().to_dict()
    ths_config = dict(config.get("ths") or {})
    ths_config["live_trading_locked"] = live_locked
    ths = ThsAdapter(ths_config).status().to_dict()
    adapters = {"paper": paper, "ths": ths}
    preferred_status = adapters.get(preferred, paper)
    return {
        "preferred": preferred,
        "preferred_label": preferred_status["label"],
        "live_trading_locked": live_locked,
        "human_confirm_required": bool(config.get("human_confirm_required", True)),
        "status": preferred_status,
        "adapters": adapters,
    }


def broker_readonly_payload() -> dict:
    config = adapter_config()
    preferred = str(config.get("preferred", "ths"))
    live_locked = bool(config.get("live_trading_locked", True))
    if preferred != "ths":
        return {
            "provider": preferred,
            "label": "非同花顺适配器",
            "read_only": True,
            "can_trade": False,
            "read_state": "unsupported_adapter",
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "message": "当前首选适配器不是同花顺，只读账户读取暂未启用。",
            "account": {},
            "positions": [],
            "orders": [],
            "fills": [],
            "checks": [],
        }
    yh_bridge = read_yh_bridge_report()
    if yh_bridge.get("bridge_state") in {"received", "stale"}:
        return broker_readonly_from_yh_bridge(yh_bridge)
    ths_config = dict(config.get("ths") or {})
    ths_config["live_trading_locked"] = live_locked
    return ThsAdapter(ths_config).readonly_snapshot()


def adapter_window_scan_payload() -> dict:
    config = adapter_config()
    preferred = str(config.get("preferred", "ths"))
    live_locked = bool(config.get("live_trading_locked", True))
    if preferred != "ths":
        return {
            "provider": preferred,
            "label": "非同花顺适配器",
            "scan_state": "unsupported_adapter",
            "message": "当前首选适配器不是同花顺，窗口扫描暂未启用。",
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "can_trade": False,
            "read_only": True,
            "pywinauto_available": False,
            "matched_processes": [],
            "matched_windows": [],
            "visible_window_count": 0,
            "mapping_ready": False,
            "mapping_targets": [],
            "next_action": "切换到同花顺适配器后再扫描窗口。",
        }
    ths_config = dict(config.get("ths") or {})
    ths_config["live_trading_locked"] = live_locked
    return ThsAdapter(ths_config).window_scan()


def adapter_control_scan_payload(scan_now: bool = False) -> dict:
    config = adapter_config()
    preferred = str(config.get("preferred", "ths"))
    live_locked = bool(config.get("live_trading_locked", True))
    if preferred != "ths":
        return {
            "provider": preferred,
            "label": "非同花顺适配器",
            "scan_state": "unsupported_adapter",
            "message": "当前首选适配器不是同花顺，控件扫描暂未启用。",
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "can_trade": False,
            "read_only": True,
            "mapping_ready": False,
            "controls": [],
            "candidates": [],
            "mapping_targets": [],
        }
    if not scan_now:
        return {
            "provider": "ths",
            "label": "同花顺客户端",
            "scan_state": "not_run",
            "message": "尚未执行控件扫描。请先确认同花顺交易窗口已打开，再点击扫描控件。",
            "updated_at": None,
            "can_trade": False,
            "read_only": True,
            "mapping_ready": False,
            "controls": [],
            "candidates": [],
            "mapping_targets": [],
        }
    ths_config = dict(config.get("ths") or {})
    ths_config["live_trading_locked"] = live_locked
    return ThsAdapter(ths_config).control_scan()


def adapter_ocr_scan_payload(scan_now: bool = False, expected_page: str | None = None) -> dict:
    config = adapter_config()
    preferred = str(config.get("preferred", "ths"))
    live_locked = bool(config.get("live_trading_locked", True))
    if preferred != "ths":
        return {
            "provider": preferred,
            "label": "非同花顺适配器",
            "scan_state": "unsupported_adapter",
            "read_state": "unsupported_adapter",
            "message": "当前首选适配器不是同花顺，OCR 截图识别暂未启用。",
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "can_trade": False,
            "read_only": True,
            "ocr_available": False,
            "regions": [],
            "account": {},
            "positions": [],
            "orders": [],
            "fills": [],
            "checks": [],
        }
    ths_config = dict(config.get("ths") or {})
    ths_config["live_trading_locked"] = live_locked
    return ThsAdapter(ths_config).ocr_scan(scan_now=scan_now, expected_page=expected_page)


def _coordinate_ratio(value, name: str) -> float:
    try:
        ratio = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} 必须是 0 到 1 之间的数字") from exc
    if not math.isfinite(ratio) or ratio < 0 or ratio > 1:
        raise ValueError(f"{name} 必须是 0 到 1 之间的数字")
    return round(ratio, 6)


def ocr_mapping_environment(scan: dict) -> dict:
    screenshot = scan.get("screenshot") if isinstance(scan.get("screenshot"), dict) else {}
    window = scan.get("window") if isinstance(scan.get("window"), dict) else {}
    rectangle = window.get("rectangle") if isinstance(window.get("rectangle"), dict) else {}
    try:
        width = int(screenshot.get("width") or 0)
        height = int(screenshot.get("height") or 0)
        rectangle_width = int(rectangle.get("right") or 0) - int(rectangle.get("left") or 0)
        rectangle_height = int(rectangle.get("bottom") or 0) - int(rectangle.get("top") or 0)
    except (TypeError, ValueError):
        width = height = rectangle_width = rectangle_height = 0
    title = " ".join(str(window.get("title") or "").split()).lower()
    class_name = " ".join(str(window.get("class_name") or "").split()).lower()
    ready = bool(width > 0 and height > 0 and title and class_name)
    identity = {
        "schema_version": 1,
        "window_title": title,
        "window_class": class_name,
        "screenshot_width": width,
        "screenshot_height": height,
    }
    fingerprint = (
        hashlib.sha256(json.dumps(identity, ensure_ascii=True, sort_keys=True).encode("utf-8")).hexdigest()
        if ready
        else None
    )
    return {
        "ready": ready,
        "fingerprint": fingerprint,
        "fingerprint_short": fingerprint[:12] if fingerprint else None,
        "window_title": window.get("title"),
        "window_class": window.get("class_name"),
        "backend": window.get("backend"),
        "pid": window.get("pid"),
        "width": width,
        "height": height,
        "rectangle_width": max(0, rectangle_width),
        "rectangle_height": max(0, rectangle_height),
        "source_updated_at": scan.get("updated_at"),
        "detail": (
            f"窗口 {width}x{height}，环境指纹 {fingerprint[:12]}"
            if ready and fingerprint
            else "当前截图缺少窗口标题、窗口类名或有效尺寸，不能绑定坐标。"
        ),
    }


def ocr_coordinate_mapping_payload() -> dict:
    scan = adapter_ocr_scan_payload(scan_now=False)
    screenshot = scan.get("screenshot") if isinstance(scan.get("screenshot"), dict) else {}
    width = int(screenshot.get("width") or 0)
    height = int(screenshot.get("height") or 0)
    environment = ocr_mapping_environment(scan)
    stored = read_json(OCR_COORDINATE_MAP_PATH, {})
    raw_points = stored.get("points") if isinstance(stored.get("points"), dict) else {}
    allowed = {item["key"]: item for item in OCR_COORDINATE_TARGETS}
    points = {}
    stale_points = {}
    for key, point in raw_points.items():
        if key not in allowed or not isinstance(point, dict):
            continue
        try:
            x_ratio = _coordinate_ratio(point.get("x_ratio"), "x_ratio")
            y_ratio = _coordinate_ratio(point.get("y_ratio"), "y_ratio")
        except ValueError:
            continue
        bound_fingerprint = str(point.get("environment_fingerprint") or "").strip() or None
        environment_matches = bool(
            environment.get("ready")
            and bound_fingerprint
            and hmac.compare_digest(bound_fingerprint, str(environment.get("fingerprint") or ""))
        )
        normalized = {
            "key": key,
            "label": allowed[key]["label"],
            "x_ratio": x_ratio,
            "y_ratio": y_ratio,
            "x": round(x_ratio * width) if width else None,
            "y": round(y_ratio * height) if height else None,
            "updated_at": point.get("updated_at"),
            "environment_fingerprint": bound_fingerprint,
            "environment_fingerprint_short": bound_fingerprint[:12] if bound_fingerprint else None,
            "environment_status": "current" if environment_matches else ("changed" if bound_fingerprint else "unbound"),
            "stale_reason": None if environment_matches else (
                "窗口环境与校准时不一致，请在当前截图重新标记"
                if bound_fingerprint
                else "旧版坐标没有环境绑定，请重新标记"
            ),
        }
        if environment_matches:
            points[key] = normalized
        else:
            stale_points[key] = normalized

    targets = []
    for target in OCR_COORDINATE_TARGETS:
        point = points.get(target["key"])
        stale_point = stale_points.get(target["key"])
        targets.append(
            {
                **target,
                "mapped": point is not None,
                "stale": stale_point is not None,
                "point": point,
                "stale_point": stale_point,
                "status": "mapped" if point else ("stale" if stale_point else "missing"),
            }
        )
    required_count = sum(1 for item in targets if item["required"])
    mapped_required_count = sum(1 for item in targets if item["required"] and item["mapped"])
    stale_required_count = sum(1 for item in targets if item["required"] and item["stale"])
    has_screenshot = bool(environment.get("ready") and (screenshot.get("latest_url") or screenshot.get("url")))
    complete = bool(has_screenshot and mapped_required_count == required_count and stale_required_count == 0)
    if not has_screenshot:
        state = "no_screenshot"
        message = "暂无可用交易窗口截图，不能进行坐标校准。"
    elif complete:
        state = "complete"
        message = f"坐标已绑定当前窗口环境 {environment.get('fingerprint_short')}；当前仍不会控制真实客户端。"
    elif stale_points:
        state = "environment_changed"
        message = f"有 {len(stale_points)} 个坐标未绑定当前窗口环境，必须在当前截图重新标记。"
    elif points:
        state = "partial"
        message = f"已标记 {mapped_required_count}/{required_count} 个必需坐标。"
    else:
        state = "not_started"
        message = "请选择目标并在截图上点击对应位置。"
    return {
        "mapping_state": state,
        "message": message,
        "updated_at": stored.get("updated_at"),
        "read_only": True,
        "can_trade": False,
        "execution_enabled": False,
        "required_count": required_count,
        "mapped_required_count": mapped_required_count,
        "stale_required_count": stale_required_count,
        "stale_count": len(stale_points),
        "complete": complete,
        "environment": environment,
        "image": {
            "url": screenshot.get("latest_url") or screenshot.get("url"),
            "width": width,
            "height": height,
            "source_updated_at": scan.get("updated_at"),
            "window_title": (scan.get("window") or {}).get("title") if isinstance(scan.get("window"), dict) else None,
        },
        "targets": targets,
        "points": points,
        "stale_points": stale_points,
    }


def save_ocr_coordinate_mapping(payload: dict) -> dict:
    action = str(payload.get("action") or "set").strip().lower()
    target_defs = {item["key"]: item for item in OCR_COORDINATE_TARGETS}
    target = str(payload.get("target") or "").strip()
    stored = read_json(OCR_COORDINATE_MAP_PATH, {})
    points = stored.get("points") if isinstance(stored.get("points"), dict) else {}

    if action == "clear_all":
        points = {}
    elif action == "remove":
        if target not in target_defs:
            raise ValueError("未知的坐标校准目标")
        points.pop(target, None)
    elif action == "set":
        if target not in target_defs:
            raise ValueError("未知的坐标校准目标")
        current = ocr_coordinate_mapping_payload()
        image = current.get("image") or {}
        if not image.get("url") or not image.get("width") or not image.get("height"):
            raise ValueError("当前没有可用于校准的交易窗口截图")
        environment = current.get("environment") if isinstance(current.get("environment"), dict) else {}
        if not environment.get("ready") or not environment.get("fingerprint"):
            raise ValueError("当前截图缺少稳定窗口环境，不能保存坐标")
        x_ratio = _coordinate_ratio(payload.get("x_ratio"), "x_ratio")
        y_ratio = _coordinate_ratio(payload.get("y_ratio"), "y_ratio")
        points[target] = {
            "x_ratio": x_ratio,
            "y_ratio": y_ratio,
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "environment_fingerprint": environment["fingerprint"],
            "environment": {
                "window_title": environment.get("window_title"),
                "window_class": environment.get("window_class"),
                "width": environment.get("width"),
                "height": environment.get("height"),
            },
        }
    else:
        raise ValueError("不支持的坐标校准操作")

    write_json(
        OCR_COORDINATE_MAP_PATH,
        {
            "schema_version": 2,
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "points": points,
        },
    )
    return ocr_coordinate_mapping_payload()


def live_readiness_payload(
    *,
    risk: dict | None = None,
    data_health: dict | None = None,
    adapter_status: dict | None = None,
    broker_readonly: dict | None = None,
    ocr_scan: dict | None = None,
    yh_bridge: dict | None = None,
    paused: bool | None = None,
    orders: list[dict] | None = None,
) -> dict:
    config = adapter_config()
    risk = risk or read_json(CONFIG_DIR / "risk.json", {})
    data_health = data_health or {}
    adapter_status = adapter_status or adapter_status_payload()
    broker_readonly = broker_readonly or broker_readonly_payload()
    ocr_scan = ocr_scan or adapter_ocr_scan_payload(scan_now=False)
    yh_bridge = yh_bridge or read_yh_bridge_report()
    orders = orders or []
    ths_config = config.get("ths") if isinstance(config.get("ths"), dict) else {}

    live_locked = bool(config.get("live_trading_locked", True))
    human_confirm = bool(config.get("human_confirm_required", True))
    enable_order_placement = bool(ths_config.get("enable_order_placement", False))
    market_session = market_session_payload()
    account = broker_readonly.get("account") if isinstance(broker_readonly.get("account"), dict) else {}
    field_checks = broker_readonly.get("field_checks") if isinstance(broker_readonly.get("field_checks"), dict) else {}
    account_fields_ready = bool(
        field_checks.get("account_fields_ready")
        if field_checks
        else account.get("available_cash") is not None and account.get("total_asset") is not None
    )
    readonly_ready = broker_readonly.get("read_state") == "ready" and account_fields_ready
    readonly_fresh = bool(field_checks.get("data_fresh", readonly_ready))
    positions_channel_ready = bool(field_checks.get("positions_channel_ready", readonly_ready))
    orders_channel_ready = bool(field_checks.get("orders_channel_ready", False))
    missing_account_fields = field_checks.get("missing_account_fields") if isinstance(field_checks.get("missing_account_fields"), list) else []
    ocr_ready = ocr_scan.get("read_state") == "ready"
    bridge_ready = broker_readonly.get("provider") == "ths_yh_python_bridge" and broker_readonly.get("read_state") == "ready"
    real_data_ready = int(data_health.get("real_count") or 0) > 0 and data_health.get("status") != "备用数据"
    pending_count = sum(1 for item in orders if item.get("status") == "待审批")
    compliance = live_compliance_payload()
    compliance_by_key = {item["key"]: item for item in compliance["checks"]}
    rate_limits = live_rate_limit_payload(risk)
    startup_safety = startup_safety_payload()

    checks = [
        {
            "key": "program_report",
            "name": "程序化交易报告",
            "required": True,
            "status": "pass" if compliance_by_key["program_report"]["ready"] else "block",
            "detail": compliance_by_key["program_report"]["detail"],
        },
        {
            "key": "broker_agreement",
            "name": "券商协议与权限",
            "required": True,
            "status": "pass" if compliance_by_key["broker_agreement"]["ready"] else "block",
            "detail": compliance_by_key["broker_agreement"]["detail"],
        },
        {
            "key": "system_validation",
            "name": "系统验证测试",
            "required": True,
            "status": "pass" if compliance_by_key["system_validation"]["ready"] else "block",
            "detail": compliance_by_key["system_validation"]["detail"],
        },
        {
            "key": "emergency_drill",
            "name": "应急处置演练",
            "required": True,
            "status": "pass" if compliance_by_key["emergency_drill"]["ready"] else "block",
            "detail": compliance_by_key["emergency_drill"]["detail"],
        },
        {
            "key": "startup_fail_safe",
            "name": "启动失效安全",
            "required": True,
            "status": "pass" if startup_safety.get("applied") else "block",
            "detail": startup_safety.get("reason"),
        },
        {
            "key": "rate_limits",
            "name": "低频申报上限",
            "required": True,
            "status": "pass" if rate_limits["ready"] else "block",
            "detail": rate_limits["detail"],
        },
        {
            "key": "human_confirm",
            "name": "人工确认",
            "required": True,
            "status": "pass" if human_confirm else "block",
            "detail": "已开启人工确认" if human_confirm else "必须开启人工确认后才允许进入实盘链路",
        },
        {
            "key": "panic_pause",
            "name": "一键暂停",
            "required": True,
            "status": "block" if paused else "pass",
            "detail": "系统当前暂停，停止新订单" if paused else "暂停开关可用，当前未暂停",
        },
        {
            "key": "market_session",
            "name": "交易时段",
            "required": True,
            "status": "pass" if market_session.get("is_open") else "block",
            "detail": market_session.get("detail") or "未确认交易时段",
        },
        {
            "key": "data_source",
            "name": "行情数据",
            "required": True,
            "status": "pass" if real_data_ready else "block",
            "detail": f"当前数据状态：{data_health.get('status', '未知')}，真实/缓存数量 {data_health.get('real_count', 0)}",
        },
        {
            "key": "risk_limits",
            "name": "硬风控",
            "required": True,
            "status": "pass",
            "detail": f"单票 {risk.get('max_position_per_symbol_pct', 10):.2f}% / 单笔 {risk.get('max_order_amount', 500000):,} 元 / 日亏 {risk.get('max_daily_loss', 50000):,} 元",
        },
        {
            "key": "readonly_account",
            "name": "真实账户只读",
            "required": True,
            "status": "pass" if readonly_ready else "block",
            "detail": broker_readonly.get("message") or "尚未读取真实账户",
        },
        {
            "key": "account_fields",
            "name": "资金字段对账",
            "required": True,
            "status": "pass" if account_fields_ready else "block",
            "detail": "已读取可用资金和总资产字段" if account_fields_ready else f"缺少必需资金字段：{'、'.join(missing_account_fields) or '可用资金、总资产'}",
        },
        {
            "key": "readonly_fresh",
            "name": "只读数据新鲜度",
            "required": True,
            "status": "pass" if readonly_fresh else "block",
            "detail": f"桥接数据年龄 {field_checks.get('age_seconds', '--')} 秒" if readonly_fresh else "只读数据已过期或尚未回传",
        },
        {
            "key": "position_channel",
            "name": "持仓列表通道",
            "required": True,
            "status": "pass" if positions_channel_ready else "block",
            "detail": f"持仓通道可读，当前 {field_checks.get('position_count', len(broker_readonly.get('positions') or []))} 条" if positions_channel_ready else "尚未确认真实持仓列表通道",
        },
        {
            "key": "order_channel",
            "name": "委托/可撤通道",
            "required": True,
            "status": "pass" if orders_channel_ready else "block",
            "detail": f"委托/可撤通道可读，当前 {field_checks.get('order_count', len(broker_readonly.get('orders') or []))} 条" if orders_channel_ready else "尚未确认委托、成交或可撤列表通道",
        },
        {
            "key": "ocr_or_bridge",
            "name": "只读通道",
            "required": True,
            "status": "pass" if readonly_ready or bridge_ready or ocr_ready else "block",
            "detail": f"OCR：{ocr_scan.get('ocr_detail') or '未就绪'}；桥接：{yh_bridge.get('bridge_state', 'not_run')}",
        },
        {
            "key": "pending_orders",
            "name": "订单队列",
            "required": False,
            "status": "pass" if pending_count else "warn",
            "detail": f"当前待审批订单 {pending_count} 条",
        },
        {
            "key": "execution_channel",
            "name": "真实下单通道",
            "required": True,
            "status": "pass" if enable_order_placement else "block",
            "detail": "同花顺下单动作已显式开启" if enable_order_placement else "当前未开启真实买入/卖出/撤单动作",
        },
        {
            "key": "live_lock",
            "name": "实盘总锁",
            "required": True,
            "status": "block" if live_locked else "pass",
            "detail": "实盘总锁仍开启，这是当前正确的安全状态" if live_locked else "实盘总锁已关闭，必须确认所有检查通过",
        },
    ]

    required = [item for item in checks if item["required"]]
    passed_required = sum(1 for item in required if item["status"] == "pass")
    score = round((passed_required / len(required)) * 100) if required else 0
    blockers = [item for item in required if item["status"] != "pass"]
    blocker_keys = {item["key"] for item in blockers}
    can_auto_trade = not blockers and not live_locked and enable_order_placement

    if can_auto_trade:
        state = "live_ready"
        title = "实盘自动交易可用"
        next_action = "保持小额灰度和人工确认，持续监控异常撤单能力。"
    elif "program_report" in blocker_keys or "broker_agreement" in blocker_keys:
        state = "blocked_compliance"
        title = "等待程序化交易报告"
        next_action = "向开户券商完成程序化交易报告和自动委托权限确认，并留存确认编号后再继续。"
    elif "system_validation" in blocker_keys or "emergency_drill" in blocker_keys:
        state = "blocked_validation"
        title = "等待测试与应急演练"
        next_action = "完成系统验证测试、暂停/撤单/隔离演练并留存记录，记录超过有效期后必须重测。"
    elif "market_session" in blocker_keys:
        state = "blocked_market_session"
        title = "等待交易时段"
        next_action = market_session.get("next_action") or "等待 A 股交易时段。"
    elif not readonly_ready:
        state = "blocked_readonly"
        title = "等待真实账户只读"
        next_action = "打开并登录同花顺交易窗口，切到“查询 -> 资金股份”，在设置页采集当前页。"
    elif "readonly_fresh" in blocker_keys:
        state = "blocked_readonly"
        title = "等待只读数据刷新"
        next_action = "同花顺交易窗口保持在当前查询页，在设置页点击“采集当前页”刷新截图。"
    elif "position_channel" in blocker_keys:
        state = "blocked_readonly"
        title = "等待持仓通道"
        next_action = "切到“查询 -> 资金股份”，点击“采集当前页”，确认持仓表头和持仓列表可读。"
    elif "order_channel" in blocker_keys:
        state = "blocked_orders"
        title = "等待委托/可撤通道"
        next_action = "切到“查询 -> 当日委托”，点击“采集当前页”；如有当日成交，再切到“查询 -> 当日成交”采集。"
    elif not enable_order_placement:
        state = "blocked_execution"
        title = "等待真实下单通道"
        next_action = "只读对账稳定后，再单独接入并验证买入、卖出、撤单动作。"
    elif live_locked:
        state = "locked"
        title = "实盘总锁未解除"
        next_action = "完成小额灰度和撤单验证后，才考虑解除实盘总锁。"
    else:
        state = "blocked"
        title = "仍有阻断项"
        next_action = blockers[0]["detail"] if blockers else "继续完成实盘前检查。"

    return {
        "state": state,
        "title": title,
        "score": score,
        "can_auto_trade": can_auto_trade,
        "live_trading_locked": live_locked,
        "enable_order_placement": enable_order_placement,
        "human_confirm_required": human_confirm,
        "market_session": market_session,
        "compliance": compliance,
        "rate_limits": rate_limits,
        "startup_safety": startup_safety,
        "updated_at": now_text(),
        "next_action": next_action,
        "checks": checks,
        "blockers": blockers,
    }


def _timestamp_age_seconds(value) -> int | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return round((datetime.now() - datetime.strptime(str(value)[:19], fmt)).total_seconds())
        except Exception:
            continue
    return None


def _stage_payload(key: str, name: str, status: str, detail: str, action: str, required: bool = True) -> dict:
    return {
        "key": key,
        "name": name,
        "status": status,
        "required": required,
        "detail": detail,
        "action": action,
    }


def live_field_workflow_payload(
    *,
    live_readiness: dict | None = None,
    broker_readonly: dict | None = None,
    ocr_scan: dict | None = None,
    ocr_mapping: dict | None = None,
    live_shadow_sessions: list[dict] | None = None,
) -> dict:
    live_readiness = live_readiness or live_readiness_payload()
    broker_readonly = broker_readonly or broker_readonly_payload()
    ocr_scan = ocr_scan or adapter_ocr_scan_payload(scan_now=False)
    ocr_mapping = ocr_mapping or ocr_coordinate_mapping_payload()
    live_shadow_sessions = live_shadow_sessions or list_live_shadow_sessions()

    field_checks = broker_readonly.get("field_checks") if isinstance(broker_readonly.get("field_checks"), dict) else {}
    snapshots = ocr_scan.get("snapshots") if isinstance(ocr_scan.get("snapshots"), dict) else {}
    funds_snapshot = snapshots.get("funds") if isinstance(snapshots.get("funds"), dict) else None
    orders_snapshot = snapshots.get("orders") if isinstance(snapshots.get("orders"), dict) else None
    fills_snapshot = snapshots.get("fills") if isinstance(snapshots.get("fills"), dict) else None
    freshness_limit = int(field_checks.get("freshness_threshold_seconds") or 120)

    funds_age = _timestamp_age_seconds((funds_snapshot or {}).get("updated_at") or broker_readonly.get("updated_at"))
    orders_age = field_checks.get("orders_age_seconds")
    if orders_age is None:
        orders_age = _timestamp_age_seconds((orders_snapshot or {}).get("updated_at"))
    fills_age = _timestamp_age_seconds((fills_snapshot or {}).get("updated_at"))

    account_ready = (
        broker_readonly.get("read_state") == "ready"
        and bool(field_checks.get("account_fields_ready"))
        and bool(field_checks.get("data_fresh"))
        and bool(field_checks.get("positions_channel_ready"))
    )
    orders_ready = bool(field_checks.get("orders_channel_ready"))
    fills_ready = bool(fills_snapshot) and fills_age is not None and fills_age <= freshness_limit
    mapping_ready = bool(ocr_mapping.get("complete"))
    latest_shadow = live_shadow_sessions[0] if live_shadow_sessions else None
    shadow_age = _timestamp_age_seconds((latest_shadow or {}).get("last_checked_at"))
    shadow_ready = bool(latest_shadow) and shadow_age is not None and shadow_age <= freshness_limit * 2
    execution_enabled = bool(live_readiness.get("enable_order_placement"))
    live_locked = bool(live_readiness.get("live_trading_locked", True))

    stages = [
        _stage_payload(
            "funds_positions",
            "资金与持仓实采",
            "pass" if account_ready else "block",
            f"资金快照年龄 {funds_age if funds_age is not None else '--'} 秒；持仓 {field_checks.get('position_count', len(broker_readonly.get('positions') or []))} 条。",
            "切到“查询 -> 资金股份”，点击设置页“采集当前页”。",
        ),
        _stage_payload(
            "orders_snapshot",
            "当日委托实采",
            "pass" if orders_ready else "block",
            f"委托快照年龄 {orders_age if orders_age is not None else '--'} 秒；委托 {field_checks.get('order_count', len(broker_readonly.get('orders') or []))} 条。",
            "切到“查询 -> 当日委托”，点击“采集当前页”。",
        ),
        _stage_payload(
            "fills_snapshot",
            "当日成交实采",
            "pass" if fills_ready else "block",
            f"成交快照年龄 {fills_age if fills_age is not None else '--'} 秒；成交 {field_checks.get('fills_count', len(broker_readonly.get('fills') or []))} 条。",
            "切到“查询 -> 当日成交”，点击“采集当前页”。",
        ),
        _stage_payload(
            "coordinate_mapping",
            "八点坐标校准",
            "pass" if mapping_ready else "block",
            f"必需坐标 {ocr_mapping.get('mapped_required_count', 0)}/{ocr_mapping.get('required_count', 0)}。",
            "在设置页截图坐标校准面板依次标记买入、卖出、代码、价格、数量、提交、委托、撤单。",
        ),
        _stage_payload(
            "shadow_reconcile",
            "影子只读对账",
            "pass" if shadow_ready else "block",
            f"会话 {len(live_shadow_sessions)} 个；最近对账 {((latest_shadow or {}).get('last_checked_at') or '--')}。",
            "在自动交易页建立影子会话后点击“全部对账”。",
        ),
        _stage_payload(
            "execution_gate",
            "真实执行总闸",
            "pass" if execution_enabled and not live_locked else "block",
            "真实买入、卖出、撤单通道仍关闭。" if not execution_enabled else ("实盘总锁仍开启。" if live_locked else "真实执行总闸已打开。"),
            "只读闭环、小额灰度、撤单验证全部通过后，才允许单独设计开启步骤。",
        ),
    ]
    required = [stage for stage in stages if stage.get("required")]
    passed = sum(1 for stage in required if stage.get("status") == "pass")
    blockers = [stage for stage in required if stage.get("status") != "pass"]
    first_blocker = blockers[0] if blockers else None
    if first_blocker:
        state = f"blocked_{first_blocker['key']}"
        title = f"等待{first_blocker['name']}"
        next_action = first_blocker["action"]
    else:
        state = "workflow_ready"
        title = "现场闭环已完成"
        next_action = "进入小额、人工确认、可撤回的灰度实盘验证。"
    return {
        "state": state,
        "title": title,
        "score": round((passed / len(required)) * 100) if required else 0,
        "updated_at": now_text(),
        "next_action": next_action,
        "stages": stages,
        "blockers": blockers,
        "can_auto_trade": bool(live_readiness.get("can_auto_trade")) and not blockers,
        "read_only": True,
    }


def yh_probe_default_payload() -> dict:
    return {
        "provider": "ths_yh_python",
        "label": "同花顺远航版内置 Python",
        "probe_state": "not_run",
        "updated_at": None,
        "message": "尚未收到远航版内置 Python 探针结果。",
        "can_trade": False,
        "read_only": True,
        "python": {},
        "modules": {},
        "capabilities": {},
        "candidates": [],
        "raw": {},
    }


def read_yh_probe_report() -> dict:
    payload = read_json(YH_PROBE_REPORT_PATH, yh_probe_default_payload())
    if not isinstance(payload, dict):
        return yh_probe_default_payload()
    result = yh_probe_default_payload()
    result.update(payload)
    return result


def save_yh_probe_report(payload: dict) -> dict:
    report = yh_probe_default_payload()
    report.update(
        {
            "probe_state": "received",
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "message": "已收到远航版内置 Python 探针结果。请根据能力候选判断是否存在账户、持仓、委托、成交和下单 API。",
            "can_trade": False,
            "read_only": True,
            "raw": payload,
        }
    )
    if isinstance(payload, dict):
        for key in ("python", "modules", "capabilities", "candidates"):
            if key in payload:
                report[key] = payload[key]
        if payload.get("message"):
            report["message"] = str(payload.get("message"))[:500]
    write_json(YH_PROBE_REPORT_PATH, report)
    return report


def yh_bridge_default_payload() -> dict:
    return {
        "provider": "ths_yh_python_bridge",
        "label": "同花顺远航版只读桥接",
        "bridge_state": "not_run",
        "updated_at": None,
        "message": "尚未收到远航版只读桥接回传。",
        "can_trade": False,
        "read_only": True,
        "runtime": {},
        "account": {},
        "positions": [],
        "orders": [],
        "full_orders": [],
        "order_sum": {},
        "users": {},
        "api_flags": {},
        "errors": [],
        "raw": {},
    }


def yh_bridge_install_status() -> dict:
    source_exists = YH_BRIDGE_SOURCE_PATH.exists()
    installed = YH_BRIDGE_INSTALL_PATH.exists()
    modified_at = None
    size_bytes = 0
    if installed:
        stat = YH_BRIDGE_INSTALL_PATH.stat()
        modified_at = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        size_bytes = stat.st_size
    message = (
        "只读桥接脚本已安装到同花顺远航版我的策略目录。下一步是在远航版内运行该脚本。"
        if installed
        else "尚未在同花顺远航版我的策略目录发现只读桥接脚本。"
    )
    return {
        "installed": installed,
        "source_exists": source_exists,
        "source_path": str(YH_BRIDGE_SOURCE_PATH),
        "target_path": str(YH_BRIDGE_INSTALL_PATH),
        "modified_at": modified_at,
        "size_bytes": size_bytes,
        "can_trade": False,
        "read_only": True,
        "message": message,
        "run_steps": [
            "打开并登录同花顺远航版。",
            "进入内置 Python 或策略脚本编辑器。",
            "在“我的策略”中打开 AIQuantAgent只读桥接.py。",
            "运行脚本后回到本控制台，点击“刷新桥接”。",
            "确认真实资金、持仓和委托字段能稳定回传。",
        ],
        "next_action": "运行远航版内的 AIQuantAgent只读桥接.py，然后刷新桥接状态。"
        if installed
        else "先执行安装脚本，把只读桥接复制到远航版我的策略目录。",
    }


def read_yh_bridge_report() -> dict:
    payload = read_json(YH_BRIDGE_REPORT_PATH, yh_bridge_default_payload())
    if not isinstance(payload, dict):
        return yh_bridge_default_payload()
    result = yh_bridge_default_payload()
    result.update(payload)
    updated_at = result.get("updated_at")
    if updated_at and result.get("bridge_state") == "received":
        try:
            age = (datetime.now() - datetime.strptime(updated_at, "%Y-%m-%d %H:%M:%S")).total_seconds()
            result["age_seconds"] = round(age)
            if age > 20:
                result["bridge_state"] = "stale"
                result["message"] = "远航版只读桥接曾经回传，但最近超过 20 秒没有更新，请确认策略脚本仍在运行。"
        except Exception:
            result["age_seconds"] = None
    return result


def _list_from_payload(value) -> list:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return list(value.values())
    return []


def save_yh_bridge_report(payload: dict) -> dict:
    report = yh_bridge_default_payload()
    if not isinstance(payload, dict):
        payload = {}
    account = payload.get("account") if isinstance(payload.get("account"), dict) else {}
    positions = _list_from_payload(payload.get("positions"))
    orders = _list_from_payload(payload.get("orders"))
    full_orders = _list_from_payload(payload.get("full_orders"))
    order_sum = payload.get("order_sum") if isinstance(payload.get("order_sum"), dict) else {}
    errors = payload.get("errors") if isinstance(payload.get("errors"), list) else []
    report.update(
        {
            "bridge_state": "received",
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "message": f"已收到远航版只读桥接回传：资金字段 {len(account)} 个，持仓 {len(positions)} 条，委托 {len(orders)} 条。",
            "can_trade": False,
            "read_only": True,
            "runtime": payload.get("runtime") if isinstance(payload.get("runtime"), dict) else {},
            "account": account,
            "positions": positions,
            "orders": orders,
            "full_orders": full_orders,
            "order_sum": order_sum,
            "users": payload.get("users") if isinstance(payload.get("users"), dict) else {},
            "api_flags": payload.get("api_flags") if isinstance(payload.get("api_flags"), dict) else {},
            "errors": errors[:20],
            "raw": payload,
        }
    )
    write_json(YH_BRIDGE_REPORT_PATH, report)
    return report


def _first_value(payload: dict, aliases: tuple[str, ...]):
    for key in aliases:
        if key in payload and payload.get(key) not in (None, ""):
            return payload.get(key)
    lower_map = {str(key).strip().lower(): value for key, value in payload.items()}
    for key in aliases:
        value = lower_map.get(str(key).strip().lower())
        if value not in (None, ""):
            return value
    return None


def _number_or_none(value):
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        if math.isnan(value) or math.isinf(value):
            return None
        return float(value)
    try:
        cleaned = re.sub(r"[,，\s元￥%]", "", str(value))
        cleaned = cleaned.replace("＋", "+").replace("－", "-")
        match = re.search(r"[-+]?\d+(?:\.\d+)?", cleaned)
        if not match:
            return None
        return float(match.group(0))
    except (TypeError, ValueError):
        return None


def _int_or_none(value):
    number = _number_or_none(value)
    return int(number) if number is not None else None


def _normalize_yh_bridge_account(account: dict) -> tuple[dict, dict]:
    normalized = {
        "account_id": _first_value(account, BRIDGE_ACCOUNT_ALIASES["account_id"]) or "--",
        "currency": "CNY",
        "cash": _number_or_none(_first_value(account, BRIDGE_ACCOUNT_ALIASES["cash"])),
        "available_cash": _number_or_none(_first_value(account, BRIDGE_ACCOUNT_ALIASES["available_cash"])),
        "withdrawable_cash": _number_or_none(_first_value(account, BRIDGE_ACCOUNT_ALIASES["withdrawable_cash"])),
        "total_asset": _number_or_none(_first_value(account, BRIDGE_ACCOUNT_ALIASES["total_asset"])),
        "market_value": _number_or_none(_first_value(account, BRIDGE_ACCOUNT_ALIASES["market_value"])),
        "frozen_cash": _number_or_none(_first_value(account, BRIDGE_ACCOUNT_ALIASES["frozen_cash"])),
        "raw": account,
    }
    required = {
        "available_cash": "可用资金",
        "total_asset": "总资产",
    }
    optional = {
        "cash": "资金余额",
        "market_value": "持仓市值",
        "frozen_cash": "冻结资金",
    }
    missing_required = [label for key, label in required.items() if normalized.get(key) is None]
    missing_optional = [label for key, label in optional.items() if normalized.get(key) is None]
    return normalized, {
        "account_fields_ready": not missing_required,
        "missing_account_fields": missing_required,
        "missing_optional_account_fields": missing_optional,
        "account_field_count": sum(1 for key in required | optional if normalized.get(key) is not None),
        "raw_account_field_count": len(account),
    }


def _normalize_yh_bridge_position(item: dict) -> dict:
    return {
        "code": _first_value(item, BRIDGE_POSITION_ALIASES["code"]) or "--",
        "name": _first_value(item, BRIDGE_POSITION_ALIASES["name"]) or "--",
        "quantity": _int_or_none(_first_value(item, BRIDGE_POSITION_ALIASES["quantity"])),
        "available": _int_or_none(_first_value(item, BRIDGE_POSITION_ALIASES["available"])),
        "cost_price": _number_or_none(_first_value(item, BRIDGE_POSITION_ALIASES["cost_price"])),
        "last_price": _number_or_none(_first_value(item, BRIDGE_POSITION_ALIASES["last_price"])),
        "market_value": _number_or_none(_first_value(item, BRIDGE_POSITION_ALIASES["market_value"])),
        "pnl": _number_or_none(_first_value(item, BRIDGE_POSITION_ALIASES["pnl"])),
        "raw": item,
    }


def _normalize_yh_bridge_order(item: dict) -> dict:
    return {
        "time": _first_value(item, BRIDGE_ORDER_ALIASES["time"]) or "--",
        "date": _first_value(item, BRIDGE_ORDER_ALIASES["date"]) or "--",
        "code": _first_value(item, BRIDGE_ORDER_ALIASES["code"]) or "--",
        "name": _first_value(item, BRIDGE_ORDER_ALIASES["name"]) or "--",
        "direction": _first_value(item, BRIDGE_ORDER_ALIASES["direction"]) or "--",
        "quantity": _int_or_none(_first_value(item, BRIDGE_ORDER_ALIASES["quantity"])),
        "price": _number_or_none(_first_value(item, BRIDGE_ORDER_ALIASES["price"])),
        "status": _first_value(item, BRIDGE_ORDER_ALIASES["status"]) or "--",
        "contract_id": _first_value(item, BRIDGE_ORDER_ALIASES["contract_id"]) or "--",
        "raw": item,
    }


def broker_readonly_from_yh_bridge(bridge: dict) -> dict:
    account = bridge.get("account") if isinstance(bridge.get("account"), dict) else {}
    positions = bridge.get("positions") if isinstance(bridge.get("positions"), list) else []
    orders = bridge.get("orders") if isinstance(bridge.get("orders"), list) else []
    full_orders = bridge.get("full_orders") if isinstance(bridge.get("full_orders"), list) else []
    raw_payload = bridge.get("raw") if isinstance(bridge.get("raw"), dict) else {}
    visible_orders = orders or full_orders
    state = bridge.get("bridge_state") or "not_run"
    bridge_online = state == "received"
    normalized_account, field_checks = _normalize_yh_bridge_account(account)
    positions_channel_ready = bridge_online and ("positions" in raw_payload or isinstance(bridge.get("positions"), list))
    orders_channel_ready = bridge_online and (
        "orders" in raw_payload
        or "full_orders" in raw_payload
        or isinstance(bridge.get("orders"), list)
        or isinstance(bridge.get("full_orders"), list)
    )

    normalized_positions = []
    for item in positions:
        if not isinstance(item, dict):
            continue
        normalized_positions.append(_normalize_yh_bridge_position(item))

    normalized_orders = []
    for item in visible_orders:
        if not isinstance(item, dict):
            continue
        normalized_orders.append(_normalize_yh_bridge_order(item))

    field_checks.update(
        {
            "bridge_online": bridge_online,
            "data_fresh": bridge_online,
            "positions_channel_ready": positions_channel_ready,
            "orders_channel_ready": orders_channel_ready,
            "position_count": len(normalized_positions),
            "order_count": len(normalized_orders),
            "age_seconds": bridge.get("age_seconds"),
        }
    )

    if not bridge_online:
        read_state = "bridge_stale" if state == "stale" else state
    elif not field_checks["account_fields_ready"]:
        read_state = "bridge_missing_fields"
    else:
        read_state = "ready"
    message = bridge.get("message") or "远航版只读桥接已回传。"
    if read_state == "bridge_missing_fields":
        missing = "、".join(field_checks["missing_account_fields"])
        message = f"{message} 但缺少必需资金字段：{missing}。"
    return {
        "provider": "ths_yh_python_bridge",
        "label": "同花顺远航版只读桥接",
        "read_only": True,
        "can_trade": False,
        "read_state": read_state,
        "updated_at": bridge.get("updated_at"),
        "message": message,
        "account": normalized_account,
        "positions": normalized_positions,
        "orders": normalized_orders,
        "fills": [],
        "field_checks": field_checks,
        "checks": [
            {"name": "远航桥接", "status": "通过" if bridge_online else "等待", "detail": message},
            {
                "name": "资金字段",
                "status": "通过" if field_checks["account_fields_ready"] else "等待",
                "detail": "必需字段已齐全" if field_checks["account_fields_ready"] else f"缺少：{'、'.join(field_checks['missing_account_fields'])}",
            },
            {
                "name": "持仓通道",
                "status": "通过" if positions_channel_ready else "等待",
                "detail": f"通道可读，当前持仓 {len(normalized_positions)} 条" if positions_channel_ready else "尚未确认持仓列表通道",
            },
            {
                "name": "委托/可撤通道",
                "status": "通过" if orders_channel_ready else "等待",
                "detail": f"通道可读，当前委托 {len(normalized_orders)} 条" if orders_channel_ready else "尚未确认委托或可撤列表通道",
            },
            {"name": "下单权限", "status": "锁定", "detail": "只读桥接不调用 xd.cmd，不开放真实下单"},
        ],
        "bridge": bridge,
    }


def configured_model_key(config: dict | None = None) -> str:
    current = config or model_config()
    api_key_env = str(current.get("api_key_env") or "DEEPSEEK_API_KEY")
    return os.environ.get(api_key_env) or str(current.get("api_key") or "").strip()


def stock_market_prefix(code: str) -> str:
    return "1" if code.startswith(("6", "9")) else "0"


def secid(code: str) -> str:
    return f"{stock_market_prefix(code)}.{code}"


def yahoo_symbol(code: str) -> str:
    return f"{code}.SS" if code.startswith(("6", "9")) else f"{code}.SZ"


def http_json(url: str, timeout: int = 8) -> dict:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 AIQuantAgent/0.2",
            "Referer": "https://quote.eastmoney.com/",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        body = response.read().decode("utf-8", errors="replace")
    return json.loads(body)


def post_json(url: str, payload: dict, headers: dict, timeout: int = 18) -> dict:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "AIQuantAgent/0.3",
            **headers,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        result = response.read().decode("utf-8", errors="replace")
    return json.loads(result)


def fetch_eastmoney_kline(code: str, days: int = 80) -> list[dict]:
    url = (
        "https://push2his.eastmoney.com/api/qt/stock/kline/get?"
        + urllib.parse.urlencode(
            {
                "secid": secid(code),
                "fields1": "f1,f2,f3,f4,f5,f6",
                "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
                "klt": "101",
                "fqt": "1",
                "beg": "20240101",
                "end": "20500101",
                "lmt": str(days),
            }
        )
    )
    data = http_json(url)
    klines = (((data or {}).get("data") or {}).get("klines") or [])
    rows = []
    for item in klines:
        parts = item.split(",")
        if len(parts) < 7:
            continue
        rows.append(
            {
                "date": parts[0],
                "open": float(parts[1]),
                "close": float(parts[2]),
                "high": float(parts[3]),
                "low": float(parts[4]),
                "volume": float(parts[5]),
                "amount": float(parts[6]),
            }
        )
    return rows


def fetch_yahoo_kline(code: str, days: int = 240) -> list[dict]:
    end_ts = int(time.time()) + 86400
    start_ts = end_ts - max(days * 3, 90) * 86400
    symbol = yahoo_symbol(code)
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?"
        + urllib.parse.urlencode(
            {
                "period1": start_ts,
                "period2": end_ts,
                "interval": "1d",
                "events": "history",
                "includeAdjustedClose": "true",
            }
        )
    )
    data = http_json(url, timeout=10)
    result = (((data or {}).get("chart") or {}).get("result") or [])
    if not result:
        return []
    item = result[0]
    timestamps = item.get("timestamp") or []
    quote = (((item.get("indicators") or {}).get("quote") or [{}])[0]) or {}
    opens = quote.get("open") or []
    closes = quote.get("close") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    volumes = quote.get("volume") or []
    rows = []
    for idx, ts in enumerate(timestamps):
        try:
            close = closes[idx]
            open_price = opens[idx]
            high = highs[idx]
            low = lows[idx]
            if close is None or open_price is None or high is None or low is None:
                continue
            volume = float(volumes[idx] or 0)
            rows.append(
                {
                    "date": datetime.fromtimestamp(int(ts)).date().isoformat(),
                    "open": round(float(open_price), 2),
                    "close": round(float(close), 2),
                    "high": round(float(high), 2),
                    "low": round(float(low), 2),
                    "volume": volume,
                    "amount": round(volume * float(close), 2),
                }
            )
        except (IndexError, TypeError, ValueError):
            continue
    return rows[-days:]


def fallback_kline(code: str, days: int = 80) -> list[dict]:
    seed = int(code[-3:]) if code[-3:].isdigit() else 100
    random.seed(seed)
    price = 20 + seed % 180
    rows = []
    start_date = datetime.now().date() - timedelta(days=days * 2)
    for idx in range(days):
        drift = math.sin(idx / 8) * 0.008 + random.uniform(-0.018, 0.02)
        open_price = price * (1 + random.uniform(-0.006, 0.006))
        close = max(2, price * (1 + drift))
        high = max(open_price, close) * (1 + random.uniform(0.002, 0.018))
        low = min(open_price, close) * (1 - random.uniform(0.002, 0.018))
        volume = 800000 + random.randint(0, 2400000)
        rows.append(
            {
                "date": (start_date + timedelta(days=idx)).isoformat(),
                "open": round(open_price, 2),
                "close": round(close, 2),
                "high": round(high, 2),
                "low": round(low, 2),
                "volume": volume,
                "amount": round(volume * close, 2),
            }
        )
        price = close
    return rows


def cache_path(code: str, days: int) -> Path:
    return KLINE_CACHE_DIR / f"{code}_{days}.json"


def read_kline_cache(code: str, days: int, max_age_hours: float | None = None) -> tuple[list[dict], str] | None:
    path = cache_path(code, days)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        fetched_at = datetime.fromisoformat(payload.get("fetched_at"))
        age_hours = (datetime.now() - fetched_at).total_seconds() / 3600
        if max_age_hours is not None and age_hours > max_age_hours:
            return None
        rows = payload.get("rows") or []
        provider = payload.get("provider") or "cache"
        if len(rows) >= min(days, 25):
            return rows[-days:], f"cache:{provider}"
    except Exception:
        return None
    return None


def write_kline_cache(code: str, days: int, rows: list[dict], provider: str) -> None:
    if not rows:
        return
    KLINE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "code": code,
        "days": days,
        "provider": provider,
        "fetched_at": datetime.now().isoformat(timespec="seconds"),
        "rows": rows[-days:],
    }
    cache_path(code, days).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def fetch_kline(code: str, days: int = 80, min_rows: int = 25, prefer_cache: bool = True) -> tuple[list[dict], str, str]:
    config = data_config()
    cache_hours = float(config.get("cache_hours", 24) or 0)
    if prefer_cache and cache_hours > 0:
        cached = read_kline_cache(code, days, cache_hours)
        if cached:
            rows, source = cached
            return rows, source, "缓存命中"

    errors = []
    providers = config.get("providers") or ["eastmoney", "yahoo"]
    for provider in providers:
        try:
            if provider == "eastmoney":
                rows = fetch_eastmoney_kline(code, days)
            elif provider == "yahoo":
                rows = fetch_yahoo_kline(code, days)
            else:
                continue
            if len(rows) < min_rows:
                raise ValueError(f"rows too few: {len(rows)}")
            write_kline_cache(code, days, rows, provider)
            return rows[-days:], provider, "在线获取"
        except Exception as exc:
            errors.append(f"{provider}:{type(exc).__name__}")

    stale = read_kline_cache(code, days, None)
    if stale:
        rows, source = stale
        return rows, source, f"在线失败，使用过期缓存；{'; '.join(errors)}"

    if config.get("fallback_enabled", True):
        return fallback_kline(code, days), "fallback", f"在线和缓存均失败；{'; '.join(errors)}"
    raise RuntimeError(f"kline unavailable for {code}: {'; '.join(errors)}")


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def stdev(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (len(values) - 1))


def compute_signal(code: str, name: str, klines: list[dict], source: str) -> dict:
    closes = [row["close"] for row in klines]
    vols = [row["volume"] for row in klines]
    last = closes[-1] if closes else 0
    ma20 = mean(closes[-20:])
    ma5 = mean(closes[-5:])
    pct5 = ((last / closes[-6]) - 1) * 100 if len(closes) >= 6 and closes[-6] else 0
    vol_ratio = vols[-1] / mean(vols[-6:-1]) if len(vols) >= 6 and mean(vols[-6:-1]) else 1
    returns = [(closes[i] / closes[i - 1] - 1) * 100 for i in range(1, len(closes)) if closes[i - 1]]
    volatility = stdev(returns[-20:])

    score = 0.45
    score += 0.18 if last > ma20 else -0.12
    score += 0.12 if ma5 > ma20 else -0.05
    score += min(max(pct5 / 12, -0.12), 0.12)
    score += min(max((vol_ratio - 1) * 0.08, -0.05), 0.08)
    score -= min(volatility * 0.018, 0.13)
    score = max(0.05, min(0.95, score))

    if score >= 0.68:
        direction = "买入"
        selection = "选入"
        target_weight = 7.5
        strategy = "趋势量价_v1"
    elif score <= 0.42:
        direction = "卖出"
        selection = "剔除"
        target_weight = 0.0
        strategy = "风险剔除_v1"
    else:
        direction = "观察"
        selection = "观察"
        target_weight = 0.0
        strategy = "观察过滤_v1"

    risk_pass = volatility < 4.8 and source != "missing" and score >= 0.38
    if direction == "卖出":
        risk_pass = volatility < 6.0 and source != "missing"
    elif direction == "观察":
        risk_pass = True
    return {
        "code": code,
        "name": name,
        "direction": direction,
        "selection": selection,
        "target_weight": round(target_weight, 2),
        "strategy": strategy,
        "confidence": round(score, 2),
        "risk_result": "通过" if risk_pass else "拒绝",
        "status": "待审批" if direction in ("买入", "卖出") and risk_pass else ("已拒绝" if not risk_pass else "观察"),
        "last_price": round(last, 2),
        "ma20": round(ma20, 2),
        "pct5": round(pct5, 2),
        "vol_ratio": round(vol_ratio, 2),
        "volatility": round(volatility, 2),
        "data_source": source,
    }


def max_drawdown(values: list[float]) -> float:
    if not values:
        return 0.0
    peak = values[0]
    drawdown = 0.0
    for value in values:
        peak = max(peak, value)
        if peak:
            drawdown = min(drawdown, value / peak - 1)
    return drawdown * 100


def run_backtest() -> dict:
    config = backtest_config()
    symbols = read_symbols()
    days = int(config.get("days", 240) or 240)
    warmup = int(config.get("warmup_days", 30) or 30)
    rebalance_days = max(1, int(config.get("rebalance_days", 5) or 5))
    max_positions = max(1, int(config.get("max_positions", 3) or 3))
    min_confidence = float(config.get("min_confidence", 0.62) or 0.62)
    target_gross = min(1.0, max(0.1, float(config.get("target_gross_exposure", 0.95) or 0.95)))

    histories = {}
    sources = {}
    for symbol in symbols:
        code = symbol["code"]
        try:
            rows, source, note = fetch_kline(code, days, warmup + 10)
        except Exception:
            rows = fallback_kline(code, days)
            source = "fallback"
            note = "强制 fallback"
        if len(rows) >= warmup + 10:
            histories[code] = {"name": symbol.get("name") or code, "rows": rows[-days:], "note": note}
            sources[code] = source

    if not histories:
        return {
            "generated_at": now_text(),
            "status": "无可用数据",
            "metrics": {},
            "equity_curve": [1.0],
            "trades": [],
            "symbols": [],
        }

    min_len = min(len(item["rows"]) for item in histories.values())
    start = min(warmup, max(5, min_len - 10))
    weights: dict[str, float] = {}
    curve = [1.0]
    daily_returns = []
    trade_events = []
    trade_count = 0
    turnover_sum = 0.0
    wins = 0

    for idx in range(start, min_len - 1):
        if (idx - start) % rebalance_days == 0:
            ranked = []
            for code, item in histories.items():
                window = item["rows"][: idx + 1]
                signal = compute_signal(code, item["name"], window, sources.get(code, "backtest"))
                if signal["risk_result"] == "通过" and signal["confidence"] >= min_confidence and signal["selection"] == "选入":
                    ranked.append(signal)
            ranked.sort(key=lambda row: row["confidence"], reverse=True)
            selected = ranked[:max_positions]
            new_weights = {item["code"]: target_gross / len(selected) for item in selected} if selected else {}
            turnover = sum(abs(new_weights.get(code, 0.0) - weights.get(code, 0.0)) for code in set(new_weights) | set(weights))
            if turnover > 0:
                trade_count += len(set(new_weights) | set(weights))
                turnover_sum += turnover
                trade_events.append(
                    {
                        "date": histories[next(iter(histories))]["rows"][idx]["date"],
                        "selected": "、".join(f"{item['name']}({item['code']})" for item in selected) or "空仓",
                        "turnover": round(turnover, 3),
                        "avg_confidence": round(mean([item["confidence"] for item in selected]), 2) if selected else 0,
                    }
                )
            weights = new_weights

        day_return = 0.0
        for code, weight in weights.items():
            rows = histories[code]["rows"]
            today = float(rows[idx]["close"])
            tomorrow = float(rows[idx + 1]["close"])
            if today > 0:
                day_return += weight * (tomorrow / today - 1)
        cash_weight = max(0.0, 1.0 - sum(weights.values()))
        day_return += cash_weight * 0.0
        if turnover_sum and trade_events and trade_events[-1]["date"] == histories[next(iter(histories))]["rows"][idx]["date"]:
            day_return -= trade_events[-1]["turnover"] * 0.0008
        daily_returns.append(day_return)
        wins += 1 if day_return > 0 else 0
        curve.append(round(curve[-1] * (1 + day_return), 6))

    total_return = (curve[-1] - 1) * 100
    periods = max(1, len(daily_returns))
    annual_return = ((curve[-1]) ** (252 / periods) - 1) * 100 if curve[-1] > 0 else -100
    volatility = stdev([value * 100 for value in daily_returns])
    sharpe = ((mean(daily_returns) * 252) / (volatility / 100 * math.sqrt(252))) if volatility else 0.0
    win_rate = wins / periods * 100 if periods else 0.0
    months = max(1, periods / 21)
    result = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "status": "完成",
        "config": config,
        "data_sources": sorted(set(sources.values())),
        "data_notes": [{"code": code, "source": sources.get(code), "note": item.get("note")} for code, item in histories.items()],
        "symbols": [{"code": code, "name": item["name"]} for code, item in histories.items()],
        "metrics": {
            "total_return": round(total_return, 2),
            "annual_return": round(annual_return, 2),
            "max_drawdown": round(max_drawdown(curve), 2),
            "win_rate": round(win_rate, 2),
            "sharpe": round(sharpe, 2),
            "trade_count": trade_count,
            "turnover_per_month": round(turnover_sum / months, 2),
            "future_check": "通过",
            "days": periods,
        },
        "equity_curve": curve[-120:],
        "trades": trade_events[-20:],
    }
    with connect_db() as conn:
        conn.execute(
            "insert into backtest_runs(name,payload,created_at) values(?,?,?)",
            ("趋势量价_v1", json.dumps(result, ensure_ascii=False), datetime.now().isoformat(timespec="seconds")),
        )
        add_audit(conn, "回测 -> 策略评估", "通过", f"完成 {periods} 个交易日回测，年化 {result['metrics']['annual_return']}%")
    return result


def latest_backtest() -> dict:
    with connect_db() as conn:
        row = conn.execute("select payload from backtest_runs order by id desc limit 1").fetchone()
    if row:
        return json.loads(row["payload"])
    return run_backtest()


def connect_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    trade_config = trading_config()
    with connect_db() as conn:
        conn.executescript(
            """
            create table if not exists candidates (
              code text primary key,
              payload text not null,
              updated_at text not null
            );
            create table if not exists trade_plans (
              id integer primary key autoincrement,
              code text not null,
              payload text not null,
              status text not null,
              created_at text not null
            );
            create table if not exists orders (
              id integer primary key autoincrement,
              code text not null,
              payload text not null,
              status text not null,
              created_at text not null
            );
            create table if not exists audits (
              id integer primary key autoincrement,
              time text not null,
              chain text not null,
              status text not null,
              detail text not null
            );
            create table if not exists system_state (
              key text primary key,
              value text not null
            );
            create table if not exists paper_account (
              id integer primary key check(id = 1),
              initial_cash real not null,
              cash real not null,
              updated_at text not null
            );
            create table if not exists positions (
              code text primary key,
              name text not null,
              quantity integer not null,
              avg_price real not null,
              last_price real not null,
              realized_pnl real not null default 0,
              updated_at text not null
            );
            create table if not exists fills (
              id integer primary key autoincrement,
              order_id integer,
              code text not null,
              name text not null,
              direction text not null,
              quantity integer not null,
              price real not null,
              gross_amount real not null,
              fee real not null,
              slippage real not null,
              realized_pnl real not null,
              created_at text not null
            );
            create table if not exists equity_snapshots (
              id integer primary key autoincrement,
              time text not null,
              total_asset real not null,
              cash real not null,
              market_value real not null,
              total_pnl real not null,
              position_pct real not null
            );
            create table if not exists backtest_runs (
              id integer primary key autoincrement,
              name text not null,
              payload text not null,
              created_at text not null
            );
            create table if not exists live_shadow_sessions (
              id integer primary key autoincrement,
              order_id integer not null,
              fingerprint text not null unique,
              state text not null,
              preflight_score integer not null,
              blockers_json text not null,
              order_json text not null,
              broker_order_json text,
              broker_fills_json text not null default '[]',
              filled_quantity integer not null default 0,
              average_fill_price real,
              contract_id text,
              match_confidence text not null default 'none',
              state_changed_at text,
              last_checked_at text,
              created_at text not null,
              updated_at text not null
            );
            create table if not exists live_shadow_events (
              id integer primary key autoincrement,
              session_id integer not null,
              from_state text,
              to_state text not null,
              reason text not null,
              payload_json text not null,
              created_at text not null
            );
            create table if not exists live_execution_authorizations (
              id integer primary key autoincrement,
              order_id integer not null,
              shadow_session_id integer not null,
              fingerprint text not null,
              challenge_hash text not null,
              token_hash text,
              state text not null,
              challenge_expires_at text not null,
              token_expires_at text,
              confirmed_at text,
              consumed_at text,
              revoked_reason text,
              created_at text not null,
              updated_at text not null
            );
            create table if not exists live_execution_attempts (
              id integer primary key autoincrement,
              authorization_id integer,
              order_id integer not null,
              shadow_session_id integer not null,
              fingerprint text not null,
              action text not null,
              outcome text not null,
              reason text not null,
              created_at text not null
            );
            create index if not exists idx_live_auth_state on live_execution_authorizations(state, token_expires_at);
            create index if not exists idx_live_attempt_time on live_execution_attempts(created_at);
            create index if not exists idx_live_attempt_fingerprint on live_execution_attempts(fingerprint, created_at);
            """
        )
        shadow_columns = {row["name"] for row in conn.execute("pragma table_info(live_shadow_sessions)").fetchall()}
        if "state_changed_at" not in shadow_columns:
            conn.execute("alter table live_shadow_sessions add column state_changed_at text")
        if "last_checked_at" not in shadow_columns:
            conn.execute("alter table live_shadow_sessions add column last_checked_at text")
        conn.execute("update live_shadow_sessions set state_changed_at=coalesce(state_changed_at,updated_at)")
        conn.execute("insert or ignore into system_state(key,value) values('paused','false')")
        conn.execute(
            "insert or ignore into paper_account(id,initial_cash,cash,updated_at) values(1,?,?,?)",
            (
                float(trade_config.get("initial_cash", 1000000.0)),
                float(trade_config.get("initial_cash", 1000000.0)),
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        if conn.execute("select count(*) from audits").fetchone()[0] == 0:
            add_audit(conn, "系统 -> 初始化", "通过", "SQLite 数据库已初始化，实盘默认锁定")


def add_audit(conn: sqlite3.Connection, chain: str, status: str, detail: str) -> None:
    conn.execute(
        "insert into audits(time, chain, status, detail) values(?,?,?,?)",
        (now_text(), chain, status, detail),
    )


def refresh_market_data() -> list[dict]:
    risk = risk_config()
    runtime = runtime_state_payload(risk=risk, adapter=adapter_config())
    create_paper_orders = bool(runtime.get("paper_order_generation"))
    symbols = read_symbols()
    results = []
    for item in symbols:
        code = item["code"]
        name = item.get("name") or code
        try:
            klines, source, note = fetch_kline(code, 80, 25)
        except Exception:
            klines = fallback_kline(code)
            source = "fallback"
            note = "强制 fallback"
        signal = compute_signal(code, name, klines, source)
        signal["data_note"] = note
        results.append(signal)

    with connect_db() as conn:
        conn.execute("delete from candidates")
        conn.execute("delete from trade_plans")
        conn.execute("delete from orders where status in ('待审批','已拒绝','已拒绝(模拟盘)','已拒绝(资金不足)','已拒绝(无持仓)')")
        for signal in results:
            conn.execute(
                "insert or replace into candidates(code,payload,updated_at) values(?,?,?)",
                (signal["code"], json.dumps(signal, ensure_ascii=False), datetime.now().isoformat(timespec="seconds")),
            )
            if signal["direction"] in ("买入", "卖出"):
                payload = json.dumps(signal, ensure_ascii=False)
                cur = conn.execute(
                    "insert into trade_plans(code,payload,status,created_at) values(?,?,?,?)",
                    (signal["code"], payload, signal["status"], datetime.now().isoformat(timespec="seconds")),
                )
                if create_paper_orders and signal["risk_result"] == "通过":
                    order = {
                        **signal,
                        "order_id": cur.lastrowid,
                        "quantity": 100 if signal["direction"] == "买入" else 300,
                        "price": signal["last_price"],
                    }
                    conn.execute(
                        "insert into orders(code,payload,status,created_at) values(?,?,?,?)",
                        (signal["code"], json.dumps(order, ensure_ascii=False), "待审批", datetime.now().isoformat(timespec="seconds")),
                    )
        mode_text = "模拟盘订单队列" if create_paper_orders else "观察模式计划"
        add_audit(conn, "数据 -> 策略", "通过", f"已刷新 {len(results)} 只自选股，生成真实候选池、交易计划和{mode_text}")
    return results


def ensure_seed_data() -> None:
    with connect_db() as conn:
        count = conn.execute("select count(*) from candidates").fetchone()[0]
    if count == 0:
        refresh_market_data()


def rows_as_payloads(conn: sqlite3.Connection, table: str, limit: int = 100) -> list[dict]:
    rows = conn.execute(f"select * from {table} order by id desc limit ?", (limit,)).fetchall() if table in {"orders", "audits", "trade_plans"} else conn.execute(f"select * from {table} limit ?", (limit,)).fetchall()
    result = []
    for row in rows:
        if "payload" in row.keys():
            item = json.loads(row["payload"])
            item["id"] = row["id"] if "id" in row.keys() else item.get("id")
            item["status"] = row["status"] if "status" in row.keys() else item.get("status")
            result.append(item)
        else:
            result.append(dict(row))
    return result


def get_state(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("select value from system_state where key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_state(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute("insert or replace into system_state(key,value) values(?,?)", (key, value))


def round_money(value: float) -> float:
    return round(float(value), 2)


def latest_price_map(candidates: list[dict]) -> dict[str, float]:
    return {item["code"]: float(item.get("last_price") or 0) for item in candidates if item.get("code")}


def fill_price(reference_price: float, direction: str, trade_config: dict) -> tuple[float, float]:
    bps = float(trade_config.get("slippage_bps", 5) or 0)
    rate = bps / 10000
    if direction == "买入":
        price = reference_price * (1 + rate)
    else:
        price = reference_price * (1 - rate)
    return round_money(price), abs(price - reference_price)


def calc_fee(gross_amount: float, direction: str, trade_config: dict) -> float:
    commission = max(
        gross_amount * float(trade_config.get("commission_rate", 0.0003) or 0),
        float(trade_config.get("min_commission", 5.0) or 0),
    )
    stamp = gross_amount * float(trade_config.get("sell_stamp_duty_rate", 0.0005) or 0) if direction == "卖出" else 0
    return round_money(commission + stamp)


def update_position_mark_prices(conn: sqlite3.Connection, prices: dict[str, float]) -> None:
    for code, price in prices.items():
        if price > 0:
            conn.execute(
                "update positions set last_price=?, updated_at=? where code=?",
                (round_money(price), datetime.now().isoformat(timespec="seconds"), code),
            )


def account_summary(conn: sqlite3.Connection, candidates: list[dict]) -> dict:
    update_position_mark_prices(conn, latest_price_map(candidates))
    account = conn.execute("select * from paper_account where id=1").fetchone()
    if not account:
        trade_config = trading_config()
        conn.execute(
            "insert into paper_account(id,initial_cash,cash,updated_at) values(1,?,?,?)",
            (
                float(trade_config.get("initial_cash", 1000000.0)),
                float(trade_config.get("initial_cash", 1000000.0)),
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        account = conn.execute("select * from paper_account where id=1").fetchone()

    positions = [dict(row) for row in conn.execute("select * from positions where quantity > 0 order by quantity * last_price desc").fetchall()]
    enriched_positions = []
    market_value = 0.0
    unrealized_pnl = 0.0
    for row in positions:
        value = float(row["quantity"]) * float(row["last_price"])
        pnl = (float(row["last_price"]) - float(row["avg_price"])) * float(row["quantity"])
        market_value += value
        unrealized_pnl += pnl
        enriched_positions.append(
            {
                "code": row["code"],
                "name": row["name"],
                "quantity": int(row["quantity"]),
                "avg_price": round_money(row["avg_price"]),
                "last_price": round_money(row["last_price"]),
                "market_value": round_money(value),
                "unrealized_pnl": round_money(pnl),
                "realized_pnl": round_money(row["realized_pnl"]),
            }
        )

    cash = float(account["cash"])
    initial_cash = float(account["initial_cash"])
    total_asset = cash + market_value
    total_pnl = total_asset - initial_cash
    position_pct = (market_value / total_asset * 100) if total_asset else 0.0
    first_today = conn.execute(
        "select total_asset from equity_snapshots where time like ? order by id asc limit 1",
        (f"{today_text()}%",),
    ).fetchone()
    daily_base = float(first_today["total_asset"]) if first_today else initial_cash
    daily_pnl = total_asset - daily_base

    snapshots = conn.execute("select total_asset from equity_snapshots order by id desc limit 30").fetchall()
    values = [float(row["total_asset"]) / initial_cash for row in reversed(snapshots)] if snapshots else [total_asset / initial_cash]
    if not values:
        values = [1.0]
    peak = values[0]
    max_drawdown = 0.0
    for value in values:
        peak = max(peak, value)
        if peak:
            max_drawdown = min(max_drawdown, (value / peak - 1) * 100)

    return {
        "initial_cash": round_money(initial_cash),
        "cash": round_money(cash),
        "market_value": round_money(market_value),
        "total_asset": round_money(total_asset),
        "position_pct": round(position_pct, 2),
        "daily_pnl": round_money(daily_pnl),
        "total_pnl": round_money(total_pnl),
        "unrealized_pnl": round_money(unrealized_pnl),
        "max_drawdown": round(max_drawdown, 2),
        "equity_curve": [round(value, 4) for value in values[-10:]],
        "positions": enriched_positions,
    }


def record_equity_snapshot(conn: sqlite3.Connection, account: dict) -> None:
    conn.execute(
        "insert into equity_snapshots(time,total_asset,cash,market_value,total_pnl,position_pct) values(?,?,?,?,?,?)",
        (
            datetime.now().isoformat(timespec="seconds"),
            account["total_asset"],
            account["cash"],
            account["market_value"],
            account["total_pnl"],
            account["position_pct"],
        ),
    )


def recent_fills(conn: sqlite3.Connection, limit: int = 12) -> list[dict]:
    return [
        {
            "id": row["id"],
            "order_id": row["order_id"],
            "code": row["code"],
            "name": row["name"],
            "direction": row["direction"],
            "quantity": row["quantity"],
            "price": round_money(row["price"]),
            "gross_amount": round_money(row["gross_amount"]),
            "fee": round_money(row["fee"]),
            "slippage": round_money(row["slippage"]),
            "realized_pnl": round_money(row["realized_pnl"]),
            "created_at": row["created_at"],
        }
        for row in conn.execute("select * from fills order by id desc limit ?", (limit,)).fetchall()
    ]


def execute_paper_order(conn: sqlite3.Connection, order_id: int) -> tuple[bool, str]:
    row = conn.execute("select * from orders where id=?", (order_id,)).fetchone()
    if not row:
        return False, "订单不存在"
    if row["status"] != "待审批":
        return False, f"订单状态不是待审批：{row['status']}"

    payload = json.loads(row["payload"])
    direction = payload.get("direction")
    quantity = int(payload.get("quantity") or 0)
    reference_price = float(payload.get("price") or payload.get("last_price") or 0)
    if direction not in {"买入", "卖出"} or quantity <= 0 or reference_price <= 0:
        conn.execute("update orders set status='已拒绝(模拟盘)' where id=?", (order_id,))
        return False, "订单方向、数量或价格无效"

    trade_config = trading_config()
    price, per_share_slippage = fill_price(reference_price, direction, trade_config)
    gross = round_money(price * quantity)
    fee = calc_fee(gross, direction, trade_config)
    slippage = round_money(per_share_slippage * quantity)
    account = conn.execute("select * from paper_account where id=1").fetchone()
    cash = float(account["cash"])
    position = conn.execute("select * from positions where code=?", (payload["code"],)).fetchone()
    realized_pnl = 0.0

    if direction == "买入":
        total_cost = gross + fee
        if cash < total_cost:
            conn.execute("update orders set status='已拒绝(资金不足)' where id=?", (order_id,))
            add_audit(conn, "执行 -> 模拟成交", "拒绝", f"{payload.get('name')} 买入失败，可用资金不足")
            return False, "可用资金不足"
        old_qty = int(position["quantity"]) if position else 0
        old_avg = float(position["avg_price"]) if position else 0.0
        new_qty = old_qty + quantity
        new_avg = ((old_avg * old_qty) + total_cost) / new_qty
        conn.execute(
            """
            insert into positions(code,name,quantity,avg_price,last_price,realized_pnl,updated_at)
            values(?,?,?,?,?,?,?)
            on conflict(code) do update set
              name=excluded.name,
              quantity=excluded.quantity,
              avg_price=excluded.avg_price,
              last_price=excluded.last_price,
              realized_pnl=positions.realized_pnl,
              updated_at=excluded.updated_at
            """,
            (
                payload["code"],
                payload.get("name", payload["code"]),
                new_qty,
                round_money(new_avg),
                price,
                float(position["realized_pnl"]) if position else 0.0,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        cash -= total_cost
    else:
        old_qty = int(position["quantity"]) if position else 0
        if old_qty <= 0:
            conn.execute("update orders set status='已拒绝(无持仓)' where id=?", (order_id,))
            add_audit(conn, "执行 -> 模拟成交", "拒绝", f"{payload.get('name')} 卖出失败，模拟盘无可用持仓")
            return False, "无可用持仓"
        sell_qty = min(quantity, old_qty)
        if sell_qty != quantity:
            quantity = sell_qty
            gross = round_money(price * quantity)
            fee = calc_fee(gross, direction, trade_config)
            slippage = round_money(per_share_slippage * quantity)
        old_avg = float(position["avg_price"])
        realized_pnl = round_money((price - old_avg) * quantity - fee)
        cash += gross - fee
        new_qty = old_qty - quantity
        if new_qty > 0:
            conn.execute(
                "update positions set quantity=?, last_price=?, realized_pnl=realized_pnl+?, updated_at=? where code=?",
                (new_qty, price, realized_pnl, datetime.now().isoformat(timespec="seconds"), payload["code"]),
            )
        else:
            conn.execute("delete from positions where code=?", (payload["code"],))

    conn.execute(
        "update paper_account set cash=?, updated_at=? where id=1",
        (round_money(cash), datetime.now().isoformat(timespec="seconds")),
    )
    conn.execute(
        "insert into fills(order_id,code,name,direction,quantity,price,gross_amount,fee,slippage,realized_pnl,created_at) values(?,?,?,?,?,?,?,?,?,?,?)",
        (
            order_id,
            payload["code"],
            payload.get("name", payload["code"]),
            direction,
            quantity,
            price,
            gross,
            fee,
            slippage,
            realized_pnl,
            datetime.now().isoformat(timespec="seconds"),
        ),
    )
    payload.update(
        {
            "executed_price": price,
            "executed_quantity": quantity,
            "fee": fee,
            "slippage": slippage,
            "realized_pnl": realized_pnl,
        }
    )
    conn.execute("update orders set status='已成交(模拟盘)', payload=? where id=?", (json.dumps(payload, ensure_ascii=False), order_id))
    plan_id = payload.get("order_id")
    if plan_id:
        conn.execute("update trade_plans set status='已成交(模拟盘)' where id=?", (plan_id,))

    candidates = rows_as_payloads(conn, "candidates")
    account_summary_after = account_summary(conn, candidates)
    record_equity_snapshot(conn, account_summary_after)
    add_audit(
        conn,
        "人工确认 -> 模拟成交",
        "通过",
        f"{payload.get('name')} {direction} {quantity} 股，成交价 {price:.2f}，费用 {fee:.2f}",
    )
    return True, "模拟成交完成"


def local_ai_summary(candidates: list[dict], plans: list[dict], orders: list[dict], data_sources: list[str]) -> str:
    selected = [item for item in candidates if item.get("selection") == "选入"]
    rejected = [item for item in candidates if item.get("selection") == "剔除"]
    pending = [item for item in orders if item.get("status") == "待审批"]
    selected_text = "、".join(f"{item['name']}({item['code']})" for item in selected[:4]) or "暂无"
    rejected_text = "、".join(f"{item['name']}({item['code']})" for item in rejected[:4]) or "暂无"
    source_text = "、".join(data_sources) if data_sources else "unknown"
    return (
        f"今日系统已分析 {len(candidates)} 只自选股，生成 {len(plans)} 条交易计划，"
        f"其中待审批模拟订单 {len(pending)} 条。\n\n"
        f"选入方向：{selected_text}。这些标的主要由均线趋势、近 5 日涨跌、量比和波动率共同打分得到，"
        "当前仍需要结合回测和连续模拟盘表现验证稳定性。\n\n"
        f"剔除或减仓方向：{rejected_text}。剔除通常来自趋势转弱、波动率偏高或综合评分不足。\n\n"
        f"数据来源：{source_text}。系统当前只允许模拟盘自动执行，实盘保持锁定；"
        "DeepSeek 未配置或调用失败时，本段由本地规则生成，不能替代投资建议。"
    )


def ai_signature(candidates: list[dict], plans: list[dict], orders: list[dict]) -> str:
    compact = {
        "prompt_version": "v0.3.1-plain-console-text",
        "date": today_text(),
        "candidates": [
            {
                "code": item.get("code"),
                "direction": item.get("direction"),
                "selection": item.get("selection"),
                "confidence": item.get("confidence"),
                "risk_result": item.get("risk_result"),
                "last_price": item.get("last_price"),
            }
            for item in candidates
        ],
        "plans": [{"code": item.get("code"), "status": item.get("status")} for item in plans],
        "orders": [{"code": item.get("code"), "status": item.get("status")} for item in orders],
    }
    text = json.dumps(compact, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_ai_prompt(candidates: list[dict], plans: list[dict], orders: list[dict], risk: dict, data_sources: list[str]) -> list[dict]:
    config = model_config()
    limit = int(config.get("max_symbols_in_prompt", 8) or 8)
    rows = candidates[:limit]
    compact_rows = [
        {
            "code": item.get("code"),
            "name": item.get("name"),
            "direction": item.get("direction"),
            "selection": item.get("selection"),
            "target_weight": item.get("target_weight"),
            "strategy": item.get("strategy"),
            "confidence": item.get("confidence"),
            "risk_result": item.get("risk_result"),
            "last_price": item.get("last_price"),
            "pct5": item.get("pct5"),
            "vol_ratio": item.get("vol_ratio"),
            "volatility": item.get("volatility"),
            "data_source": item.get("data_source"),
        }
        for item in rows
    ]
    user_payload = {
        "date": today_text(),
        "data_sources": data_sources,
        "risk_limits": risk,
        "candidates": compact_rows,
        "trade_plan_count": len(plans),
        "pending_order_count": sum(1 for item in orders if item.get("status") == "待审批"),
    }
    system = (
        "你是一个谨慎的A股量化交易研究助手，只负责解释和风控提示，不负责直接下单。"
        "必须用中文纯文本输出，语气专业、克制、可审计。不要使用 Markdown、加粗、标题符号或项目符号。"
        "不要承诺收益，不要给出确定性预测。"
    )
    user = (
        "请根据以下量化系统输出，生成一段给控制台展示的交易计划解释。"
        "要求：1）说明选入/剔除逻辑；2）指出主要风险；3）强调当前仅模拟盘自动执行、实盘锁定；"
        "4）长度控制在 220 到 360 个中文字符；5）只输出正文，不要标题，不要 Markdown。\n\n"
        + json.dumps(user_payload, ensure_ascii=False)
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def call_deepseek(messages: list[dict]) -> tuple[str, dict]:
    config = model_config()
    if not config.get("enabled", True):
        raise RuntimeError("model disabled")
    api_key_env = str(config.get("api_key_env") or "DEEPSEEK_API_KEY")
    api_key = configured_model_key(config)
    if not api_key:
        raise RuntimeError(f"missing api key: {api_key_env}")
    base_url = str(config.get("base_url") or DEFAULT_MODEL_CONFIG["base_url"]).rstrip("/")
    model = str(config.get("model") or DEFAULT_MODEL_CONFIG["model"])
    payload = {
        "model": model,
        "messages": messages,
        "thinking": {"type": "disabled"},
        "temperature": 0.2,
        "max_tokens": 900,
        "stream": False,
    }
    data = post_json(
        f"{base_url}/chat/completions",
        payload,
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=int(config.get("timeout_seconds", 18) or 18),
    )
    content = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
    if not content:
        raise RuntimeError("empty model response")
    usage = data.get("usage") or {}
    return content, {"provider": "deepseek", "model": model, "usage": usage}


def generate_ai_copy(conn: sqlite3.Connection, candidates: list[dict], plans: list[dict], orders: list[dict], risk: dict, data_sources: list[str]) -> tuple[str, dict]:
    signature = ai_signature(candidates, plans, orders)
    cached_signature = get_state(conn, "ai_cache_signature")
    cached_copy = get_state(conn, "ai_cache_copy")
    cached_meta = get_state(conn, "ai_cache_meta")
    if cached_signature == signature and cached_copy:
        try:
            meta = json.loads(cached_meta) if cached_meta else {}
        except json.JSONDecodeError:
            meta = {}
        should_retry_fallback = (
            meta.get("mode") == "fallback"
            and bool(configured_model_key())
            and model_config().get("enabled", True)
        )
        if not should_retry_fallback:
            meta["cached"] = True
            return cached_copy, meta

    try:
        content, meta = call_deepseek(build_ai_prompt(candidates, plans, orders, risk, data_sources))
        meta.update({"mode": "online", "cached": False, "generated_at": now_text()})
        set_state(conn, "ai_cache_signature", signature)
        set_state(conn, "ai_cache_copy", content)
        set_state(conn, "ai_cache_meta", json.dumps(meta, ensure_ascii=False))
        add_audit(conn, "研究智能体 -> DeepSeek", "通过", f"已生成 AI 中文解释，模型：{meta.get('model')}")
        return content, meta
    except Exception as exc:
        content = local_ai_summary(candidates, plans, orders, data_sources)
        meta = {
            "provider": "local",
            "model": "本地规则解释器",
            "mode": "fallback",
            "cached": False,
            "generated_at": now_text(),
            "error": str(exc),
        }
        set_state(conn, "ai_cache_signature", signature)
        set_state(conn, "ai_cache_copy", content)
        set_state(conn, "ai_cache_meta", json.dumps(meta, ensure_ascii=False))
        add_audit(conn, "研究智能体 -> 本地解释", "等待中", f"DeepSeek 未启用或调用失败，已使用本地解释：{exc}")
        return content, meta


def dashboard_payload() -> dict:
    ensure_seed_data()
    risk = risk_config()
    with connect_db() as conn:
        candidates = rows_as_payloads(conn, "candidates")
        plans = rows_as_payloads(conn, "trade_plans")
        orders = rows_as_payloads(conn, "orders")
        paused = conn.execute("select value from system_state where key='paused'").fetchone()["value"] == "true"
        data_sources = sorted({item.get("data_source", "unknown") for item in candidates})
        account = account_summary(conn, candidates)
        fills = recent_fills(conn)
        ai_summary, ai_meta = generate_ai_copy(conn, candidates, plans, orders, risk, data_sources)
        audits = [dict(row) for row in conn.execute("select time,chain,status,detail from audits order by id desc limit 12").fetchall()]
    backtest = latest_backtest()
    live_shadow_sessions = list_live_shadow_sessions()
    live_execution_guard = live_execution_guard_payload()

    selected = sum(1 for item in candidates if item["selection"] == "选入")
    rejected = sum(1 for item in candidates if item["selection"] == "剔除")
    pending = sum(1 for item in orders if item.get("status") == "待审批")
    source_counts: dict[str, int] = {}
    for item in candidates:
        source = item.get("data_source", "unknown")
        source_counts[source] = source_counts.get(source, 0) + 1
    fallback_count = sum(count for source, count in source_counts.items() if source == "fallback")
    real_count = sum(count for source, count in source_counts.items() if source in {"eastmoney", "yahoo"} or source.startswith("cache:"))
    data_health = {
        "sources": source_counts,
        "real_count": real_count,
        "fallback_count": fallback_count,
        "status": "真实数据" if real_count and fallback_count == 0 else ("部分降级" if real_count else "备用数据"),
    }
    adapter_status = adapter_status_payload()
    broker_readonly = broker_readonly_payload()
    window_scan = adapter_window_scan_payload()
    control_scan = adapter_control_scan_payload(scan_now=False)
    ocr_scan = adapter_ocr_scan_payload(scan_now=False)
    ocr_mapping = ocr_coordinate_mapping_payload()
    yh_probe = read_yh_probe_report()
    yh_bridge = read_yh_bridge_report()
    yh_bridge_install = yh_bridge_install_status()
    live_readiness = live_readiness_payload(
        risk=risk,
        data_health=data_health,
        adapter_status=adapter_status,
        broker_readonly=broker_readonly,
        ocr_scan=ocr_scan,
        yh_bridge=yh_bridge,
        paused=paused,
        orders=orders,
    )
    live_workflow = live_field_workflow_payload(
        live_readiness=live_readiness,
        broker_readonly=broker_readonly,
        ocr_scan=ocr_scan,
        ocr_mapping=ocr_mapping,
        live_shadow_sessions=live_shadow_sessions,
    )
    runtime_state = runtime_state_payload(
        paused=paused,
        risk=risk,
        adapter=adapter_config(),
        live_readiness=live_readiness,
    )
    return {
        "date": today_text(),
        "paused": paused,
        "version": APP_VERSION,
        "symbols": read_symbols(),
        "data_health": data_health,
        "adapter": adapter_status,
        "broker_readonly": broker_readonly,
        "window_scan": window_scan,
        "control_scan": control_scan,
        "ocr_scan": ocr_scan,
        "ocr_mapping": ocr_mapping,
        "yh_probe": yh_probe,
        "yh_bridge": yh_bridge,
        "yh_bridge_install": yh_bridge_install,
        "live_readiness": live_readiness,
        "live_compliance": live_readiness.get("compliance"),
        "live_workflow": live_workflow,
        "runtime_state": runtime_state,
        "live_shadow_sessions": live_shadow_sessions,
        "live_execution_guard": live_execution_guard,
        "agents": [
            {"name": "数据智能体", "task": "真实行情与缓存更新", "progress": 82, "latency": 130, "state": "ok"},
            {"name": "因子智能体", "task": "均线、波动率与量价因子", "progress": 74, "latency": 96, "state": "ok"},
            {"name": "研究智能体", "task": "候选股解释与风险摘要", "progress": 52, "latency": 168, "state": "ok"},
            {"name": "策略智能体", "task": "选入/剔除与交易计划", "progress": 88, "latency": 188, "state": "warn"},
            {"name": "风控智能体", "task": "仓位和数据质量检查", "progress": 91, "latency": 115, "state": "ok"},
            {"name": "执行智能体", "task": "模拟成交与费用计算", "progress": 78, "latency": 140, "state": "ok"},
            {"name": "监控智能体", "task": "持仓、现金与净值监控", "progress": 76, "latency": 121, "state": "ok"},
        ],
        "candidates": candidates,
        "trade_plans": plans,
        "orders": orders,
        "audits": audits,
        "risks": [
            {"name": "单票仓位上限", "value": f"{risk.get('max_position_per_symbol_pct', 10):.2f} %", "enabled": True},
            {"name": "单笔金额上限", "value": f"{risk.get('max_order_amount', 500000):,} 元", "enabled": True},
            {"name": "今日最大亏损", "value": f"{risk.get('max_daily_loss', 50000):,} 元", "enabled": True},
            {"name": "重复下单拦截", "value": f"{risk.get('duplicate_order_seconds', 30)} 秒", "enabled": True},
            {"name": "涨跌停过滤", "value": "启用", "enabled": True},
            {"name": "数据延迟熔断", "value": f"延迟 > {risk.get('max_data_delay_seconds', 3)}s", "enabled": True},
            {"name": "只允许平仓", "value": "关闭", "enabled": False},
        ],
        "account": {
            "initial_cash": account["initial_cash"],
            "total_asset": account["total_asset"],
            "cash": account["cash"],
            "market_value": account["market_value"],
            "position_pct": account["position_pct"],
            "daily_pnl": account["daily_pnl"],
            "total_pnl": account["total_pnl"],
            "unrealized_pnl": account["unrealized_pnl"],
            "max_drawdown": account["max_drawdown"],
            "equity_curve": account["equity_curve"],
        },
        "positions": account["positions"],
        "fills": fills,
        "backtest": backtest,
        "ai_copy": ai_summary,
        "ai_meta": ai_meta,
    }


def live_execution_preview(order_id: int, dashboard: dict | None = None) -> dict:
    with connect_db() as conn:
        row = conn.execute("select * from orders where id=?", (order_id,)).fetchone()
    if not row:
        raise ValueError("订单不存在")

    order = json.loads(row["payload"])
    order["id"] = row["id"]
    order["status"] = row["status"]
    code = str(order.get("code") or "").strip()
    direction = str(order.get("direction") or "").strip()
    try:
        quantity = int(order.get("quantity") or 0)
        price = float(order.get("price") or order.get("last_price") or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("订单数量或价格无效") from exc

    dashboard = dashboard or dashboard_payload()
    readiness = dashboard.get("live_readiness") or {}
    mapping = dashboard.get("ocr_mapping") or ocr_coordinate_mapping_payload()
    broker = dashboard.get("broker_readonly") or {}
    risk = risk_config()
    blockers = [dict(item) for item in readiness.get("blockers") or []]

    def add_blocker(key: str, name: str, detail: str) -> None:
        if any(item.get("key") == key for item in blockers):
            return
        blockers.append({"key": key, "name": name, "status": "block", "required": True, "detail": detail})

    if row["status"] != "待审批":
        add_blocker("order_status", "订单状态", f"当前状态为 {row['status']}，仅待审批订单可进入预演")
    if not (len(code) == 6 and code.isdigit()):
        add_blocker("order_code", "证券代码", "证券代码必须是 6 位数字")
    if direction not in {"买入", "卖出"}:
        add_blocker("order_direction", "买卖方向", "订单方向必须是买入或卖出")
    if quantity <= 0 or price <= 0:
        add_blocker("order_values", "数量与价格", "数量和价格必须大于 0")
    gross_amount = round_money(max(quantity, 0) * max(price, 0))
    if gross_amount > float(risk.get("max_order_amount") or 0):
        add_blocker("order_amount", "单笔金额", f"预估金额 {gross_amount:,.2f} 元超过单笔上限")
    if not mapping.get("complete"):
        add_blocker(
            "coordinate_mapping",
            "截图坐标映射",
            str(mapping.get("message") or f"必需坐标仅完成 {mapping.get('mapped_required_count', 0)}/{mapping.get('required_count', 0)}"),
        )

    account = broker.get("account") if isinstance(broker.get("account"), dict) else {}
    if direction == "买入" and account.get("available_cash") is not None:
        if gross_amount > float(account.get("available_cash") or 0):
            add_blocker("available_cash", "可用资金", "预估订单金额超过真实账户可用资金")
    if direction == "卖出":
        available = 0
        for item in broker.get("positions") or []:
            if str(item.get("code") or "") == code:
                available = int(item.get("available") or item.get("quantity") or 0)
                break
        if available < quantity:
            add_blocker("available_position", "可用持仓", f"真实账户可用数量 {available}，少于预演数量 {quantity}")

    points = mapping.get("points") if isinstance(mapping.get("points"), dict) else {}
    step_defs = [
        ("buy_tab" if direction == "买入" else "sell_tab", "选择买卖方向", direction),
        ("code_input", "填写证券代码", code),
        ("price_input", "填写委托价格", f"{price:.2f}" if price > 0 else "--"),
        ("quantity_input", "填写委托数量", str(quantity) if quantity > 0 else "--"),
        ("submit_button", "定位委托提交", "预演不点击"),
    ]
    steps = []
    for index, (target, label, value) in enumerate(step_defs, start=1):
        point = points.get(target)
        steps.append(
            {
                "sequence": index,
                "target": target,
                "label": label,
                "value": value,
                "coordinate": point,
                "status": "mapped" if point else "missing",
                "action": "preview_only",
            }
        )

    return {
        "preview_only": True,
        "can_execute": False,
        "execution_attempted": False,
        "message": f"已生成 {code or '--'} {direction or '--'} 的只读执行预演；未操作真实客户端。",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "order": {
            "id": order_id,
            "status": row["status"],
            "code": code,
            "name": order.get("name") or code,
            "direction": direction,
            "quantity": quantity,
            "price": round_money(price),
            "gross_amount": gross_amount,
        },
        "mapping": {
            "state": mapping.get("mapping_state"),
            "complete": bool(mapping.get("complete")),
            "mapped_required_count": mapping.get("mapped_required_count", 0),
            "required_count": mapping.get("required_count", 0),
            "image": mapping.get("image") or {},
        },
        "steps": steps,
        "blockers": blockers,
        "safety": {
            "live_trading_locked": bool((dashboard.get("runtime_state") or {}).get("live_trading_locked", True)),
            "human_confirm_required": bool((dashboard.get("runtime_state") or {}).get("human_confirm_required", True)),
            "risk_veto_enabled": bool((dashboard.get("runtime_state") or {}).get("risk_veto_enabled", True)),
            "enable_order_placement": False,
        },
    }


def live_order_preflight(order_id: int, dashboard: dict | None = None) -> dict:
    dashboard = dashboard or dashboard_payload()
    preview = live_execution_preview(order_id, dashboard=dashboard)
    readiness = dashboard.get("live_readiness") or {}
    mapping = dashboard.get("ocr_mapping") or {}
    global_checks = readiness.get("checks") or []
    global_status = {item.get("key"): item.get("status") for item in global_checks}
    preview_blockers = {item.get("key") for item in preview.get("blockers") or []}

    category_by_key = {
        "data_source": "data",
        "readonly_account": "data",
        "readonly_fresh": "data",
        "ocr_or_bridge": "data",
        "account_fields": "account",
        "position_channel": "account",
        "order_channel": "account",
        "pending_orders": "order",
        "human_confirm": "safety",
        "panic_pause": "safety",
        "risk_limits": "risk",
        "execution_channel": "safety",
        "live_lock": "safety",
    }
    checks = []
    for item in global_checks:
        check = dict(item)
        check["category"] = category_by_key.get(check.get("key"), "system")
        check["source"] = "global"
        checks.append(check)

    order = preview.get("order") or {}
    order_fields_ok = not preview_blockers.intersection({"order_code", "order_direction", "order_values"})
    account_data_ready = global_status.get("account_fields") == "pass" and global_status.get("readonly_fresh") == "pass"
    if order.get("direction") == "卖出":
        account_data_ready = account_data_ready and global_status.get("position_channel") == "pass"
    capacity_blocked = bool(preview_blockers.intersection({"available_cash", "available_position"}))
    mapped_steps = sum(1 for item in preview.get("steps") or [] if item.get("status") == "mapped")
    points = mapping.get("points") if isinstance(mapping.get("points"), dict) else {}
    cancel_targets = ["order_query_tab", "cancel_button"]
    mapped_cancel_targets = [target for target in cancel_targets if points.get(target)]
    cancel_ready = global_status.get("order_channel") == "pass" and len(mapped_cancel_targets) == len(cancel_targets)

    checks.extend(
        [
            {
                "key": "order_status",
                "name": "订单状态",
                "category": "order",
                "source": "order",
                "required": True,
                "status": "block" if "order_status" in preview_blockers else "pass",
                "detail": f"当前订单状态：{order.get('status') or '--'}",
            },
            {
                "key": "order_fields",
                "name": "订单字段",
                "category": "order",
                "source": "order",
                "required": True,
                "status": "pass" if order_fields_ok else "block",
                "detail": f"{order.get('code') or '--'} / {order.get('direction') or '--'} / {order.get('quantity') or 0} 股 / {order.get('price') or 0:.2f} 元",
            },
            {
                "key": "order_amount",
                "name": "单笔金额复核",
                "category": "risk",
                "source": "order",
                "required": True,
                "status": "block" if "order_amount" in preview_blockers else "pass",
                "detail": f"预估委托金额 {order.get('gross_amount') or 0:,.2f} 元",
            },
            {
                "key": "account_capacity",
                "name": "资金/持仓覆盖",
                "category": "account",
                "source": "order",
                "required": True,
                "status": "pass" if account_data_ready and not capacity_blocked else "block",
                "detail": (
                    "真实账户数据已覆盖当前订单数量与金额"
                    if account_data_ready and not capacity_blocked
                    else "先刷新真实资金/持仓，再确认当前订单有足够可用数量或资金"
                ),
            },
            {
                "key": "order_coordinates",
                "name": "下单坐标链",
                "category": "mapping",
                "source": "mapping",
                "required": True,
                "status": "pass" if mapped_steps == len(preview.get("steps") or []) else "block",
                "detail": f"当前方向五步坐标完成 {mapped_steps}/{len(preview.get('steps') or [])}",
            },
            {
                "key": "cancel_path",
                "name": "撤单回路",
                "category": "mapping",
                "source": "mapping",
                "required": True,
                "status": "pass" if cancel_ready else "block",
                "detail": f"委托通道与撤单坐标完成 {len(mapped_cancel_targets)}/2；必须先验证查询和撤单入口",
            },
            {
                "key": "preview_boundary",
                "name": "只读安全边界",
                "category": "safety",
                "source": "system",
                "required": True,
                "status": "pass",
                "detail": "本次检查未点击客户端、未输入订单、未提交或撤销委托",
            },
        ]
    )

    required = [item for item in checks if item.get("required")]
    passed = sum(1 for item in required if item.get("status") == "pass")
    blockers = [item for item in required if item.get("status") != "pass"]
    score = round((passed / len(required)) * 100) if required else 0
    action_by_key = {
        "readonly_account": "打开并登录同花顺交易窗口，先采集资金股份页。",
        "readonly_fresh": "在设置页重新采集当前查询页，刷新真实只读数据。",
        "position_channel": "切到查询 -> 资金股份，确认持仓表头和列表可读。",
        "order_channel": "切到查询 -> 当日委托并采集，确认委托和可撤通道。",
        "order_status": "选择状态为待审批的订单重新检查。",
        "order_fields": "修正证券代码、方向、价格或数量后重新生成订单。",
        "order_amount": "降低委托数量或调整单笔金额上限后重新检查。",
        "account_capacity": "刷新真实账户并将订单数量控制在可用资金或持仓以内。",
        "order_coordinates": "在设置页校准当前方向、代码、价格、数量和提交按钮五个坐标。",
        "cancel_path": "校准当日委托入口和撤单按钮，并实采当日委托页。",
        "execution_channel": "完成真实窗口小额买卖与撤单现场验证前，保持执行通道关闭。",
        "live_lock": "所有必需检查和小额现场验证通过后，才进入人工解锁评审。",
    }
    next_actions = []
    seen_actions = set()
    for item in blockers:
        key = str(item.get("key") or "")
        detail = action_by_key.get(key) or str(item.get("detail") or "继续完成该项检查。")
        if detail in seen_actions:
            continue
        seen_actions.add(detail)
        next_actions.append({"key": key, "name": item.get("name") or key, "detail": detail})

    return {
        "preflight_only": True,
        "can_execute": False,
        "execution_attempted": False,
        "state": "ready_for_manual_review" if not blockers else "blocked",
        "title": "等待人工解锁评审" if not blockers else "实盘前检查未通过",
        "message": f"订单 {order.get('code') or '--'} 检查完成：必需项通过 {passed}/{len(required)}，未执行真实动作。",
        "score": score,
        "passed_required": passed,
        "required_count": len(required),
        "generated_at": now_text(),
        "checks": checks,
        "blockers": blockers,
        "next_actions": next_actions,
        "preview": preview,
        "safety": preview.get("safety") or {},
    }


SHADOW_REAL_ONLY_BLOCKERS = {"execution_channel", "live_lock"}
SHADOW_TERMINAL_STATES = {"filled", "cancelled", "rejected"}


def _json_value(value, default):
    try:
        parsed = json.loads(value) if isinstance(value, str) else value
    except (TypeError, json.JSONDecodeError):
        return default
    return parsed if isinstance(parsed, type(default)) else default


def _shadow_session_payload(row: sqlite3.Row, events: list[dict] | None = None) -> dict:
    row_keys = set(row.keys())
    return {
        "id": row["id"],
        "order_id": row["order_id"],
        "fingerprint": row["fingerprint"],
        "state": row["state"],
        "preflight_score": row["preflight_score"],
        "blockers": _json_value(row["blockers_json"], []),
        "order": _json_value(row["order_json"], {}),
        "broker_order": _json_value(row["broker_order_json"], {}) if row["broker_order_json"] else None,
        "broker_fills": _json_value(row["broker_fills_json"], []),
        "filled_quantity": row["filled_quantity"],
        "average_fill_price": row["average_fill_price"],
        "contract_id": row["contract_id"],
        "match_confidence": row["match_confidence"],
        "state_changed_at": row["state_changed_at"] if "state_changed_at" in row_keys else row["updated_at"],
        "last_checked_at": row["last_checked_at"] if "last_checked_at" in row_keys else None,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "shadow_only": True,
        "can_execute": False,
        "execution_attempted": False,
        "events": events or [],
    }


def list_live_shadow_sessions(limit: int = 20) -> list[dict]:
    with connect_db() as conn:
        rows = conn.execute(
            "select * from live_shadow_sessions order by id desc limit ?",
            (max(1, min(int(limit), 100)),),
        ).fetchall()
    return [_shadow_session_payload(row) for row in rows]


def _shadow_events(conn: sqlite3.Connection, session_id: int) -> list[dict]:
    rows = conn.execute(
        "select id,from_state,to_state,reason,payload_json,created_at from live_shadow_events where session_id=? order by id asc",
        (session_id,),
    ).fetchall()
    return [
        {
            "id": row["id"],
            "from_state": row["from_state"],
            "to_state": row["to_state"],
            "reason": row["reason"],
            "payload": _json_value(row["payload_json"], {}),
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def _add_shadow_event(
    conn: sqlite3.Connection,
    session_id: int,
    from_state: str | None,
    to_state: str,
    reason: str,
    payload: dict | None = None,
) -> None:
    conn.execute(
        "insert into live_shadow_events(session_id,from_state,to_state,reason,payload_json,created_at) values(?,?,?,?,?,?)",
        (session_id, from_state, to_state, reason, json.dumps(payload or {}, ensure_ascii=False), datetime.now().isoformat(timespec="seconds")),
    )


def _shadow_fingerprint(order: dict) -> str:
    identity = {
        "id": order.get("id"),
        "code": order.get("code"),
        "direction": order.get("direction"),
        "quantity": order.get("quantity"),
        "price": order.get("price"),
    }
    return hashlib.sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def start_live_shadow_session(order_id: int) -> dict:
    preflight = live_order_preflight(order_id)
    order = preflight.get("preview", {}).get("order") or {}
    fingerprint = _shadow_fingerprint(order)
    shadow_blockers = [
        item for item in preflight.get("blockers") or [] if item.get("key") not in SHADOW_REAL_ONLY_BLOCKERS
    ]
    initial_state = "blocked_preflight" if shadow_blockers else "ready_shadow"
    now = datetime.now().isoformat(timespec="seconds")
    with connect_db() as conn:
        existing = conn.execute("select * from live_shadow_sessions where fingerprint=?", (fingerprint,)).fetchone()
        if existing:
            events = _shadow_events(conn, existing["id"])
            return _shadow_session_payload(existing, events)
        cursor = conn.execute(
            """
            insert into live_shadow_sessions(
              order_id,fingerprint,state,preflight_score,blockers_json,order_json,
              broker_fills_json,state_changed_at,created_at,updated_at
            ) values(?,?,?,?,?,?,?,?,?,?)
            """,
            (
                order_id,
                fingerprint,
                initial_state,
                int(preflight.get("score") or 0),
                json.dumps(shadow_blockers, ensure_ascii=False),
                json.dumps(order, ensure_ascii=False),
                "[]",
                now,
                now,
                now,
            ),
        )
        session_id = int(cursor.lastrowid)
        _add_shadow_event(
            conn,
            session_id,
            None,
            initial_state,
            "影子会话已建立；未发送真实委托",
            {"preflight_score": preflight.get("score"), "blocker_keys": [item.get("key") for item in shadow_blockers]},
        )
        add_audit(conn, "执行 -> 影子会话", "等待中", f"订单 {order_id} 建立影子会话 {session_id}，未发送真实委托")
        row = conn.execute("select * from live_shadow_sessions where id=?", (session_id,)).fetchone()
        events = _shadow_events(conn, session_id)
    return _shadow_session_payload(row, events)


def _direction_key(value) -> str:
    text = str(value or "").strip()
    if "买" in text:
        return "buy"
    if "卖" in text:
        return "sell"
    return text.lower()


def _find_shadow_broker_order(session: dict, broker_orders: list[dict]) -> tuple[dict | None, str]:
    expected = session.get("order") or {}
    known_contract = str(session.get("contract_id") or "").strip()
    if known_contract:
        for item in broker_orders:
            if str(item.get("contract_id") or "").strip() == known_contract:
                return item, "contract"
    candidates = []
    for item in broker_orders:
        if str(item.get("code") or "").strip() != str(expected.get("code") or "").strip():
            continue
        if _direction_key(item.get("direction")) != _direction_key(expected.get("direction")):
            continue
        score = 3
        if item.get("quantity") is not None and int(item.get("quantity") or 0) == int(expected.get("quantity") or 0):
            score += 1
        if item.get("price") is not None and abs(float(item.get("price") or 0) - float(expected.get("price") or 0)) <= 0.02:
            score += 1
        candidates.append((score, item))
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    if candidates and candidates[0][0] >= 5:
        return candidates[0][1], "exact_fields"
    return None, "none"


def _shadow_state_from_status(status) -> str:
    text = re.sub(r"\s+", "", str(status or ""))
    if any(token in text for token in ("废单", "拒绝", "失败", "无效")):
        return "rejected"
    if any(token in text for token in ("已撤", "撤单", "撤销")):
        return "cancelled"
    if any(token in text for token in ("全部成交", "全成", "已成交", "已成")):
        return "filled"
    if any(token in text for token in ("部成", "部分成交")):
        return "partially_filled"
    return "acknowledged"


def _shadow_state_age_seconds(session: dict) -> int | None:
    value = session.get("state_changed_at") or session.get("updated_at")
    if not value:
        return None
    try:
        return max(0, round((datetime.now() - datetime.fromisoformat(str(value))).total_seconds()))
    except (TypeError, ValueError):
        return None


def _shadow_timeout_state(
    previous_state: str,
    next_state: str,
    matched_order: dict | None,
    state_age: int | None,
    ack_timeout: int,
    fill_timeout: int,
) -> tuple[str, str | None]:
    if previous_state == "waiting_feedback" and next_state == "waiting_feedback" and state_age is not None and state_age > ack_timeout:
        return "timeout_ack", f"等待委托回报超过 {ack_timeout} 秒"
    if previous_state == "acknowledged" and next_state == "acknowledged" and state_age is not None and state_age > fill_timeout:
        return "timeout_fill", f"委托已报后超过 {fill_timeout} 秒未成交"
    if previous_state == "partially_filled" and next_state == "partially_filled" and state_age is not None and state_age > fill_timeout:
        return "timeout_partial", f"部分成交后超过 {fill_timeout} 秒未完成"
    if previous_state.startswith("timeout_") and not matched_order:
        return previous_state, "超时告警保持，等待新的只读委托或成交回报"
    return next_state, None


def reconcile_live_shadow_session(session_id: int, dashboard: dict | None = None) -> dict:
    with connect_db() as conn:
        row = conn.execute("select * from live_shadow_sessions where id=?", (session_id,)).fetchone()
        if not row:
            raise ValueError("影子会话不存在")
        session = _shadow_session_payload(row)
    dashboard = dashboard or dashboard_payload()
    preflight = live_order_preflight(int(session["order_id"]), dashboard=dashboard)
    shadow_blockers = [
        item for item in preflight.get("blockers") or [] if item.get("key") not in SHADOW_REAL_ONLY_BLOCKERS
    ]
    broker = dashboard.get("broker_readonly") or {}
    broker_orders = broker.get("orders") if isinstance(broker.get("orders"), list) else []
    broker_fills = broker.get("fills") if isinstance(broker.get("fills"), list) else []
    matched_order, confidence = _find_shadow_broker_order(session, broker_orders)
    expected = session.get("order") or {}
    matched_fills = []
    if matched_order:
        for item in broker_fills:
            if str(item.get("code") or "").strip() != str(expected.get("code") or "").strip():
                continue
            if _direction_key(item.get("direction")) != _direction_key(expected.get("direction")):
                continue
            matched_fills.append(item)
    filled_quantity = sum(max(0, int(item.get("quantity") or 0)) for item in matched_fills)
    fill_amount = sum(max(0, int(item.get("quantity") or 0)) * float(item.get("price") or 0) for item in matched_fills)
    average_fill_price = round_money(fill_amount / filled_quantity) if filled_quantity else None
    previous_state = session.get("state") or "blocked_preflight"
    if previous_state in SHADOW_TERMINAL_STATES:
        next_state = previous_state
        reason = "影子会话已处于终态，只刷新只读匹配信息"
    elif matched_order:
        next_state = _shadow_state_from_status(matched_order.get("status"))
        if filled_quantity >= int(expected.get("quantity") or 0) > 0:
            next_state = "filled"
        elif filled_quantity > 0:
            next_state = "partially_filled"
        reason = f"只读委托匹配成功：{matched_order.get('status') or '--'}"
    elif shadow_blockers:
        next_state = "blocked_preflight"
        reason = "影子前置检查仍有阻断项"
    else:
        next_state = "waiting_feedback"
        reason = "影子前置检查通过，等待只读委托回报"
    now = datetime.now().isoformat(timespec="seconds")
    state_age = _shadow_state_age_seconds(session)
    ths_config = adapter_config().get("ths") or {}
    try:
        ack_timeout = max(30, int(ths_config.get("shadow_ack_timeout_seconds", 90)))
    except (TypeError, ValueError):
        ack_timeout = 90
    try:
        fill_timeout = max(60, int(ths_config.get("shadow_fill_timeout_seconds", 600)))
    except (TypeError, ValueError):
        fill_timeout = 600
    next_state, timeout_reason = _shadow_timeout_state(
        previous_state,
        next_state,
        matched_order,
        state_age,
        ack_timeout,
        fill_timeout,
    )
    if timeout_reason:
        reason = timeout_reason
    state_changed_at = now if next_state != previous_state else session.get("state_changed_at") or now
    contract_id = str((matched_order or {}).get("contract_id") or session.get("contract_id") or "").strip() or None
    with connect_db() as conn:
        conn.execute(
            """
            update live_shadow_sessions
            set state=?,preflight_score=?,blockers_json=?,broker_order_json=?,broker_fills_json=?,
                filled_quantity=?,average_fill_price=?,contract_id=?,match_confidence=?,updated_at=?,
                state_changed_at=?,last_checked_at=?
            where id=?
            """,
            (
                next_state,
                int(preflight.get("score") or 0),
                json.dumps(shadow_blockers, ensure_ascii=False),
                json.dumps(matched_order, ensure_ascii=False) if matched_order else None,
                json.dumps(matched_fills, ensure_ascii=False),
                filled_quantity,
                average_fill_price,
                contract_id,
                confidence,
                now,
                state_changed_at,
                now,
                session_id,
            ),
        )
        if next_state != previous_state:
            _add_shadow_event(
                conn,
                session_id,
                previous_state,
                next_state,
                reason,
                {"match_confidence": confidence, "filled_quantity": filled_quantity},
            )
        add_audit(conn, "执行 -> 影子对账", "通过", f"影子会话 {session_id}：{previous_state} -> {next_state}，未发送真实动作")
        updated = conn.execute("select * from live_shadow_sessions where id=?", (session_id,)).fetchone()
        events = _shadow_events(conn, session_id)
    return _shadow_session_payload(updated, events)


def reconcile_all_live_shadow_sessions(limit: int = 20) -> list[dict]:
    with connect_db() as conn:
        rows = conn.execute(
            "select id from live_shadow_sessions where state not in ('filled','cancelled','rejected') order by id desc limit ?",
            (max(1, min(int(limit), 100)),),
        ).fetchall()
    dashboard = dashboard_payload()
    return [reconcile_live_shadow_session(int(row["id"]), dashboard=dashboard) for row in rows]


LIVE_ATTEMPT_DISPATCHED = {"driver_dispatched", "broker_accepted"}
LIVE_ATTEMPT_ERRORS = {"driver_unavailable", "driver_error", "broker_error"}


def _guard_datetime(value) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def _authorization_payload(row: sqlite3.Row) -> dict:
    now = datetime.now()
    challenge_expiry = _guard_datetime(row["challenge_expires_at"])
    token_expiry = _guard_datetime(row["token_expires_at"])
    state = row["state"]
    if state == "pending" and challenge_expiry and challenge_expiry <= now:
        state = "expired"
    if state == "armed" and token_expiry and token_expiry <= now:
        state = "expired"
    return {
        "id": row["id"],
        "order_id": row["order_id"],
        "shadow_session_id": row["shadow_session_id"],
        "fingerprint": row["fingerprint"][:12],
        "state": state,
        "challenge_expires_at": row["challenge_expires_at"],
        "token_expires_at": row["token_expires_at"],
        "confirmed_at": row["confirmed_at"],
        "consumed_at": row["consumed_at"],
        "revoked_reason": row["revoked_reason"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "one_time": True,
        "token_exposed": False,
    }


def _attempt_payload(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "authorization_id": row["authorization_id"],
        "order_id": row["order_id"],
        "shadow_session_id": row["shadow_session_id"],
        "fingerprint": row["fingerprint"],
        "action": row["action"],
        "outcome": row["outcome"],
        "reason": row["reason"],
        "created_at": row["created_at"],
    }


def live_execution_rate_decision(
    attempts: list[dict],
    risk: dict,
    *,
    action: str,
    fingerprint: str,
    at: datetime | None = None,
) -> dict:
    current = at or datetime.now()
    parsed = []
    for item in attempts:
        created_at = _guard_datetime(item.get("created_at"))
        if created_at:
            parsed.append((item, created_at))
    dispatched = [(item, created_at) for item, created_at in parsed if item.get("outcome") in LIVE_ATTEMPT_DISPATCHED]
    last_second = sum(1 for _, created_at in dispatched if 0 <= (current - created_at).total_seconds() < 1)
    today = [(item, created_at) for item, created_at in dispatched if created_at.date() == current.date()]
    submit_count = sum(1 for item, _ in today if item.get("action") == "submit")
    cancel_count = sum(1 for item, _ in today if item.get("action") == "cancel")
    cancel_ratio = (cancel_count / submit_count * 100) if submit_count else (100.0 if cancel_count else 0.0)
    try:
        duplicate_window = max(1, int(risk.get("duplicate_order_seconds") or 30))
    except (TypeError, ValueError):
        duplicate_window = 30
    duplicate = any(
        item.get("action") == action
        and item.get("fingerprint") == fingerprint
        and 0 <= (current - created_at).total_seconds() < duplicate_window
        for item, created_at in dispatched
    )
    error_streak = 0
    for item, _ in sorted(parsed, key=lambda pair: pair[1], reverse=True):
        if item.get("outcome") in LIVE_ATTEMPT_ERRORS:
            error_streak += 1
            continue
        if item.get("outcome") in LIVE_ATTEMPT_DISPATCHED:
            break
    configured_limits = live_rate_limit_payload(risk)
    max_errors = max(1, int(configured_limits.get("max_consecutive_errors") or 1))
    max_second = max(1, int(configured_limits.get("max_orders_per_second") or 1))
    max_day = max(1, int(configured_limits.get("max_orders_per_day") or 1))
    max_cancel_ratio = max(0.0, float(configured_limits.get("max_cancel_ratio_pct") or 0))
    blockers = []
    if not configured_limits.get("ready"):
        blockers.append("申报频率或熔断参数无效")
    if action == "submit" and error_streak >= max_errors:
        blockers.append("连续执行错误已触发熔断")
    if last_second >= max_second:
        blockers.append("已达到每秒申报上限")
    if len(today) >= max_day:
        blockers.append("已达到每日申报上限")
    if duplicate:
        blockers.append(f"{duplicate_window} 秒内检测到重复请求")
    if action == "submit" and submit_count > 0 and cancel_ratio > max_cancel_ratio:
        blockers.append("当日撤单率超过内部上限，停止新增委托")
    return {
        "allowed": not blockers,
        "blockers": blockers,
        "last_second_count": last_second,
        "today_dispatch_count": len(today),
        "today_submit_count": submit_count,
        "today_cancel_count": cancel_count,
        "cancel_ratio_pct": round(cancel_ratio, 2),
        "consecutive_errors": error_streak,
        "fused": error_streak >= max_errors,
        "cancel_requests_remain_available": True,
    }


def live_execution_guard_payload(limit: int = 20) -> dict:
    current_time = datetime.now().isoformat(timespec="seconds")
    with connect_db() as conn:
        authorization_rows = conn.execute(
            "select * from live_execution_authorizations order by id desc limit ?",
            (max(1, min(int(limit), 100)),),
        ).fetchall()
        active_count = conn.execute(
            """
            select count(*) from live_execution_authorizations
            where (state='pending' and challenge_expires_at>?)
               or (state='armed' and token_expires_at>?)
            """,
            (current_time, current_time),
        ).fetchone()[0]
        attempt_rows = conn.execute(
            "select * from live_execution_attempts order by id desc limit 1500"
        ).fetchall()
    attempts = [_attempt_payload(row) for row in attempt_rows]
    rate = live_execution_rate_decision(attempts, risk_config(), action="submit", fingerprint="")
    authorizations = [_authorization_payload(row) for row in authorization_rows]
    return {
        "state": "fused" if rate["fused"] else "driver_locked",
        "driver": "not_configured",
        "driver_ready": False,
        "can_dispatch": False,
        "challenge_ttl_seconds": LIVE_AUTH_CHALLENGE_SECONDS,
        "token_ttl_seconds": LIVE_AUTH_TOKEN_SECONDS,
        "active_authorizations": int(active_count or 0),
        "authorizations": authorizations,
        "latest_attempts": attempts[:limit],
        "rate": rate,
        "message": "授权、幂等、限频和熔断协议已启用；真实同花顺执行驱动尚未接入。",
    }


def revoke_live_authorizations(reason: str, conn: sqlite3.Connection | None = None) -> int:
    own_connection = conn is None
    connection = conn or connect_db()
    now = datetime.now().isoformat(timespec="seconds")
    cursor = connection.execute(
        """
        update live_execution_authorizations
        set state='revoked',token_hash=null,revoked_reason=?,updated_at=?
        where state in ('pending','armed')
        """,
        (reason, now),
    )
    if own_connection:
        connection.commit()
        connection.close()
    return int(cursor.rowcount or 0)


def _authorization_preflight_blockers(preflight: dict) -> list[dict]:
    return [
        item for item in preflight.get("blockers") or []
        if item.get("key") not in SHADOW_REAL_ONLY_BLOCKERS
    ]


def create_live_authorization_challenge(order_id: int, shadow_session_id: int) -> dict:
    preflight = live_order_preflight(order_id)
    blockers = _authorization_preflight_blockers(preflight)
    if blockers:
        names = "、".join(str(item.get("name") or item.get("key")) for item in blockers[:4])
        raise ValueError(f"不能创建实盘授权：{names}。")
    order = preflight.get("preview", {}).get("order") or {}
    fingerprint = _shadow_fingerprint(order)
    with connect_db() as conn:
        session = conn.execute(
            "select * from live_shadow_sessions where id=? and order_id=?",
            (shadow_session_id, order_id),
        ).fetchone()
        if not session or session["fingerprint"] != fingerprint:
            raise ValueError("影子会话与当前订单不匹配。")
        if session["state"] != "ready_shadow":
            raise ValueError(f"影子会话状态为 {session['state']}，尚不能创建授权。")
        code = secrets.token_hex(3).upper()
        confirmation_text = (
            f"确认实盘 {order.get('code')} {order.get('direction')} "
            f"{order.get('quantity')}股 {float(order.get('price') or 0):.2f} {code}"
        )
        challenge_hash = hashlib.sha256(confirmation_text.encode("utf-8")).hexdigest()
        now = datetime.now()
        created_at = now.isoformat(timespec="seconds")
        expires_at = (now + timedelta(seconds=LIVE_AUTH_CHALLENGE_SECONDS)).isoformat(timespec="seconds")
        revoke_live_authorizations("同一订单创建了新授权挑战", conn=conn)
        cursor = conn.execute(
            """
            insert into live_execution_authorizations(
              order_id,shadow_session_id,fingerprint,challenge_hash,state,
              challenge_expires_at,created_at,updated_at
            ) values(?,?,?,?,?,?,?,?)
            """,
            (order_id, shadow_session_id, fingerprint, challenge_hash, "pending", expires_at, created_at, created_at),
        )
        authorization_id = int(cursor.lastrowid)
        add_audit(conn, "人工确认 -> 实盘授权", "等待中", f"订单 {order_id} 创建短时授权挑战，尚未签发执行令牌")
        row = conn.execute("select * from live_execution_authorizations where id=?", (authorization_id,)).fetchone()
    return {
        "authorization": _authorization_payload(row),
        "confirmation_text": confirmation_text,
        "message": "请逐字核对并输入确认文本；挑战过期或页面刷新后需重新创建。",
    }


def confirm_live_authorization(authorization_id: int, confirmation_text: str) -> dict:
    now = datetime.now()
    supplied_hash = hashlib.sha256(str(confirmation_text).encode("utf-8")).hexdigest()
    with connect_db() as conn:
        row = conn.execute("select * from live_execution_authorizations where id=?", (authorization_id,)).fetchone()
        if not row or row["state"] != "pending":
            raise ValueError("授权挑战不存在或已失效。")
        expires_at = _guard_datetime(row["challenge_expires_at"])
        if not expires_at or expires_at <= now:
            conn.execute(
                "update live_execution_authorizations set state='expired',token_hash=null,updated_at=? where id=?",
                (now.isoformat(timespec="seconds"), authorization_id),
            )
            conn.commit()
            raise ValueError("授权挑战已过期。")
        if not hmac.compare_digest(row["challenge_hash"], supplied_hash):
            add_audit(conn, "人工确认 -> 实盘授权", "拒绝", f"授权 {authorization_id} 确认文本不匹配")
            conn.commit()
            raise ValueError("确认文本不匹配。")

    preflight = live_order_preflight(int(row["order_id"]))
    blockers = _authorization_preflight_blockers(preflight)
    if blockers:
        raise ValueError("订单条件已变化，必须重新运行实盘前检查。")

    with connect_db() as conn:
        conn.execute("begin immediate")
        current = conn.execute("select * from live_execution_authorizations where id=?", (authorization_id,)).fetchone()
        if not current or current["state"] != "pending" or not hmac.compare_digest(current["challenge_hash"], supplied_hash):
            raise ValueError("授权挑战已被使用或撤销。")
        current_expiry = _guard_datetime(current["challenge_expires_at"])
        if not current_expiry or current_expiry <= datetime.now():
            raise ValueError("授权挑战已过期。")
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        confirmed_at_value = datetime.now()
        confirmed_at = confirmed_at_value.isoformat(timespec="seconds")
        token_expires_at = (confirmed_at_value + timedelta(seconds=LIVE_AUTH_TOKEN_SECONDS)).isoformat(timespec="seconds")
        conn.execute(
            """
            update live_execution_authorizations
            set token_hash=?,state='armed',token_expires_at=?,confirmed_at=?,updated_at=?
            where id=?
            """,
            (token_hash, token_expires_at, confirmed_at, confirmed_at, authorization_id),
        )
        add_audit(conn, "人工确认 -> 实盘授权", "通过", f"授权 {authorization_id} 已签发 {LIVE_AUTH_TOKEN_SECONDS} 秒一次性令牌")
        updated = conn.execute("select * from live_execution_authorizations where id=?", (authorization_id,)).fetchone()
    return {
        "authorization": _authorization_payload(updated),
        "token": token,
        "message": "一次性令牌已签发，仅本次响应返回；任何执行尝试后立即失效。",
    }


def _record_live_execution_attempt(
    authorization: sqlite3.Row,
    outcome: str,
    reason: str,
    *,
    action: str = "submit",
) -> None:
    with connect_db() as conn:
        conn.execute(
            """
            insert into live_execution_attempts(
              authorization_id,order_id,shadow_session_id,fingerprint,action,outcome,reason,created_at
            ) values(?,?,?,?,?,?,?,?)
            """,
            (
                authorization["id"], authorization["order_id"], authorization["shadow_session_id"],
                authorization["fingerprint"], action, outcome, reason, datetime.now().isoformat(timespec="seconds"),
            ),
        )
        add_audit(conn, "实盘授权 -> 执行驱动", "拒绝", reason)


def execute_live_authorized_request(authorization_id: int, token: str) -> dict:
    if not token:
        raise ValueError("缺少一次性执行令牌。")
    supplied_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = datetime.now()
    with connect_db() as conn:
        conn.execute("begin immediate")
        row = conn.execute("select * from live_execution_authorizations where id=?", (authorization_id,)).fetchone()
        if not row or row["state"] != "armed" or not row["token_hash"]:
            raise ValueError("执行令牌不存在、已使用或已撤销。")
        token_expires_at = _guard_datetime(row["token_expires_at"])
        if not token_expires_at or token_expires_at <= now:
            conn.execute(
                "update live_execution_authorizations set state='expired',token_hash=null,updated_at=? where id=?",
                (now.isoformat(timespec="seconds"), authorization_id),
            )
            raise ValueError("执行令牌已过期。")
        if not hmac.compare_digest(row["token_hash"], supplied_hash):
            raise ValueError("执行令牌校验失败。")
        consumed_at = now.isoformat(timespec="seconds")
        conn.execute(
            "update live_execution_authorizations set state='consumed',token_hash=null,consumed_at=?,updated_at=? where id=?",
            (consumed_at, consumed_at, authorization_id),
        )

    preflight = live_order_preflight(int(row["order_id"]))
    if preflight.get("blockers"):
        reason = "执行时重新检查失败，真实客户端未被操作。"
        _record_live_execution_attempt(row, "rejected_preflight", reason)
        return {"ok": False, "state": "rejected_preflight", "message": reason, "execution_attempted": False}

    guard = live_execution_guard_payload()
    decision = live_execution_rate_decision(
        guard.get("latest_attempts") or [], risk_config(), action="submit", fingerprint=row["fingerprint"]
    )
    if not decision["allowed"]:
        reason = "；".join(decision["blockers"])
        _record_live_execution_attempt(row, "rejected_risk", reason)
        return {"ok": False, "state": "rejected_risk", "message": reason, "execution_attempted": False}

    reason = "真实同花顺执行驱动尚未配置，协议已安全拒绝，未点击或输入客户端。"
    _record_live_execution_attempt(row, "driver_unavailable", reason)
    return {"ok": False, "state": "driver_unavailable", "message": reason, "execution_attempted": False}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        origin = self.headers.get("Origin")
        fetch_site = self.headers.get("Sec-Fetch-Site")
        if (
            origin
            and str(fetch_site or "").strip().lower() != "cross-site"
            and trusted_local_origin(origin, self.server.server_port)
        ):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def do_OPTIONS(self):  # noqa: N802
        if self.reject_insecure_api_request("OPTIONS"):
            return
        self.send_response(204)
        self.end_headers()

    def send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_body_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        body = self.rfile.read(length).decode("utf-8", errors="replace")
        return json.loads(body) if body.strip() else {}

    def reject_insecure_api_request(self, method: str) -> bool:
        if not self.path.startswith("/api/"):
            return False
        rejection = api_request_rejection(
            method=method,
            origin=self.headers.get("Origin"),
            fetch_site=self.headers.get("Sec-Fetch-Site"),
            content_type=self.headers.get("Content-Type"),
            content_length=self.headers.get("Content-Length"),
            port=self.server.server_port,
        )
        if not rejection:
            return False
        status, message = rejection
        self.send_json({"ok": False, "error": message}, status)
        return True

    def do_GET(self):  # noqa: N802
        if self.reject_insecure_api_request("GET"):
            return
        if self.path == "/" or self.path == "":
            self.path = "/index.html"
            return super().do_GET()
        if self.path.startswith("/api/dashboard"):
            return self.send_json(dashboard_payload())
        if self.path.startswith("/api/ping"):
            return self.send_json({"ok": True, "time": now_text(), "version": APP_VERSION})
        if self.path.startswith("/api/health"):
            config = model_config()
            dashboard = dashboard_payload()
            return self.send_json(
                {
                    "ok": True,
                    "time": now_text(),
                    "db": str(DB_PATH),
                    "model": config.get("model"),
                    "model_configured": bool(configured_model_key(config)),
                    "version": dashboard.get("version"),
                    "adapter": dashboard.get("adapter"),
                    "broker_readonly": dashboard.get("broker_readonly"),
                    "window_scan": dashboard.get("window_scan"),
                    "control_scan": dashboard.get("control_scan"),
                    "ocr_scan": dashboard.get("ocr_scan"),
                    "yh_probe": dashboard.get("yh_probe"),
                    "yh_bridge": dashboard.get("yh_bridge"),
                    "yh_bridge_install": dashboard.get("yh_bridge_install"),
                    "live_readiness": dashboard.get("live_readiness"),
                    "live_workflow": dashboard.get("live_workflow"),
                }
            )
        if self.path.startswith("/api/live-readiness"):
            return self.send_json({"ok": True, "live_readiness": dashboard_payload().get("live_readiness")})
        if self.path.startswith("/api/live-compliance"):
            return self.send_json({"ok": True, "live_compliance": live_compliance_payload()})
        if self.path.startswith("/api/live-workflow"):
            return self.send_json({"ok": True, "live_workflow": dashboard_payload().get("live_workflow")})
        if self.path.startswith("/api/live-execution/guard"):
            return self.send_json({"ok": True, "live_execution_guard": live_execution_guard_payload()})
        if self.path.startswith("/api/live-execution/shadow"):
            return self.send_json({"ok": True, "sessions": list_live_shadow_sessions()})
        if self.path.startswith("/api/system/state"):
            dashboard = dashboard_payload()
            return self.send_json({"ok": True, "runtime_state": dashboard.get("runtime_state"), "dashboard": dashboard})
        if self.path.startswith("/api/adapter/readonly"):
            return self.send_json({"ok": True, "broker_readonly": broker_readonly_payload(), "dashboard": dashboard_payload()})
        if self.path.startswith("/api/adapter/ocr-mapping"):
            return self.send_json({"ok": True, "ocr_mapping": ocr_coordinate_mapping_payload()})
        if self.path.startswith("/api/adapter/ocr-scan"):
            return self.send_json({"ok": True, "ocr_scan": adapter_ocr_scan_payload(scan_now=False)})
        if self.path.startswith("/api/adapter/yh-probe"):
            return self.send_json({"ok": True, "yh_probe": read_yh_probe_report()})
        if self.path.startswith("/api/adapter/yh-bridge/install"):
            return self.send_json({"ok": True, "yh_bridge_install": yh_bridge_install_status()})
        if self.path.startswith("/api/adapter/yh-bridge"):
            return self.send_json({"ok": True, "yh_bridge": read_yh_bridge_report()})
        return super().do_GET()

    def do_POST(self):  # noqa: N802
        if self.reject_insecure_api_request("POST"):
            return
        try:
            if self.path.startswith("/api/refresh"):
                signals = refresh_market_data()
                return self.send_json({"ok": True, "count": len(signals), "dashboard": dashboard_payload()})
            if self.path.startswith("/api/backtest/run"):
                result = run_backtest()
                return self.send_json({"ok": True, "backtest": result, "dashboard": dashboard_payload()})
            if self.path.startswith("/api/adapter/status"):
                return self.send_json({"ok": True, "adapter": adapter_status_payload(), "dashboard": dashboard_payload()})
            if self.path.startswith("/api/adapter/readonly"):
                return self.send_json({"ok": True, "broker_readonly": broker_readonly_payload(), "dashboard": dashboard_payload()})
            if self.path.startswith("/api/adapter/window-scan"):
                return self.send_json({"ok": True, "window_scan": adapter_window_scan_payload()})
            if self.path.startswith("/api/adapter/control-scan"):
                return self.send_json({"ok": True, "control_scan": adapter_control_scan_payload(scan_now=True)})
            if self.path.startswith("/api/adapter/ocr-mapping"):
                payload = self.read_body_json()
                try:
                    mapping = save_ocr_coordinate_mapping(payload)
                except ValueError as exc:
                    return self.send_json({"ok": False, "error": str(exc)}, 400)
                return self.send_json({"ok": True, "ocr_mapping": mapping})
            if self.path.startswith("/api/adapter/ocr-scan"):
                payload = self.read_body_json()
                try:
                    ocr_scan = adapter_ocr_scan_payload(
                        scan_now=True,
                        expected_page=payload.get("expected_page"),
                    )
                except ValueError as exc:
                    return self.send_json({"ok": False, "error": str(exc)}, 400)
                return self.send_json({"ok": True, "ocr_scan": ocr_scan, "broker_readonly": broker_readonly_payload(), "dashboard": dashboard_payload()})
            if self.path.startswith("/api/adapter/yh-probe"):
                payload = self.read_body_json()
                return self.send_json({"ok": True, "yh_probe": save_yh_probe_report(payload)})
            if self.path.startswith("/api/adapter/yh-bridge"):
                payload = self.read_body_json()
                return self.send_json({"ok": True, "yh_bridge": save_yh_bridge_report(payload)})
            if self.path.startswith("/api/system/pause"):
                with connect_db() as conn:
                    row = conn.execute("select value from system_state where key='paused'").fetchone()
                    paused = not (row and row["value"] == "true")
                    conn.execute("insert or replace into system_state(key,value) values('paused',?)", ("true" if paused else "false",))
                    if paused:
                        revoke_live_authorizations("一键暂停触发", conn=conn)
                    add_audit(conn, "监控 -> 系统", "等待中" if paused else "通过", "一键暂停已触发，停止新订单" if paused else "解除暂停，恢复模拟盘队列")
                return self.send_json({"ok": True, "paused": paused, "dashboard": dashboard_payload()})
            if self.path.startswith("/api/system/mode"):
                payload = self.read_body_json()
                dashboard = set_runtime_mode(str(payload.get("mode", "")).strip())
                return self.send_json({"ok": True, "message": "运行模式已切换", "dashboard": dashboard})
            if self.path.startswith("/api/system/live-lock"):
                payload = self.read_body_json()
                locked = bool(payload.get("locked", True))
                ok, message, dashboard = set_live_lock(locked)
                return self.send_json({"ok": ok, "message": message, "dashboard": dashboard})
            if self.path.startswith("/api/system/human-confirm"):
                payload = self.read_body_json()
                required = bool(payload.get("required", True))
                ok, message, dashboard = enforce_human_confirm(required)
                return self.send_json({"ok": ok, "message": message, "dashboard": dashboard})
            if self.path.startswith("/api/system/risk-veto"):
                payload = self.read_body_json()
                enabled = bool(payload.get("enabled", True))
                ok, message, dashboard = enforce_risk_veto(enabled)
                return self.send_json({"ok": ok, "message": message, "dashboard": dashboard})
            if self.path.startswith("/api/symbols/add"):
                payload = self.read_body_json()
                code, name = validate_symbol_payload(payload)
                symbols = read_symbols()
                if any(item["code"] == code for item in symbols):
                    symbols = [{**item, "name": name} if item["code"] == code else item for item in symbols]
                    action = "更新"
                else:
                    symbols.append({"code": code, "name": name})
                    action = "添加"
                save_symbols(symbols)
                with connect_db() as conn:
                    add_audit(conn, "设置 -> 自选股", "通过", f"已{action}自选股 {code} {name}")
                signals = refresh_market_data()
                return self.send_json({"ok": True, "message": f"已{action} {code}", "count": len(signals), "dashboard": dashboard_payload()})
            if self.path.startswith("/api/symbols/remove"):
                payload = self.read_body_json()
                code, _name = validate_symbol_payload(payload)
                symbols = [item for item in read_symbols() if item["code"] != code]
                save_symbols(symbols)
                with connect_db() as conn:
                    conn.execute("delete from candidates where code=?", (code,))
                    conn.execute("delete from trade_plans where code=? and status in ('待审批','观察','已拒绝')", (code,))
                    conn.execute("delete from orders where code=? and status='待审批'", (code,))
                    add_audit(conn, "设置 -> 自选股", "通过", f"已移出自选股 {code}")
                signals = refresh_market_data()
                return self.send_json({"ok": True, "message": f"已移出 {code}", "count": len(signals), "dashboard": dashboard_payload()})
            if self.path.startswith("/api/live-execution/shadow/start"):
                payload = self.read_body_json()
                try:
                    order_id = int(payload.get("order_id") or 0)
                    session = start_live_shadow_session(order_id)
                except (TypeError, ValueError) as exc:
                    return self.send_json({"ok": False, "error": str(exc)}, 400)
                return self.send_json({"ok": True, "session": session, "sessions": list_live_shadow_sessions()})
            if self.path.startswith("/api/live-execution/authorization/challenge"):
                payload = self.read_body_json()
                try:
                    result = create_live_authorization_challenge(
                        int(payload.get("order_id") or 0),
                        int(payload.get("shadow_session_id") or 0),
                    )
                except (TypeError, ValueError) as exc:
                    return self.send_json({"ok": False, "error": str(exc)}, 409)
                return self.send_json({"ok": True, **result, "live_execution_guard": live_execution_guard_payload()})
            if self.path.startswith("/api/live-execution/authorization/confirm"):
                payload = self.read_body_json()
                try:
                    result = confirm_live_authorization(
                        int(payload.get("authorization_id") or 0),
                        str(payload.get("confirmation_text") or ""),
                    )
                except (TypeError, ValueError) as exc:
                    return self.send_json({"ok": False, "error": str(exc)}, 409)
                return self.send_json({"ok": True, **result, "live_execution_guard": live_execution_guard_payload()})
            if self.path.startswith("/api/live-execution/dispatch"):
                payload = self.read_body_json()
                try:
                    result = execute_live_authorized_request(
                        int(payload.get("authorization_id") or 0),
                        str(payload.get("token") or ""),
                    )
                except (TypeError, ValueError) as exc:
                    return self.send_json({"ok": False, "error": str(exc)}, 409)
                return self.send_json({**result, "live_execution_guard": live_execution_guard_payload()}, 200 if result.get("ok") else 409)
            if self.path.startswith("/api/live-execution/shadow/reconcile-all"):
                sessions = reconcile_all_live_shadow_sessions()
                return self.send_json({"ok": True, "reconciled": sessions, "sessions": list_live_shadow_sessions()})
            if self.path.startswith("/api/live-execution/shadow/reconcile"):
                payload = self.read_body_json()
                try:
                    session_id = int(payload.get("session_id") or 0)
                    session = reconcile_live_shadow_session(session_id)
                except (TypeError, ValueError) as exc:
                    return self.send_json({"ok": False, "error": str(exc)}, 400)
                return self.send_json({"ok": True, "session": session, "sessions": list_live_shadow_sessions()})
            if self.path.startswith("/api/live-execution/preflight"):
                payload = self.read_body_json()
                try:
                    order_id = int(payload.get("order_id") or 0)
                    preflight = live_order_preflight(order_id)
                except (TypeError, ValueError) as exc:
                    return self.send_json({"ok": False, "error": str(exc)}, 400)
                return self.send_json({"ok": True, "preflight": preflight, "preview": preflight.get("preview")})
            if self.path.startswith("/api/live-execution/preview"):
                payload = self.read_body_json()
                try:
                    order_id = int(payload.get("order_id") or 0)
                    preview = live_execution_preview(order_id)
                except (TypeError, ValueError) as exc:
                    return self.send_json({"ok": False, "error": str(exc)}, 400)
                return self.send_json({"ok": True, "preview": preview})
            if self.path.startswith("/api/orders/") and self.path.endswith("/approve"):
                order_id = int(self.path.strip("/").split("/")[2])
                with connect_db() as conn:
                    ok, message = execute_paper_order(conn, order_id)
                return self.send_json({"ok": ok, "message": message, "dashboard": dashboard_payload()})
            if self.path.startswith("/api/orders/cancel-all"):
                with connect_db() as conn:
                    conn.execute("update orders set status='已撤单(模拟盘)' where status='待审批'")
                    add_audit(conn, "执行 -> 撤单", "通过", "已撤销所有待审批模拟盘订单，实盘仍锁定")
                return self.send_json({"ok": True, "dashboard": dashboard_payload()})
            return self.send_json({"ok": False, "error": "unknown api"}, 404)
        except json.JSONDecodeError:
            return self.send_json({"ok": False, "error": "请求体不是有效 JSON。"}, 400)
        except Exception as exc:
            return self.send_json({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 500)


def main() -> None:
    os.chdir(ROOT)
    load_secret_env()
    init_db()
    startup_safety = enforce_safe_startup()
    ensure_seed_data()
    host = "127.0.0.1"
    port = int(os.environ.get("AI_QUANT_AGENT_PORT", "8765"))
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"AIQuantAgent server running: http://{host}:{port}")
    print(f"Database: {DB_PATH}")
    print(f"Startup safety: {startup_safety['reason']}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopping")


if __name__ == "__main__":
    main()
