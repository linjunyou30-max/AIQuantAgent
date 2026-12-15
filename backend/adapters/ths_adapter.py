from __future__ import annotations

import importlib.util
import json
import platform
import re
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

from .base import AdapterStatus, TradingAdapter


def hidden_subprocess_flags() -> int:
    if platform.system().lower() != "windows":
        return 0
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


THS_PROCESS_KEYWORDS = [
    "happ",
    "hexin",
    "xiadan",
    "ths",
    "同花顺",
    "同花顺远航",
    "远航",
    "核新",
]

MAPPING_TARGETS = [
    {"key": "login", "name": "登录状态", "required": True, "detail": "确认同花顺交易客户端已登录券商账号"},
    {"key": "account", "name": "资金账户", "required": True, "detail": "读取总资产、可用资金、冻结资金和持仓市值"},
    {"key": "positions", "name": "持仓表格", "required": True, "detail": "读取证券代码、名称、数量、可用数量、成本价和盈亏"},
    {"key": "orders", "name": "当日委托", "required": True, "detail": "读取委托时间、代码、方向、数量、价格和状态"},
    {"key": "fills", "name": "当日成交", "required": True, "detail": "读取成交时间、代码、方向、数量和价格"},
    {"key": "cancel", "name": "可撤委托", "required": False, "detail": "后续实盘前必须验证撤单入口，但 v1.0 不执行撤单"},
]

CONTROL_TARGET_KEYWORDS = {
    "login": ["登录", "已登录", "资金账号", "客户号", "账号", "账户"],
    "account": ["总资产", "可用资金", "可取资金", "冻结资金", "资金余额", "持仓市值", "资产"],
    "positions": ["持仓", "证券代码", "证券名称", "股票余额", "可用股份", "成本价", "盈亏"],
    "orders": ["当日委托", "委托", "买卖方向", "委托价格", "委托数量", "状态说明"],
    "fills": ["当日成交", "成交", "成交价格", "成交数量", "成交金额", "成交编号"],
    "cancel": ["撤单", "可撤", "撤销", "撤委托"],
}

TARGET_NAME_BY_KEY = {item["key"]: item["name"] for item in MAPPING_TARGETS}

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
OCR_CAPTURE_DIR = DATA_DIR / "ocr_captures"
OCR_REPORT_PATH = DATA_DIR / "ths_ocr_report.json"
TESSDATA_DIR = ROOT / "runtime" / "tessdata"

OCR_REGIONS = [
    {"key": "account", "name": "资金摘要", "x": 170, "y": 72, "width": 720, "height": 150},
    {"key": "positions", "name": "资金股份持仓表", "x": 185, "y": 230, "width": 900, "height": 330},
    {"key": "left_nav", "name": "左侧查询导航", "x": 0, "y": 75, "width": 180, "height": 500},
]

OCR_PAGE_DEFINITIONS = {
    "funds": {"label": "资金股份", "state": "funds_page"},
    "orders": {"label": "当日委托", "state": "orders_page"},
    "fills": {"label": "当日成交", "state": "fills_page"},
}
OCR_CAPTURE_HISTORY_LIMIT = 20


def normalize_expected_ocr_page(value) -> str | None:
    page = str(value or "").strip().lower()
    if not page:
        return None
    if page not in OCR_PAGE_DEFINITIONS:
        raise ValueError("expected_page 只允许 funds、orders 或 fills")
    return page


def build_ocr_capture_intent(expected_page: str | None, actual_state: str | None) -> dict:
    expected_page = normalize_expected_ocr_page(expected_page)
    actual_page = next(
        (key for key, item in OCR_PAGE_DEFINITIONS.items() if item["state"] == actual_state),
        None,
    )
    expected = OCR_PAGE_DEFINITIONS.get(expected_page) if expected_page else None
    actual = OCR_PAGE_DEFINITIONS.get(actual_page) if actual_page else None
    matched = None if expected_page is None else actual_state == expected["state"]
    return {
        "expected_page": expected_page,
        "expected_state": expected["state"] if expected else None,
        "expected_label": expected["label"] if expected else "自动识别当前页",
        "actual_page": actual_page,
        "actual_state": actual_state or "unknown",
        "actual_label": actual["label"] if actual else "未知页面",
        "matched": matched,
    }


def merge_ocr_snapshot(
    previous_snapshots: dict,
    current_snapshot: dict,
    actual_state: str,
    expected_page: str | None,
    allow_update: bool = True,
) -> tuple[dict, str | None]:
    snapshots = dict(previous_snapshots or {})
    intent = build_ocr_capture_intent(expected_page, actual_state)
    if not allow_update or not intent["actual_page"] or intent["matched"] is False:
        return snapshots, None
    snapshot_key = str(intent["actual_page"])
    snapshots[snapshot_key] = current_snapshot
    return snapshots, snapshot_key


def prepend_ocr_capture_attempt(history: list, attempt: dict) -> list:
    previous = [item for item in (history or []) if isinstance(item, dict)]
    return [attempt, *previous][:OCR_CAPTURE_HISTORY_LIMIT]


def _default_ocr_report() -> dict:
    return {
        "provider": "ths_window_ocr",
        "label": "同花顺交易窗口只读识别",
        "scan_state": "not_run",
        "read_state": "not_run",
        "updated_at": None,
        "message": "尚未执行同花顺交易窗口截图识别。",
        "can_trade": False,
        "read_only": True,
        "ocr_available": False,
        "ocr_engine": None,
        "ocr_detail": None,
        "window": {},
        "screenshot": None,
        "regions": [],
        "texts": {},
        "account": {},
        "positions": [],
        "orders": [],
        "fills": [],
        "snapshots": {},
        "capture_intent": {},
        "capture_history": [],
        "checks": [],
        "errors": [],
    }


