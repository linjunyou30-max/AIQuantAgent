import importlib.util
import json
import os
import platform
import socket
import sys
import time
import traceback

try:
    import urllib.request as urllib_request
except ImportError:
    import urllib2 as urllib_request


AI_QUANT_AGENT_ENDPOINT = "http://127.0.0.1:8765/api/adapter/yh-probe"

KEYWORDS = {
    "account": ["account", "asset", "balance", "fund", "cash", "capital"],
    "position": ["position", "holding", "stock_position", "portfolio"],
    "orders": ["order", "entrust", "commission"],
    "trades": ["trade", "deal", "fill", "transaction"],
    "quote": ["quote", "market", "tick", "level2", "l2", "snapshot"],
    "submit_order": ["buy", "sell", "order_stock", "entrust", "submit"],
    "cancel": ["cancel", "withdraw", "cancel_order"],
}

MODULES_TO_CHECK = [
    "numpy",
    "pandas",
    "requests",
    "talib",
    "matplotlib",
    "sklearn",
    "xtquant",
    "easytrader",
    "pywinauto",
    "PIL",
    "cv2",
]


def safe_repr(value, limit=120):
    try:
        text = repr(value)
    except Exception as exc:
        text = "<repr failed: %s>" % type(exc).__name__
    text = text.replace("\r", " ").replace("\n", " ")
    return text[:limit]


def describe_object(name, value):
    info = {
        "name": name,
        "type": type(value).__name__,
        "module": getattr(type(value), "__module__", ""),
        "repr": safe_repr(value),
        "callable": callable(value),
        "attributes": [],
    }
    try:
        attrs = [item for item in dir(value) if not item.startswith("_")]
        hits = []
        for attr in attrs:
            low = attr.lower()
            if any(keyword in low for words in KEYWORDS.values() for keyword in words):
                hits.append(attr)
        info["attributes"] = sorted(hits)[:40]
    except Exception:
        pass
    return info


def classify_name(name):
    low = name.lower()
    matched = []
    for group, words in KEYWORDS.items():
        if any(word in low for word in words):
            matched.append(group)
    return matched


def build_report():
    globals_ref = globals()
    try:
        caller = sys._getframe(1).f_globals
        globals_ref = {**caller, **globals_ref}
    except Exception:
        pass

    modules = {}
    for name in MODULES_TO_CHECK:
        modules[name] = importlib.util.find_spec(name) is not None

    candidates = []
    capabilities = {key: [] for key in KEYWORDS}
    for name, value in sorted(globals_ref.items()):
        if name.startswith("__"):
            continue
        groups = classify_name(name)
        if not groups:
            continue
        info = describe_object(name, value)
        info["groups"] = groups
        candidates.append(info)
        for group in groups:
            capabilities[group].append(name)

    for module_name, module in sorted(sys.modules.items()):
        if not module or module_name.startswith("_"):
            continue
        groups = classify_name(module_name)
        if not groups:
            continue
        info = describe_object(module_name, module)
        info["groups"] = groups
        candidates.append(info)
        for group in groups:
            capabilities[group].append(module_name)

    return {
        "probe_version": "v1.3.0-yh-python-readonly-probe",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "message": "YH Python probe finished. This probe did not submit orders or call buy/sell/cancel functions.",
        "python": {
            "version": sys.version,
            "executable": sys.executable,
            "platform": platform.platform(),
            "cwd": os.getcwd(),
            "hostname": socket.gethostname(),
            "path_head": sys.path[:8],
        },
        "modules": modules,
        "capabilities": {key: sorted(set(value))[:30] for key, value in capabilities.items()},
        "candidates": candidates[:120],
    }


def post_report(report):
    body = json.dumps(report, ensure_ascii=False).encode("utf-8")
    req = urllib_request.Request(
        AI_QUANT_AGENT_ENDPOINT,
        data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        req.get_method = lambda: "POST"
    except Exception:
        pass
    response = urllib_request.urlopen(req, timeout=8)
    return response.read().decode("utf-8", errors="replace")


def save_report(report, error=None):
    if error:
        report = dict(report)
        report["post_error"] = error
    path = os.path.abspath("yh_probe_result.json")
    with open(path, "w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
    return path


if __name__ == "__main__":
    result = build_report()
    try:
        reply = post_report(result)
        print("AIQuantAgent probe uploaded.")
        print(reply[:500])
    except Exception:
        error_text = traceback.format_exc()
        saved = save_report(result, error_text)
        print("AIQuantAgent probe could not upload. Saved local report:")
        print(saved)
