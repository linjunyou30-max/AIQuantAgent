from __future__ import annotations

from pathlib import Path


target = (
    Path("C:/")
    / "\u540c\u82b1\u987a\u8fdc\u822a\u7248"
    / "transaction"
    / "script"
    / "\u6211\u7684\u7b56\u7565"
    / "AIQuantAgent\u53ea\u8bfb\u6865\u63a5.py"
)

text = target.read_text(encoding="utf-8")
print(target)
print("exists", target.exists())
print("has_agent", "AIQuantAgent" in text)
print("has_readonly_cn", "\u53ea\u8bfb\u6865\u63a5" in text)
print("has_cmd_reference", "xd.cmd" in text)
print("first_line", text.splitlines()[0] if text.splitlines() else "")