class ThsAdapter(TradingAdapter):
    name = "ths"
    label = "同花顺客户端"

    def __init__(self, config: dict):
        self.config = config

    def _windows_processes(self) -> list[str]:
        if platform.system().lower() != "windows":
            return []
        try:
            result = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                encoding="gbk",
                errors="ignore",
                timeout=5,
                creationflags=hidden_subprocess_flags(),
            )
        except Exception:
            return []
        names = []
        for line in result.stdout.splitlines():
            first = line.split(",", 1)[0].strip().strip('"')
            if first:
                names.append(first)
        return names

    def _windows_process_entries(self) -> list[dict]:
        if platform.system().lower() != "windows":
            return []
        try:
            result = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                encoding="gbk",
                errors="ignore",
                timeout=5,
                creationflags=hidden_subprocess_flags(),
            )
        except Exception:
            return []
        entries = []
        for line in result.stdout.splitlines():
            parts = [part.strip().strip('"') for part in line.split(",")]
            if len(parts) < 2:
                continue
            name = parts[0]
            try:
                pid = int(parts[1])
            except ValueError:
                continue
            if name:
                entries.append({"pid": pid, "name": name})
        return entries

    def _matched_process_ids(self) -> set[int]:
        ids = set()
        for item in self._windows_process_entries():
            name = str(item.get("name") or "")
            if any(keyword.lower() in name.lower() for keyword in THS_PROCESS_KEYWORDS):
                ids.add(int(item["pid"]))
        return ids

    def _visible_windows(self) -> list[dict]:
        if platform.system().lower() != "windows":
            return []
        script = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "$OutputEncoding = [System.Text.Encoding]::UTF8; "
            "Get-Process | "
            "Where-Object { $_.MainWindowTitle -and $_.MainWindowTitle.Trim().Length -gt 0 } | "
            "Select-Object Id,ProcessName,MainWindowTitle | "
            "ConvertTo-Json -Depth 3"
        )
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", script],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=6,
                creationflags=hidden_subprocess_flags(),
            )
        except Exception:
            return []
        raw = result.stdout.strip()
        if not raw:
            return []
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return []
        if isinstance(payload, dict):
            payload = [payload]
        windows = []
        for item in payload:
            title = str(item.get("MainWindowTitle") or "").strip()
            name = str(item.get("ProcessName") or "").strip()
            pid = item.get("Id")
            if title and name:
                windows.append({"pid": pid, "process": name, "title": title})
        return windows

    def _ocr_engine_status(self) -> tuple[bool, str | None, str]:
        tesseract = shutil.which("tesseract")
        if not tesseract:
            for candidate in (
                Path("C:/Program Files/Tesseract-OCR/tesseract.exe"),
                Path("C:/Program Files (x86)/Tesseract-OCR/tesseract.exe"),
            ):
                if candidate.exists():
                    tesseract = str(candidate)
                    break
        if tesseract:
            langs = []
            if TESSDATA_DIR.exists():
                langs = sorted(path.stem for path in TESSDATA_DIR.glob("*.traineddata"))
            lang_note = f"，语言包：{','.join(langs)}" if langs else ""
            return True, "tesseract", f"{tesseract}{lang_note}"
        return False, None, "未检测到 tesseract OCR。当前版本可截图和切图，但不能自动识别文字。"

    def read_ocr_report(self) -> dict:
        if not OCR_REPORT_PATH.exists():
            return _default_ocr_report()
        try:
            payload = json.loads(OCR_REPORT_PATH.read_text(encoding="utf-8"))
        except Exception:
            return _default_ocr_report()
        if not isinstance(payload, dict):
            return _default_ocr_report()
        result = _default_ocr_report()
        result.update(payload)
        return result

    def _find_automation_windows(self, max_windows: int = 8) -> tuple[list[tuple[str, object]], list[str]]:
        matched_windows = self.window_scan().get("matched_windows", [])
        matched_pids = self._matched_process_ids()
        for item in matched_windows:
            if str(item.get("pid") or "").isdigit() and any(
                keyword.lower() in str(item.get("process") or "").lower()
                for keyword in THS_PROCESS_KEYWORDS
            ):
                matched_pids.add(int(item["pid"]))
        process_name_by_pid = {int(item["pid"]): str(item.get("name") or "").lower() for item in self._windows_process_entries()}
        status = self.status().to_dict()
        for name in status.get("detail", {}).get("process_matches", []):
            # Process names are useful when visible titles are empty, but pids still come from pywinauto.
            if name:
                pass
        wrappers = []
        errors = []
        seen = set()
        try:
            from pywinauto import Desktop
        except Exception as exc:
            return [], [f"pywinauto:{type(exc).__name__}: {exc}"]

        for backend in ("uia", "win32"):
            try:
                desktop = Desktop(backend=backend)
                backend_windows = []
                for win in desktop.windows():
                    try:
                        title = win.window_text()
                        pid = int(win.process_id())
                        handle = int(getattr(win, "handle", 0) or 0)
                        class_name = self._redact_control_text(win.friendly_class_name())
                    except Exception:
                        continue
                    is_match = pid in matched_pids
                    if not is_match:
                        continue
                    key = (backend, handle or pid, title)
                    if key in seen:
                        continue
                    seen.add(key)
                    process_name = process_name_by_pid.get(pid, "")
                    if "xiadan" not in process_name:
                        continue
                    if "xiadan.exe" in process_name:
                        process_priority = 0
                    elif "xiadan-plus" in process_name:
                        process_priority = 1
                    elif "happ" in process_name:
                        process_priority = 4
                    else:
                        process_priority = 8
                    title_priority = 0 if any(keyword in title for keyword in ("中信", "交易", "股票交易", "网上股票")) else 1
                    size_priority = 0
                    try:
                        rect = win.rectangle()
                        size_priority = -int((rect.right - rect.left) * (rect.bottom - rect.top))
                    except Exception:
                        pass
                    backend_windows.append((process_priority, title_priority, size_priority, win))
                backend_windows.sort(key=lambda item: (item[0], item[1], item[2]))
                wrappers.extend((backend, win) for _process_priority, _title_priority, _size, win in backend_windows[:max_windows])
            except Exception as exc:
                errors.append(f"{backend}:{type(exc).__name__}: {exc}")
        return wrappers[:max_windows], errors

    def _capture_window_image(self):
        wrappers, errors = self._find_automation_windows()
        last_error = None
        for backend, win in wrappers:
            try:
                try:
                    win.set_focus()
                    time.sleep(0.25)
                except Exception:
                    pass
                image = win.capture_as_image()
                rect = win.rectangle()
                if image is None:
                    try:
                        from PIL import ImageGrab

                        image = ImageGrab.grab(bbox=(int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)))
                    except Exception as grab_exc:
                        raise RuntimeError(f"pywinauto 截图为空，PIL 备用截图失败：{grab_exc}") from grab_exc
                if image is None:
                    raise RuntimeError("窗口截图返回空图")
                if getattr(image, "width", 0) < 20 or getattr(image, "height", 0) < 20:
                    raise RuntimeError(f"窗口截图尺寸异常：{getattr(image, 'width', 0)}x{getattr(image, 'height', 0)}")
                if self._image_is_nearly_blank(image):
                    raise RuntimeError("窗口截图接近纯黑，可能被渲染层或遮挡保护拦截")
                return image, {
                    "backend": backend,
                    "pid": int(win.process_id()),
                    "title": self._redact_control_text(win.window_text()),
                    "class_name": self._redact_control_text(win.friendly_class_name()),
                    "rectangle": {
                        "left": int(rect.left),
                        "top": int(rect.top),
                        "right": int(rect.right),
                        "bottom": int(rect.bottom),
                    },
                }
            except Exception as exc:
                last_error = exc
        try:
            image, payload = self._capture_xiadan_by_win32()
            return image, payload
        except Exception as win32_exc:
            last_error = win32_exc if last_error is None else last_error
        reason = f"{type(last_error).__name__}: {last_error}" if last_error else "; ".join(errors)
        raise RuntimeError(f"交易窗口截图失败：{reason or '未找到可截图的 xiadan 交易窗口'}")

    def _capture_xiadan_by_win32(self):
        try:
            import win32con
            import win32gui
            import win32process
            from PIL import ImageGrab
        except Exception as exc:
            raise RuntimeError(f"Win32 截图依赖不可用：{exc}") from exc

        process_names = {int(item["pid"]): str(item.get("name") or "").lower() for item in self._windows_process_entries()}
        target_pids = {pid for pid, name in process_names.items() if "xiadan" in name}
        if not target_pids:
            raise RuntimeError("未发现 xiadan 交易进程 PID")

        handles = []

        def enum_handler(hwnd, _extra):
            try:
                _thread_id, pid = win32process.GetWindowThreadProcessId(hwnd)
                if pid not in target_pids:
                    return
                rect = win32gui.GetWindowRect(hwnd)
                width = rect[2] - rect[0]
                height = rect[3] - rect[1]
                if width < 200 or height < 150:
                    return
                title = win32gui.GetWindowText(hwnd)
                class_name = win32gui.GetClassName(hwnd)
                visible = bool(win32gui.IsWindowVisible(hwnd))
                handles.append(
                    {
                        "hwnd": hwnd,
                        "pid": pid,
                        "title": title,
                        "class_name": class_name,
                        "rect": rect,
                        "visible": visible,
                        "area": width * height,
                    }
                )
            except Exception:
                return

        win32gui.EnumWindows(enum_handler, None)
        if not handles:
            raise RuntimeError("未枚举到 xiadan 可截图窗口")
        handles.sort(key=lambda item: (not item["visible"], -item["area"]))
        last_error = None
        for item in handles:
            try:
                hwnd = item["hwnd"]
                try:
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    win32gui.SetForegroundWindow(hwnd)
                    time.sleep(0.35)
                except Exception:
                    pass
                left, top, right, bottom = win32gui.GetWindowRect(hwnd)
                image = ImageGrab.grab(bbox=(left, top, right, bottom))
                if image is None or image.width < 20 or image.height < 20:
                    raise RuntimeError("Win32 截图返回空图")
                if self._image_is_nearly_blank(image):
                    raise RuntimeError("Win32 截图接近纯黑")
                return image, {
                    "backend": "win32_handle",
                    "pid": item["pid"],
                    "title": self._redact_control_text(item["title"]) or "网上股票交易系统5.0",
                    "class_name": self._redact_control_text(item["class_name"]),
                    "rectangle": {"left": int(left), "top": int(top), "right": int(right), "bottom": int(bottom)},
                }
            except Exception as exc:
                last_error = exc
        raise RuntimeError(f"Win32 交易窗口截图失败：{type(last_error).__name__}: {last_error}")

    def _image_is_nearly_blank(self, image) -> bool:
        try:
            sample = image.convert("L").resize((64, 64))
            extrema = sample.getextrema()
            if not extrema:
                return True
            low, high = extrema
            if high - low < 4:
                return True
            histogram = sample.histogram()
            dark_pixels = sum(histogram[:8])
            return dark_pixels / float(sample.width * sample.height) > 0.98
        except Exception:
            return False

    def _preprocess_ocr_crop(self, image, key: str):
        try:
            from PIL import Image, ImageEnhance, ImageFilter, ImageOps

            scale = 3 if key in {"account", "positions"} else 2
            resample = getattr(getattr(Image, "Resampling", object), "LANCZOS", Image.LANCZOS)
            prepared = image.convert("RGB").resize((image.width * scale, image.height * scale), resample)
            prepared = ImageOps.grayscale(prepared)
            prepared = ImageOps.autocontrast(prepared)
            prepared = ImageEnhance.Contrast(prepared).enhance(1.8)
            prepared = ImageEnhance.Sharpness(prepared).enhance(1.6)
            return prepared.filter(ImageFilter.SHARPEN)
        except Exception:
            return image

    def _run_tesseract(self, image_path: Path, lang: str = "chi_sim+eng", psm: str = "6") -> str:
        tesseract = shutil.which("tesseract")
        if not tesseract:
            for candidate in (
                Path("C:/Program Files/Tesseract-OCR/tesseract.exe"),
                Path("C:/Program Files (x86)/Tesseract-OCR/tesseract.exe"),
            ):
                if candidate.exists():
                    tesseract = str(candidate)
                    break
        if not tesseract:
            return ""
        if TESSDATA_DIR.exists():
            available_langs = {path.stem for path in TESSDATA_DIR.glob("*.traineddata")}
            requested = [item for item in lang.split("+") if item in available_langs]
            lang = "+".join(requested or ["eng"])
            tessdata_args = ["--tessdata-dir", str(TESSDATA_DIR)]
        else:
            tessdata_args = []
        try:
            result = subprocess.run(
                [tesseract, str(image_path), "stdout", "-l", lang, *tessdata_args, "--psm", psm],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=12,
                creationflags=hidden_subprocess_flags(),
            )
        except Exception:
            return ""
        return result.stdout.strip()

    def _best_ocr_text(self, image_path: Path) -> tuple[str, str]:
        text = self._run_tesseract(image_path, psm="6")
        mode = "psm6"
        if len(text.strip()) < 20:
            alt = self._run_tesseract(image_path, psm="11")
            if len(alt.strip()) > len(text.strip()):
                text = alt
                mode = "psm11"
        return text, mode

    def _parse_number(self, value: str):
        if value is None:
            return None
        cleaned = re.sub(r"[,\s元%]", "", str(value))
        cleaned = cleaned.replace("＋", "+").replace("－", "-")
        match = re.search(r"[-+]?\d+(?:\.\d+)?", cleaned)
        if not match:
            return None
        try:
            return float(match.group(0))
        except ValueError:
            return None

    def _extract_account_from_text(self, text: str) -> dict:
        fields = {
            "资金余额": "cash",
            "可取金额": "withdrawable_cash",
            "可用金额": "available_cash",
            "总资产": "total_asset",
            "股票市值": "market_value",
            "冻结金额": "frozen_cash",
            "持仓盈亏": "position_pnl",
            "当日盈亏": "daily_pnl",
            "当日盈亏比": "daily_pnl_ratio",
        }
        account = {"account_id": "--", "currency": "CNY"}
        compact = re.sub(r"\s+", " ", text or "")
        for label, key in fields.items():
            pattern = rf"{label}\s*[:：]?\s*([-+]?\d+(?:,\d{{3}})*(?:\.\d+)?)"
            match = re.search(pattern, compact)
            if match:
                account[key] = self._parse_number(match.group(1))
        return account

    def _extract_positions_from_text(self, text: str) -> list[dict]:
        positions = []
        for line in (text or "").splitlines():
            normalized = re.sub(r"\s+", " ", line.strip())
            if not normalized or "证券代码" in normalized:
                continue
            code_match = re.search(r"\b(\d{6})\b", normalized)
            if not code_match:
                continue
            code = code_match.group(1)
            tail = normalized[code_match.end() :].strip(" |")
            tokens = [item for item in re.split(r"[|\s]+", tail) if item]
            number_pattern = re.compile(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?")
            first_number = next(
                (index for index, item in enumerate(tokens) if number_pattern.fullmatch(item)),
                None,
            )
            if first_number is None or first_number == 0:
                continue
            name = "".join(tokens[:first_number]).strip("|=:：")
            numeric_tokens = [item for item in tokens[first_number:] if number_pattern.fullmatch(item)]
            if not name or len(numeric_tokens) < 7:
                continue
            numbers = [self._parse_number(item) for item in numeric_tokens]
            if any(item is None for item in numbers):
                continue
            balance = int(float(numbers[0]))
            quantity = int(float(numbers[1]))
            available = int(float(numbers[2]))
            frozen = int(float(numbers[3]))
            cost_price = float(numbers[4])
            last_price = float(numbers[5])
            pnl = float(numbers[6])
            if (
                min(balance, quantity, available, frozen) < 0
                or quantity > balance
                or available > quantity
                or frozen > balance
                or cost_price < 0
                or last_price < 0
            ):
                continue
            position = {
                "code": code,
                "name": name,
                "balance": balance,
                "quantity": quantity,
                "available": available,
                "frozen": frozen,
                "cost_price": cost_price,
                "last_price": last_price,
                "pnl": pnl,
                "pnl_ratio": float(numbers[7]) if len(numbers) > 7 else None,
                "daily_pnl": float(numbers[8]) if len(numbers) > 8 else None,
                "raw_text": normalized,
            }
            positions.append(position)
        return positions[:50]

    def _extract_orders_from_text(self, text: str) -> list[dict]:
        orders = []
        for line in (text or "").splitlines():
            normalized = re.sub(r"\s+", " ", line.strip())
            if not normalized or "证券代码" in normalized:
                continue
            code_match = re.search(r"\b(\d{6})\b", normalized)
            if not code_match:
                continue
            numbers = re.findall(r"[-+]?\d+(?:\.\d+)?", normalized)
            direction = "买入" if "买" in normalized else ("卖出" if "卖" in normalized else "--")
            status = "--"
            for word in ("已报", "已成", "部成", "废单", "已撤", "待报", "未报", "可撤"):
                if word in normalized:
                    status = word
                    break
            orders.append(
                {
                    "time": next((item for item in re.findall(r"\b\d{2}:\d{2}:\d{2}\b", normalized)), "--"),
                    "code": code_match.group(1),
                    "name": "--",
                    "direction": direction,
                    "quantity": int(float(numbers[1])) if len(numbers) > 1 else None,
                    "price": float(numbers[2]) if len(numbers) > 2 else None,
                    "status": status,
                    "raw_text": normalized,
                }
            )
        return orders[:80]

    def _extract_fills_from_text(self, text: str) -> list[dict]:
        fills = []
        for line in (text or "").splitlines():
            normalized = re.sub(r"\s+", " ", line.strip())
            if not normalized or "证券代码" in normalized:
                continue
            code_match = re.search(r"\b(\d{6})\b", normalized)
            if not code_match:
                continue
            numbers = re.findall(r"[-+]?\d+(?:\.\d+)?", normalized)
            fills.append(
                {
                    "time": next((item for item in re.findall(r"\b\d{2}:\d{2}:\d{2}\b", normalized)), "--"),
                    "code": code_match.group(1),
                    "name": "--",
                    "direction": "买入" if "买" in normalized else ("卖出" if "卖" in normalized else "--"),
                    "quantity": int(float(numbers[1])) if len(numbers) > 1 else None,
                    "price": float(numbers[2]) if len(numbers) > 2 else None,
                    "raw_text": normalized,
                }
            )
        return fills[:80]

    def _ocr_field_checks(self, report: dict, account: dict, positions: list[dict], texts: dict) -> dict:
        page_detection = report.get("page_detection") if isinstance(report.get("page_detection"), dict) else {}
        updated_at = report.get("updated_at")
        try:
            freshness_seconds = max(30, int(self.config.get("ocr_freshness_seconds", 120)))
        except (TypeError, ValueError):
            freshness_seconds = 120
        age_seconds = None
        data_fresh = False
        if updated_at:
            try:
                age_seconds = round((datetime.now() - datetime.strptime(updated_at, "%Y-%m-%d %H:%M:%S")).total_seconds())
                data_fresh = age_seconds <= freshness_seconds
            except Exception:
                age_seconds = None
        required_account = {
            "available_cash": "可用资金",
            "total_asset": "总资产",
        }
        optional_account = {
            "cash": "资金余额",
            "market_value": "股票市值",
            "frozen_cash": "冻结金额",
        }
        missing_required = [label for key, label in required_account.items() if account.get(key) is None]
        missing_optional = [label for key, label in optional_account.items() if account.get(key) is None]
        position_text = str(texts.get("positions") or "")
        compact_position = re.sub(r"\s+", "", position_text)
        has_position_headers = all(item in compact_position for item in ("证券代码", "证券名称")) and any(
            item in compact_position for item in ("实际数量", "股份余额", "可用股份", "可用数量")
        )
        has_valid_positions = bool(positions) and all(
            str(item.get("code") or "").isdigit()
            and len(str(item.get("code") or "")) == 6
            and item.get("quantity") is not None
            and item.get("available") is not None
            and item.get("cost_price") is not None
            and item.get("last_price") is not None
            for item in positions
        )
        positions_channel_ready = page_detection.get("state") == "funds_page" and (
            has_position_headers or has_valid_positions
        )
        return {
            "account_fields_ready": not missing_required,
            "missing_account_fields": missing_required,
            "missing_optional_account_fields": missing_optional,
            "account_field_count": sum(1 for key in required_account | optional_account if account.get(key) is not None),
            "data_fresh": data_fresh,
            "age_seconds": age_seconds,
            "freshness_threshold_seconds": freshness_seconds,
            "positions_channel_ready": positions_channel_ready,
            "position_count": len(positions),
            "orders_channel_ready": False,
            "order_count": 0,
            "page_state": page_detection.get("state") or "unknown",
            "position_headers_ready": has_position_headers,
            "position_rows_valid": has_valid_positions,
        }

    def _detect_ocr_page(self, texts: dict) -> dict:
        combined = "\n".join(str(value or "") for value in texts.values())
        compact = re.sub(r"\s+", "", combined)
        funds_signals = ["资金余额", "可用金额", "总资产", "资金股份", "证券代码", "证券名称", "股份余额"]
        order_signals = ["当日委托", "委托时间", "委托价格", "委托数量", "合同编号", "状态说明", "撤单"]
        fill_signals = ["当日成交", "成交时间", "成交价格", "成交数量", "成交金额", "成交编号"]
        wrong_page_signals = ["基础信息", "信息修改", "风险揭示书", "风险承受能力", "股东信息查询"]
        funds_hits = [item for item in funds_signals if item in compact]
        order_hits = [item for item in order_signals if item in compact]
        fill_hits = [item for item in fill_signals if item in compact]
        wrong_hits = [item for item in wrong_page_signals if item in compact]
        if len(fill_hits) >= 2:
            return {"state": "fills_page", "hits": fill_hits, "wrong_hits": wrong_hits}
        if len(order_hits) >= 2:
            return {"state": "orders_page", "hits": order_hits, "wrong_hits": wrong_hits}
        if len(funds_hits) >= 2:
            return {"state": "funds_page", "hits": funds_hits, "wrong_hits": wrong_hits}
        if wrong_hits and not funds_hits:
            return {"state": "wrong_page", "hits": funds_hits, "wrong_hits": wrong_hits}
        return {"state": "unknown", "hits": funds_hits, "wrong_hits": wrong_hits}

    def ocr_scan(self, scan_now: bool = False, expected_page: str | None = None) -> dict:
        expected_page = normalize_expected_ocr_page(expected_page)
        if not scan_now:
            report = self.read_ocr_report()
            available, engine, message = self._ocr_engine_status()
            report["ocr_available"] = available
            report["ocr_engine"] = engine
            report["ocr_detail"] = message
            if report.get("scan_state") == "not_run":
                report["message"] = "尚未执行截图识别。请打开同花顺交易窗口的“查询 -> 资金股份”页面后点击采集。"
            elif not available and report.get("scan_state") == "captured":
                report["message"] = message
            return report

        previous_report = self.read_ocr_report()
        previous_snapshots = previous_report.get("snapshots") if isinstance(previous_report.get("snapshots"), dict) else {}
        previous_history = previous_report.get("capture_history") if isinstance(previous_report.get("capture_history"), list) else []
        report = _default_ocr_report()
        requested_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        report["updated_at"] = requested_at
        report["snapshots"] = dict(previous_snapshots)
        report["capture_history"] = list(previous_history[:OCR_CAPTURE_HISTORY_LIMIT])
        report["capture_intent"] = build_ocr_capture_intent(expected_page, None)
        available, engine, engine_message = self._ocr_engine_status()
        report["ocr_available"] = available
        report["ocr_engine"] = engine
        report["ocr_detail"] = engine_message
        report["checks"] = [
            {"name": "只读模式", "status": "锁定", "detail": "OCR 采集只截图读取，不点击、不输入、不下单"},
            {"name": "OCR 引擎", "status": "通过" if available else "等待", "detail": engine_message},
        ]

        try:
            image, window_payload = self._capture_window_image()
        except Exception as exc:
            error_detail = str(exc).strip()
            message = (
                error_detail
                if error_detail.startswith("交易窗口截图失败")
                else f"交易窗口截图失败：{type(exc).__name__}: {error_detail}"
            )
            intent = build_ocr_capture_intent(expected_page, None)
            attempt = {
                **intent,
                "requested_at": requested_at,
                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "status": "capture_failed",
                "snapshot_updated": False,
                "message": message,
            }
            report.update(
                {
                    "scan_state": "capture_failed",
                    "read_state": "capture_failed",
                    "updated_at": attempt["updated_at"],
                    "message": message,
                    "errors": [str(exc)],
                    "capture_intent": intent,
                    "capture_history": prepend_ocr_capture_attempt(previous_history, attempt),
                }
            )
            for key in ("window", "screenshot"):
                if previous_report.get(key):
                    report[key] = previous_report[key]
            OCR_CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
            OCR_REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            return report

        OCR_CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        window_path = OCR_CAPTURE_DIR / f"ths_window_{stamp}.png"
        latest_path = OCR_CAPTURE_DIR / "latest_window.png"
        image.save(window_path)
        image.save(latest_path)
        report["window"] = window_payload
        report["screenshot"] = {
            "path": str(window_path),
            "url": f"/data/ocr_captures/{window_path.name}",
            "latest_url": "/data/ocr_captures/latest_window.png",
            "width": image.width,
            "height": image.height,
        }

        texts = {}
        regions = []
        for region in OCR_REGIONS:
            left = max(0, int(region["x"]))
            top = max(0, int(region["y"]))
            right = min(image.width, left + int(region["width"]))
            bottom = min(image.height, top + int(region["height"]))
            crop = image.crop((left, top, right, bottom))
            region_path = OCR_CAPTURE_DIR / f"ths_{region['key']}_{stamp}.png"
            latest_region_path = OCR_CAPTURE_DIR / f"latest_{region['key']}.png"
            enhanced_path = OCR_CAPTURE_DIR / f"ths_{region['key']}_ocr_{stamp}.png"
            latest_enhanced_path = OCR_CAPTURE_DIR / f"latest_{region['key']}_ocr.png"
            crop.save(region_path)
            crop.save(latest_region_path)
            enhanced = self._preprocess_ocr_crop(crop, region["key"])
            enhanced.save(enhanced_path)
            enhanced.save(latest_enhanced_path)
            if available:
                text, ocr_mode = self._best_ocr_text(enhanced_path)
                if len(text.strip()) < 20:
                    raw_text, raw_mode = self._best_ocr_text(region_path)
                    if len(raw_text.strip()) > len(text.strip()):
                        text = raw_text
                        ocr_mode = f"raw-{raw_mode}"
            else:
                text = ""
                ocr_mode = "unavailable"
            texts[region["key"]] = text
            regions.append(
                {
                    **region,
                    "path": str(region_path),
                    "enhanced_path": str(enhanced_path),
                    "url": f"/data/ocr_captures/{region_path.name}",
                    "latest_url": f"/data/ocr_captures/latest_{region['key']}.png",
                    "latest_enhanced_url": f"/data/ocr_captures/latest_{region['key']}_ocr.png",
                    "text_length": len(text),
                    "ocr_text": text[:1000],
                    "ocr_mode": ocr_mode,
                }
            )

        account = self._extract_account_from_text(texts.get("account", ""))
        positions = self._extract_positions_from_text(texts.get("positions", ""))
        page_detection = self._detect_ocr_page(texts)
        orders = self._extract_orders_from_text(texts.get("positions", ""))
        fills = self._extract_fills_from_text(texts.get("positions", ""))
        report["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        field_checks = self._ocr_field_checks({"updated_at": report.get("updated_at"), "page_detection": page_detection}, account, positions, texts)
        has_account = any(value is not None for key, value in account.items() if key not in {"account_id", "currency"})
        current_snapshot = {
            "updated_at": report.get("updated_at"),
            "page_detection": page_detection,
            "account": account,
            "positions": positions,
            "orders": orders,
            "fills": fills,
            "texts": texts,
            "field_checks": field_checks,
        }
        capture_intent = build_ocr_capture_intent(expected_page, page_detection["state"])
        snapshot_update_allowed = bool(
            available
            and (
                page_detection["state"] in {"orders_page", "fills_page"}
                or (
                    page_detection["state"] == "funds_page"
                    and field_checks["account_fields_ready"]
                    and field_checks["positions_channel_ready"]
                )
            )
        )
        snapshots, snapshot_key = merge_ocr_snapshot(
            previous_snapshots,
            current_snapshot,
            page_detection["state"],
            expected_page,
            allow_update=snapshot_update_allowed,
        )

        if available and expected_page and capture_intent["matched"] is False:
            scan_state = "page_mismatch"
            read_state = "page_mismatch"
            message = (
                f"本次要求采集“{capture_intent['expected_label']}”，"
                f"实际识别为“{capture_intent['actual_label']}”；未更新目标快照。"
            )
        elif available and page_detection["state"] == "orders_page":
            scan_state = "ready"
            read_state = "ready"
            message = f"已完成当日委托 OCR 识别：委托 {len(orders)} 条。"
        elif available and page_detection["state"] == "fills_page":
            scan_state = "ready"
            read_state = "ready"
            message = f"已完成当日成交 OCR 识别：成交 {len(fills)} 条。"
        elif (
            available
            and page_detection["state"] == "funds_page"
            and (has_account or positions)
            and field_checks["account_fields_ready"]
            and field_checks["positions_channel_ready"]
        ):
            scan_state = "ready"
            read_state = "ready"
            message = f"已完成交易窗口 OCR 识别：资金字段 {sum(1 for key, value in account.items() if value is not None and key not in {'account_id', 'currency'})} 个，持仓 {len(positions)} 条。"
        elif available and (has_account or positions):
            scan_state = "ocr_missing_fields"
            read_state = "ocr_missing_fields"
            missing = list(field_checks["missing_account_fields"])
            if not field_checks["positions_channel_ready"]:
                missing.append("持仓表头")
            message = f"已截图并执行 OCR，但缺少必需字段：{'、'.join(missing) or '可用资金、总资产、持仓表头'}；未更新资金快照。"
        elif available and page_detection["state"] == "wrong_page":
            scan_state = "wrong_page"
            read_state = "wrong_page"
            message = "已截图并完成 OCR，但当前交易窗口不在“查询 -> 资金股份”页面。请切到资金股份页后重新采集。"
        elif available:
            scan_state = "ocr_no_data"
            read_state = "ocr_no_data"
            message = "已截图并执行 OCR，但没有识别出资金或持仓字段。请确认窗口停留在“查询 -> 资金股份”页面，且窗口没有被遮挡。"
        else:
            scan_state = "captured"
            read_state = "ocr_unavailable"
            message = "已完成交易窗口截图和区域切图，但本机未安装 OCR 引擎，暂不能自动识别文字。"

        attempt = {
            **capture_intent,
            "requested_at": requested_at,
            "updated_at": report.get("updated_at"),
            "status": scan_state,
            "snapshot_updated": snapshot_key is not None,
            "snapshot_key": snapshot_key,
            "message": message,
        }
        report.update(
            {
                "scan_state": scan_state,
                "read_state": read_state,
                "message": message,
                "regions": regions,
                "texts": texts,
                "account": account,
                "positions": positions,
                "page_detection": page_detection,
                "field_checks": field_checks,
                "orders": orders if page_detection["state"] == "orders_page" else [],
                "fills": fills if page_detection["state"] == "fills_page" else [],
                "snapshots": snapshots,
                "capture_intent": capture_intent,
                "capture_history": prepend_ocr_capture_attempt(previous_history, attempt),
            }
        )
        report["checks"].extend(
            [
                {"name": "窗口截图", "status": "通过", "detail": f"{image.width}x{image.height}"},
                {"name": "资金区域", "status": "通过" if regions else "等待", "detail": "已切出资金摘要区域"},
                {"name": "持仓区域", "status": "通过" if regions else "等待", "detail": "已切出持仓表格区域"},
                {
                    "name": "定向页面",
                    "status": "通过" if capture_intent["matched"] is not False and capture_intent["actual_page"] else "等待",
                    "detail": (
                        f"目标：{capture_intent['expected_label']}；实际：{capture_intent['actual_label']}"
                        if expected_page
                        else f"自动识别：{capture_intent['actual_label']}"
                    ),
                },
                {"name": "真实下单", "status": "锁定", "detail": "OCR 路线不执行任何买入、卖出或撤单动作"},
            ]
        )
        OCR_REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report

    def readonly_from_ocr_report(self, report: dict) -> dict:
        snapshots = report.get("snapshots") if isinstance(report.get("snapshots"), dict) else {}
        funds_snapshot = snapshots.get("funds") if isinstance(snapshots.get("funds"), dict) else None
        orders_snapshot = snapshots.get("orders") if isinstance(snapshots.get("orders"), dict) else None
        fills_snapshot = snapshots.get("fills") if isinstance(snapshots.get("fills"), dict) else None
        source = funds_snapshot or report
        account = source.get("account") if isinstance(source.get("account"), dict) else {}
        positions = source.get("positions") if isinstance(source.get("positions"), list) else []
        texts = source.get("texts") if isinstance(source.get("texts"), dict) else {}
        field_checks = self._ocr_field_checks(source, account, positions, texts)
        orders = orders_snapshot.get("orders") if isinstance(orders_snapshot, dict) and isinstance(orders_snapshot.get("orders"), list) else []
        fills = fills_snapshot.get("fills") if isinstance(fills_snapshot, dict) and isinstance(fills_snapshot.get("fills"), list) else []
        order_age = None
        if isinstance(orders_snapshot, dict) and orders_snapshot.get("updated_at"):
            try:
                order_age = round((datetime.now() - datetime.strptime(orders_snapshot["updated_at"], "%Y-%m-%d %H:%M:%S")).total_seconds())
            except Exception:
                order_age = None
        orders_page = orders_snapshot.get("page_detection", {}).get("state") if isinstance(orders_snapshot, dict) else None
        orders_channel_ready = orders_page == "orders_page" and order_age is not None and order_age <= 120
        field_checks.update(
            {
                "orders_channel_ready": orders_channel_ready,
                "order_count": len(orders),
                "orders_age_seconds": order_age,
                "fills_count": len(fills),
            }
        )
        ready = report.get("read_state") == "ready" and field_checks.get("account_fields_ready") is True
        message = report.get("message") or "同花顺交易窗口 OCR 识别结果。"
        if ready and not field_checks.get("data_fresh"):
            threshold = field_checks.get("freshness_threshold_seconds", 120)
            message = f"{message} 但截图数据已超过 {threshold} 秒，需要重新采集。"
        return {
            "provider": "ths_window_ocr",
            "label": "同花顺交易窗口只读识别",
            "read_only": True,
            "can_trade": False,
            "read_state": "ready" if ready else report.get("read_state", "ocr_unavailable"),
            "updated_at": report.get("updated_at"),
            "message": message,
            "account": {
                "account_id": account.get("account_id") or "--",
                "currency": account.get("currency") or "CNY",
                "cash": account.get("cash"),
                "available_cash": account.get("available_cash"),
                "withdrawable_cash": account.get("withdrawable_cash"),
                "total_asset": account.get("total_asset"),
                "market_value": account.get("market_value"),
                "frozen_cash": account.get("frozen_cash"),
                "raw": account,
            },
            "positions": positions,
            "orders": orders,
            "fills": fills,
            "field_checks": field_checks,
            "checks": report.get("checks") if isinstance(report.get("checks"), list) else [],
            "ocr": report,
        }

    def status(self) -> AdapterStatus:
        is_windows = platform.system().lower() == "windows"
        live_locked = bool(self.config.get("live_trading_locked", True))
        process_names = self._windows_processes()
        matched = [
            name
            for name in process_names
            if any(keyword.lower() in name.lower() for keyword in THS_PROCESS_KEYWORDS)
        ]
        client_detected = bool(matched)
        available = is_windows
        if not is_windows:
            message = "当前不是 Windows 环境，无法检测同花顺客户端"
        elif client_detected:
            message = "已检测到疑似同花顺/下单客户端进程，实盘仍保持锁定"
        else:
            message = "未检测到同花顺客户端进程，请先手动打开并登录同花顺交易客户端"

        return AdapterStatus(
            name=self.name,
            label=self.label,
            available=available,
            connected=client_detected,
            logged_in=False,
            live_trading_locked=live_locked,
            mode="live_locked" if live_locked else "live_ready_requires_confirm",
            message=message,
            detail={
                "platform": platform.system(),
                "process_matches": matched[:8],
                "process_match_count": len(matched),
                "configured_client": self.config.get("client", "ths"),
                "automation_engine": self.config.get("automation_engine", "pywinauto"),
                "pywinauto_available": importlib.util.find_spec("pywinauto") is not None,
                "risk_note": "同花顺客户端自动化属于窗口模拟操作，必须人工确认，不保证 100% 成功。",
            },
        )

    def readonly_snapshot(self) -> dict:
        status = self.status().to_dict()
        connected = bool(status.get("connected"))
        is_windows = platform.system().lower() == "windows"
        pywinauto_available = importlib.util.find_spec("pywinauto") is not None
        readonly_enabled = bool(self.config.get("readonly_enabled", True))
        ocr_report = self.read_ocr_report()

        if ocr_report.get("scan_state") not in {None, "not_run"}:
            return self.readonly_from_ocr_report(ocr_report)

        if not is_windows:
            read_state = "unavailable"
            message = "当前不是 Windows 环境，无法读取同花顺交易客户端。"
        elif not readonly_enabled:
            read_state = "disabled"
            message = "同花顺只读读取开关未开启。"
        elif not connected:
            read_state = "client_not_detected"
            message = "未检测到同花顺交易客户端，无法读取真实账户、持仓、委托和成交。"
        elif not pywinauto_available:
            read_state = "dependency_missing"
            message = "已检测到同花顺进程，但本机未安装窗口自动化依赖 pywinauto，暂不能读取账户表格。"
        else:
            read_state = "window_mapping_pending"
            message = "已具备窗口自动化基础条件，但尚未完成同花顺资金/持仓/委托/成交表格控件映射。"

        return {
            "provider": self.name,
            "label": self.label,
            "read_only": True,
            "can_trade": False,
            "read_state": read_state,
            "status": status,
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "message": message,
            "account": {
                "account_id": "--",
                "currency": "CNY",
                "cash": None,
                "available_cash": None,
                "total_asset": None,
                "market_value": None,
                "frozen_cash": None,
            },
            "positions": [],
            "orders": [],
            "fills": [],
            "checks": [
                {"name": "客户端进程", "status": "通过" if connected else "等待", "detail": status.get("message", "")},
                {"name": "窗口自动化依赖", "status": "通过" if pywinauto_available else "等待", "detail": "pywinauto 可用" if pywinauto_available else "未检测到 pywinauto"},
                {"name": "账户读取", "status": "等待", "detail": "只读读取尚未拿到真实账户数据"},
                {"name": "下单权限", "status": "锁定", "detail": "v0.9 不开放真实下单"},
            ],
        }

    def _redact_control_text(self, value: str) -> str:
        text = re.sub(r"\s+", " ", str(value or "").strip())
        text = re.sub(r"\d{8,}", "******", text)
        return text[:80]

    def _control_to_dict(self, control, depth: int, backend: str) -> dict:
        info = getattr(control, "element_info", None)
        rect = getattr(info, "rectangle", None)
        rect_payload = None
        if rect:
            try:
                rect_payload = {
                    "left": int(rect.left),
                    "top": int(rect.top),
                    "right": int(rect.right),
                    "bottom": int(rect.bottom),
                }
            except Exception:
                rect_payload = None
        try:
            name = control.window_text()
        except Exception:
            name = getattr(info, "name", "") if info else ""
        return {
            "backend": backend,
            "name": self._redact_control_text(name),
            "control_type": self._redact_control_text(getattr(info, "control_type", "") if info else ""),
            "class_name": self._redact_control_text(getattr(info, "class_name", "") if info else ""),
            "automation_id": self._redact_control_text(getattr(info, "automation_id", "") if info else ""),
            "depth": depth,
            "rectangle": rect_payload,
        }

    def _collect_controls(self, root, backend: str, max_controls: int = 220, max_depth: int = 5) -> list[dict]:
        controls: list[dict] = []

        def walk(control, depth: int) -> None:
            if len(controls) >= max_controls or depth > max_depth:
                return
            controls.append(self._control_to_dict(control, depth, backend))
            try:
                children = control.children()
            except Exception:
                return
            for child in children:
                if len(controls) >= max_controls:
                    break
                walk(child, depth + 1)

        walk(root, 0)
        return controls

    def _score_controls(self, controls: list[dict]) -> tuple[list[dict], list[dict]]:
        candidates = []
        hit_map: dict[str, list[dict]] = {key: [] for key in CONTROL_TARGET_KEYWORDS}
        for control in controls:
            searchable = " ".join(
                str(control.get(field) or "")
                for field in ("name", "control_type", "class_name", "automation_id")
            )
            for target_key, keywords in CONTROL_TARGET_KEYWORDS.items():
                hits = [keyword for keyword in keywords if keyword and keyword in searchable]
                if not hits:
                    continue
                score = min(0.95, 0.35 + len(hits) * 0.16)
                item = {
                    **control,
                    "target_key": target_key,
                    "target_name": TARGET_NAME_BY_KEY.get(target_key, target_key),
                    "matched_keywords": hits[:5],
                    "score": round(score, 2),
                }
                candidates.append(item)
                hit_map[target_key].append(item)

        candidates.sort(key=lambda item: (item["score"], -item.get("depth", 0)), reverse=True)
        mapping = []
        for target in MAPPING_TARGETS:
            hits = hit_map.get(target["key"], [])
            best = hits[0] if hits else None
            mapping.append(
                {
                    **target,
                    "status": "发现候选" if best else "等待映射",
                    "ready": bool(best),
                    "score": best.get("score") if best else 0,
                    "candidate_count": len(hits),
                    "best_candidate": {
                        "name": best.get("name"),
                        "control_type": best.get("control_type"),
                        "automation_id": best.get("automation_id"),
                        "matched_keywords": best.get("matched_keywords"),
                    }
                    if best
                    else None,
                }
            )
        return candidates[:80], mapping

    def control_scan(self) -> dict:
        status = self.status().to_dict()
        is_windows = platform.system().lower() == "windows"
        pywinauto_available = importlib.util.find_spec("pywinauto") is not None
        if not is_windows:
            return {
                "provider": self.name,
                "label": self.label,
                "scan_state": "unavailable",
                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "message": "当前不是 Windows 环境，无法扫描同花顺控件。",
                "can_trade": False,
                "read_only": True,
                "controls": [],
                "candidates": [],
                "mapping_targets": [],
            }
        if not status.get("connected"):
            return {
                "provider": self.name,
                "label": self.label,
                "scan_state": "client_not_detected",
                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "message": "未检测到同花顺进程，请先打开并登录同花顺交易客户端。",
                "can_trade": False,
                "read_only": True,
                "controls": [],
                "candidates": [],
                "mapping_targets": [],
            }
        if not pywinauto_available:
            return {
                "provider": self.name,
                "label": self.label,
                "scan_state": "dependency_missing",
                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "message": "本机未安装 pywinauto，无法扫描同花顺控件。",
                "can_trade": False,
                "read_only": True,
                "controls": [],
                "candidates": [],
                "mapping_targets": [],
            }

        started = time.perf_counter()
        matched_windows = self.window_scan().get("matched_windows", [])
        matched_pids = {int(item["pid"]) for item in matched_windows if str(item.get("pid") or "").isdigit()}
        try:
            from pywinauto import Desktop

            wrappers = []
            backend_errors = []
            seen = set()
            for backend in ("uia", "win32"):
                try:
                    desktop = Desktop(backend=backend)
                    backend_windows = []
                    for win in desktop.windows():
                        try:
                            title = win.window_text()
                            pid = int(win.process_id())
                            handle = int(getattr(win, "handle", 0) or 0)
                        except Exception:
                            continue
                        joined = f"{title} {pid} {self._redact_control_text(getattr(win, 'friendly_class_name', lambda: '')())}"
                        is_match = pid in matched_pids or any(keyword.lower() in joined.lower() for keyword in THS_PROCESS_KEYWORDS)
                        if not is_match:
                            continue
                        key = (backend, handle or pid, title)
                        if key in seen:
                            continue
                        seen.add(key)
                        priority = 0 if any(keyword in title for keyword in ("同花顺", "远航", "交易")) else 1
                        backend_windows.append((priority, win))
                    backend_windows.sort(key=lambda item: item[0])
                    wrappers.extend((backend, win) for _priority, win in backend_windows[:4])
                except Exception as exc:
                    backend_errors.append(f"{backend}:{type(exc).__name__}: {exc}")

            controls = []
            window_payload = []
            for backend, win in wrappers:
                window_controls = self._collect_controls(win, backend)
                controls.extend(window_controls)
                try:
                    window_payload.append(
                        {
                            "backend": backend,
                            "pid": int(win.process_id()),
                            "title": self._redact_control_text(win.window_text()),
                            "class_name": self._redact_control_text(win.friendly_class_name()),
                            "control_count": len(window_controls),
                        }
                    )
                except Exception:
                    pass

            candidates, mapping = self._score_controls(controls)
            required_ready = all(item["ready"] for item in mapping if item.get("required"))
            has_custom_or_cef = any(
                any(token in f"{item.get('name', '')} {item.get('class_name', '')} {item.get('control_type', '')}" for token in ("Cef", "Chrome", "CustomWindowAutomationPeer"))
                for item in controls
            )
            if not wrappers:
                scan_state = "window_not_found"
                message = "已安装 pywinauto，但没有连接到可扫描的同花顺窗口，请确认窗口未最小化。"
            elif candidates:
                scan_state = "scanned"
                message = "已完成同花顺控件候选扫描。下一步需要人工确认候选控件是否对应真实资金、持仓、委托和成交表格。"
            elif has_custom_or_cef:
                scan_state = "scanned_no_candidate"
                message = "已扫描到同花顺窗口，但界面主要是 CEF/Chrome 或自绘控件，未暴露资金、持仓、委托和成交表格文本。下一步需要 OCR/截图坐标映射路线。"
            else:
                scan_state = "scanned_no_candidate"
                message = "已扫描到窗口控件，但暂未发现资金、持仓、委托或成交相关候选。请切换到同花顺交易/查询页面后重试。"

            return {
                "provider": self.name,
                "label": self.label,
                "scan_state": scan_state,
                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "message": message,
                "can_trade": False,
                "read_only": True,
                "mapping_ready": required_ready,
                "elapsed_ms": round((time.perf_counter() - started) * 1000),
                "window_count": len(wrappers),
                "windows": window_payload,
                "backend_errors": backend_errors,
                "control_count": len(controls),
                "candidate_count": len(candidates),
                "controls": controls[:40],
                "candidates": candidates,
                "mapping_targets": mapping,
            }
        except Exception as exc:
            return {
                "provider": self.name,
                "label": self.label,
                "scan_state": "scan_failed",
                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "message": f"控件扫描失败：{type(exc).__name__}: {exc}",
                "can_trade": False,
                "read_only": True,
                "mapping_ready": False,
                "elapsed_ms": round((time.perf_counter() - started) * 1000),
                "controls": [],
                "candidates": [],
                "mapping_targets": [],
            }

    def window_scan(self) -> dict:
        status = self.status().to_dict()
        windows = self._visible_windows()
        matched_windows = [
            item
            for item in windows
            if any(
                keyword.lower() in f"{item.get('process', '')} {item.get('title', '')}".lower()
                for keyword in THS_PROCESS_KEYWORDS
            )
        ]
        matched_processes = status.get("detail", {}).get("process_matches", [])
        pywinauto_available = importlib.util.find_spec("pywinauto") is not None
        if matched_windows:
            scan_state = "window_found"
            message = "已发现疑似同花顺窗口，可进入下一步控件映射。"
        elif matched_processes:
            scan_state = "process_found_no_window"
            message = "已发现疑似同花顺进程，但没有发现可见窗口，请确认交易客户端窗口没有最小化或被隐藏。"
        else:
            scan_state = "client_not_detected"
            message = "未发现同花顺进程或窗口，请先手动打开并登录同花顺交易客户端。"

        mapping = []
        for target in MAPPING_TARGETS:
            mapping.append(
                {
                    **target,
                    "status": "等待映射",
                    "ready": False,
                }
            )

        return {
            "provider": self.name,
            "label": self.label,
            "scan_state": scan_state,
            "message": message,
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "can_trade": False,
            "read_only": True,
            "pywinauto_available": pywinauto_available,
            "matched_processes": matched_processes,
            "matched_windows": matched_windows[:12],
            "visible_window_count": len(windows),
            "mapping_ready": False,
            "mapping_targets": mapping,
            "next_action": "打开并登录同花顺交易客户端，然后点击刷新扫描；扫描到窗口后再做资金、持仓、委托、成交表格映射。",
        }
