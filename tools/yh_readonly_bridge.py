# -*- coding: utf-8 -*-
from __future__ import print_function

import json
import os
import platform
import sys
import time
import traceback

try:
    import urllib.request as urllib_request
except ImportError:
    import urllib2 as urllib_request

try:
    from ths_api import *  # noqa: F401,F403
except Exception:
    pass


ENDPOINT = "http://127.0.0.1:8765/api/adapter/yh-bridge"
INTERVAL_SECONDS = 3

dict_params = {
    "interval_seconds": str(INTERVAL_SECONDS),
    "endpoint": ENDPOINT,
}

dict_descs = {
    "interval_seconds": {"desc": "回传间隔秒数", "type": "edit"},
    "endpoint": {"desc": "AIQuantAgent 本地接口", "type": "edit"},
}


def safe_text(value, limit=120):
    try:
        text = str(value)
    except Exception:
        text = repr(value)
    text = text.replace("\r", " ").replace("\n", " ")
    if len(text) > limit:
        return text[:limit] + "..."
    return text


def to_plain(value, depth=0):
    if depth > 5:
        return safe_text(value)
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            result[safe_text(key, 80)] = to_plain(item, depth + 1)
        return result
    if isinstance(value, (list, tuple, set)):
        return [to_plain(item, depth + 1) for item in list(value)[:200]]
    if hasattr(value, "to_dict"):
        try:
            return to_plain(value.to_dict(orient="records"), depth + 1)
        except Exception:
            try:
                return to_plain(value.to_dict(), depth + 1)
            except Exception:
                pass
    return safe_text(value)


def dict_values_as_rows(value, limit=200):
    plain = to_plain(value)
    if isinstance(plain, dict):
        rows = []
        for key, item in plain.items():
            if isinstance(item, dict):
                row = dict(item)
                row.setdefault("key", key)
                rows.append(row)
            elif isinstance(item, list):
                for subitem in item:
                    if isinstance(subitem, dict):
                        row = dict(subitem)
                        row.setdefault("key", key)
                        rows.append(row)
                    else:
                        rows.append({"key": key, "value": subitem})
            else:
                rows.append({"key": key, "value": item})
        return rows[:limit]
    if isinstance(plain, list):
        return plain[:limit]
    return []


def get_xd():
    return globals().get("xd")


def build_snapshot():
    errors = []
    xd_obj = get_xd()

    def get_attr(name, default):
        if xd_obj is None:
            errors.append("ths_api 未暴露 xd 对象")
            return default
        try:
            return getattr(xd_obj, name)
        except Exception as exc:
            errors.append("读取 %s 失败：%s: %s" % (name, type(exc).__name__, exc))
            return default

    money = get_attr("g_money", {})
    position = get_attr("g_position", {})
    order = get_attr("g_order", {})
    fullorder = get_attr("g_fullorder", {})
    ordersum = get_attr("g_ordersum", {})
    userdata = get_attr("g_userdata", {})

    api_flags = {
        "has_xd": xd_obj is not None,
        "has_cmd": bool(xd_obj is not None and hasattr(xd_obj, "cmd")),
        "has_wait_update": bool(xd_obj is not None and hasattr(xd_obj, "wait_update")),
        "has_get_order_from_htbh": bool(xd_obj is not None and hasattr(xd_obj, "get_order_from_htbh")),
        "readonly_only": True,
        "order_functions_not_called": True,
    }

    return {
        "bridge_version": "v1.4.0-yh-readonly-bridge",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "runtime": {
            "python": sys.version,
            "platform": platform.platform(),
            "cwd": os.getcwd(),
        },
        "api_flags": api_flags,
        "account": to_plain(money),
        "positions": dict_values_as_rows(position),
        "orders": dict_values_as_rows(order),
        "full_orders": dict_values_as_rows(fullorder),
        "order_sum": to_plain(ordersum),
        "users": to_plain(userdata),
        "errors": errors,
        "message": "只读桥接回传完成；没有调用 xd.cmd/buy/sell/cancel。",
    }


def post_json(payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib_request.Request(
        ENDPOINT,
        data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        req.get_method = lambda: "POST"
    except Exception:
        pass
    response = urllib_request.urlopen(req, timeout=8)
    return response.read().decode("utf-8", errors="replace")


def save_local(payload, error_text):
    payload = dict(payload)
    payload["post_error"] = error_text
    path = os.path.abspath("aiquant_yh_bridge_last.json")
    with open(path, "w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)
    return path


def run_once():
    payload = build_snapshot()
    try:
        reply = post_json(payload)
        print("AIQuantAgent 只读桥接已回传", reply[:160])
    except Exception:
        saved = save_local(payload, traceback.format_exc())
        print("AIQuantAgent 只读桥接回传失败，已保存：", saved)


def init():
    print("AIQuantAgent 只读桥接启动。此脚本只读取资金、持仓、委托数据，不调用下单或撤单。")


def main():
    try:
        interval = int(dict_params.get("interval_seconds", INTERVAL_SECONDS))
    except Exception:
        interval = INTERVAL_SECONDS
    while True:
        run_once()
        time.sleep(max(1, interval))


if __name__ == "__main__":
    init()
    main()
