from __future__ import annotations

from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tools" / "yh_readonly_bridge.py"

THS_ROOT = Path("C:/") / "\u540c\u82b1\u987a\u8fdc\u822a\u7248"
TARGET_DIR = THS_ROOT / "transaction" / "script" / "\u6211\u7684\u7b56\u7565"
TARGET = TARGET_DIR / "AIQuantAgent\u53ea\u8bfb\u6865\u63a5.py"


def main() -> None:
    if not SOURCE.exists():
        raise FileNotFoundError(SOURCE)
    TARGET_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SOURCE, TARGET)
    text = TARGET.read_text(encoding="utf-8")
    if "AIQuantAgent" not in text or "readonly" not in text:
        raise RuntimeError("copy verification failed")
    print(TARGET)


if __name__ == "__main__":
    main()
