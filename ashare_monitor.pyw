import copy
import ctypes
import datetime
import json
import os
import plistlib
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import font as tkfont, messagebox, ttk
from urllib.parse import quote

import requests

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_FROZEN = bool(getattr(sys, "frozen", False))

if IS_WIN:
    import ctypes.wintypes as wt
    try:
        import winsound
    except ImportError:
        winsound = None
else:
    wt = None
    winsound = None
    try:
        import fcntl
    except ImportError:
        fcntl = None

SCRIPT_PATH = os.path.abspath(sys.executable if IS_FROZEN else __file__)
if IS_FROZEN and IS_MAC:
    BASE_DIR = os.path.join(os.path.expanduser("~"), "Library", "Application Support", "AShareMonitor")
    os.makedirs(BASE_DIR, exist_ok=True)
elif IS_FROZEN:
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

CONFIG_PATH = os.path.join(BASE_DIR, "ashare_monitor_config.json")
STARTUP_VBS = (
    os.path.join(
        os.environ.get("APPDATA", ""),
        r"Microsoft\Windows\Start Menu\Programs\Startup\AShareMonitor.vbs",
    )
    if IS_WIN
    else ""
)
MAC_LAUNCH_AGENT = (
    os.path.join(os.path.expanduser("~"), "Library", "LaunchAgents", "com.asharemonitor.app.plist")
    if IS_MAC
    else ""
)
FONT_FAMILY = "Microsoft YaHei" if IS_WIN else ("PingFang SC" if IS_MAC else "Sans")
PREFERRED_FONTS = (
    [
        "微软雅黑", "Microsoft YaHei", "黑体", "SimHei", "宋体", "SimSun",
        "楷体", "KaiTi", "仿宋", "FangSong", "Segoe UI", "Consolas", "Arial",
    ]
    if IS_WIN
    else (
        ["PingFang SC", "Heiti SC", "Songti SC", "Kaiti SC", "Menlo", "Helvetica Neue"]
        if IS_MAC
        else ["Sans", "DejaVu Sans", "Monospace"]
    )
)
FONT_SIZES = [8, 9, 10, 11, 12, 13, 14]


def get_available_fonts(root=None):
    """返回常用字体置顶 + 系统其余已安装字体的列表"""
    try:
        raw = sorted({f for f in tkfont.families(root) if f and not f.startswith("@")})
    except Exception:
        raw = []
    raw_set = set(raw)
    top = [f for f in PREFERRED_FONTS if f in raw_set]
    rest = [f for f in raw if f not in set(top)]
    return ["系统默认"] + (top + rest if (top or rest) else PREFERRED_FONTS)


def resolve_font_settings(wcfg):
    fam = (wcfg.get("font_family") or "").strip()
    if not fam or fam == "系统默认":
        fam = FONT_FAMILY
    try:
        size = int(wcfg.get("font_size") or 9)
    except (ValueError, TypeError):
        size = 9
    size = max(8, min(14, size))
    return fam, size
CHROMA_KEY = "#010203"
SNAP_DIST = 14
EDGE_SNAP_DIST = 12
PEEK_PX = 5

# A股红涨绿跌配色（9 套精调矢量皮肤，自适应高分屏）
THEMES = {
    "light": {
        "name": "暖米极简",
        "bg": "#FBF9F4",
        "border": "#E5DFCF",
        "divider": "#ECE8DD",
        "label": "#4F5A4D",
        "value": "#2F3A2F",
        "muted": "#879082",
        "up": "#D14343",
        "down": "#2B8A56",
        "flat": "#767B6E",
        "alert_bg": "#FDECEC",
        "alert_fg": "#C53030",
        "alert_btn": "#8B2626",
        "tip_bg": "#FFFDF8",
        "tip_border": "#DEDAD0",
    },
    "dark": {
        "name": "深色极简",
        "bg": "#1E2024",
        "border": "#363A42",
        "divider": "#2C2F36",
        "label": "#B0B6C2",
        "value": "#E8EBF0",
        "muted": "#7A818E",
        "up": "#F85149",
        "down": "#3FB950",
        "flat": "#9AA1AE",
        "alert_bg": "#3A1F21",
        "alert_fg": "#FF7B72",
        "alert_btn": "#FFA198",
        "tip_bg": "#25282E",
        "tip_border": "#3E424B",
    },
    "fresh_green": {
        "name": "清新青绿",
        "bg": "#F3FCEC",
        "border": "#92D652",
        "divider": "#DDF0CE",
        "label": "#1C5222",
        "value": "#0F3D15",
        "muted": "#5E8A62",
        "up": "#D63638",
        "down": "#157A3F",
        "flat": "#5A785D",
        "alert_bg": "#FFEAEA",
        "alert_fg": "#C62828",
        "alert_btn": "#8E1B1B",
        "tip_bg": "#F7FDF2",
        "tip_border": "#9CD964",
    },
    "sky_blue": {
        "name": "晴空冰蓝",
        "bg": "#EDF7FF",
        "border": "#9ACDF7",
        "divider": "#D5EBFC",
        "label": "#0E428A",
        "value": "#082E63",
        "muted": "#5A82B0",
        "up": "#D9383A",
        "down": "#1B8A53",
        "flat": "#5C7899",
        "alert_bg": "#FFEBEB",
        "alert_fg": "#C62828",
        "alert_btn": "#8C1D1D",
        "tip_bg": "#F5FAFF",
        "tip_border": "#A5D3F7",
    },
    "sakura_pink": {
        "name": "樱花粉黛",
        "bg": "#FFF3FA",
        "border": "#F5B0DC",
        "divider": "#F7D9EC",
        "label": "#8C1848",
        "value": "#5E1030",
        "muted": "#A86884",
        "up": "#D9264A",
        "down": "#1F8A56",
        "flat": "#8F6578",
        "alert_bg": "#FFE0E6",
        "alert_fg": "#B81432",
        "alert_btn": "#7D0E22",
        "tip_bg": "#FFF8FC",
        "tip_border": "#F2B8DD",
    },
    "warm_amber": {
        "name": "暖阳羊皮",
        "bg": "#FAF0DA",
        "border": "#E0BC82",
        "divider": "#EDDDBA",
        "label": "#5C3612",
        "value": "#3B2008",
        "muted": "#967652",
        "up": "#CC3535",
        "down": "#227D4B",
        "flat": "#856C50",
        "alert_bg": "#FCE3DC",
        "alert_fg": "#BD2B2B",
        "alert_btn": "#821C1C",
        "tip_bg": "#FDF7E8",
        "tip_border": "#DEC08E",
    },
    "midnight_blue": {
        "name": "深海午夜",
        "bg": "#08172D",
        "border": "#224A7A",
        "divider": "#142B4A",
        "label": "#8EC8FF",
        "value": "#EBF4FF",
        "muted": "#5E85B3",
        "up": "#FF6361",
        "down": "#3DD68C",
        "flat": "#8AA8CC",
        "alert_bg": "#3D1824",
        "alert_fg": "#FF8080",
        "alert_btn": "#FFB0B0",
        "tip_bg": "#0D203B",
        "tip_border": "#29548A",
    },
    "slate_indigo": {
        "name": "暮色石板",
        "bg": "#2B3548",
        "border": "#4B5B78",
        "divider": "#39455C",
        "label": "#C4D0E8",
        "value": "#F0F4FF",
        "muted": "#8796B3",
        "up": "#FF6B6B",
        "down": "#47D185",
        "flat": "#A3B1CC",
        "alert_bg": "#4A252E",
        "alert_fg": "#FF8A8A",
        "alert_btn": "#FFB8B8",
        "tip_bg": "#323D52",
        "tip_border": "#556685",
    },
    "cyber_teal": {
        "name": "赛博青霓",
        "bg": "#111F2C",
        "border": "#1CBAC0",
        "divider": "#1D3445",
        "label": "#9CE6EA",
        "value": "#EBFBFF",
        "muted": "#5E9199",
        "up": "#FF5E73",
        "down": "#36D98B",
        "flat": "#80B0B8",
        "alert_bg": "#3D1B28",
        "alert_fg": "#FF7A8C",
        "alert_btn": "#FFAEBA",
        "tip_bg": "#162838",
        "tip_border": "#24C4C9",
    },
}

THEME_ORDER = [
    "light",
    "dark",
    "fresh_green",
    "sky_blue",
    "sakura_pink",
    "warm_amber",
    "midnight_blue",
    "slate_indigo",
    "cyber_teal",
]

DEFAULT_CONFIG = {
    "window": {
        "x": 1100,
        "y": 260,
        "alpha": 0.92,
        "topmost": True,
        "locked": False,
        "auto_hide": True,
        "theme": "light",
        "font_family": "",
        "font_size": 9,
    },
    "settings": {
        "refresh_seconds": 3,
        "off_hours_throttle": True,
        "alerts_enabled": True,
        "sound_enabled": True,
        "tick_flash": True,
        "spike_enabled": True,
        "spike_window_min": 5,
        "spike_default_pct": 2.0,
        "total_loss_alert": None,
    },
    "stocks": [
        {
            "code": "sh000001",
            "name": "上证指数",
            "decimals": None,
            "shares": 0,
            "cost": 0.0,
            "alert_enabled": True,
            "alert_price_above": None,
            "alert_price_below": None,
            "alert_loss_cny": None,
            "alert_profit_cny": None,
            "spike_pct": None,
            "note": "大盘风向标（双击悬浮窗搜索添加自选股与持仓）",
        },
        {
            "code": "sh600519",
            "name": "贵州茅台",
            "decimals": None,
            "shares": 0,
            "cost": 0.0,
            "alert_enabled": True,
            "alert_price_above": None,
            "alert_price_below": None,
            "alert_loss_cny": None,
            "alert_profit_cny": None,
            "spike_pct": None,
            "note": "",
        },
        {
            "code": "sh510300",
            "name": "沪深300ETF",
            "decimals": 3,
            "shares": 0,
            "cost": 0.0,
            "alert_enabled": True,
            "alert_price_above": None,
            "alert_price_below": None,
            "alert_loss_cny": None,
            "alert_profit_cny": None,
            "spike_pct": None,
            "note": "",
        },
    ],
}

# --- Cross-Platform OS Helpers (Single Instance, Multi-Monitor, Cursor, Magnetic Snap, Autostart) ---

_SINGLE_INSTANCE_HANDLE = None

if IS_WIN:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wt.DWORD),
            ("rcMonitor", RECT),
            ("rcWork", RECT),
            ("dwFlags", wt.DWORD),
        ]
else:
    user32 = None
    kernel32 = None


def acquire_single_instance():
    global _SINGLE_INSTANCE_HANDLE
    if IS_WIN:
        mutex = kernel32.CreateMutexW(None, False, "Local\\AShareMonitor_Finance_SingleInstance_v1")
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            return False
        _SINGLE_INSTANCE_HANDLE = mutex
        return True
    if fcntl is not None:
        try:
            lock_path = os.path.join(os.environ.get("TMPDIR", "/tmp"), "ashare_monitor_single.lock")
            fh = open(lock_path, "w")
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            _SINGLE_INSTANCE_HANDLE = fh
            return True
        except Exception:
            return False
    return True


def enable_dpi_awareness():
    if not IS_WIN:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                user32.SetProcessDPIAware()
            except Exception:
                pass


def get_cursor_pos(root=None):
    if IS_WIN:
        pt = POINT()
        if user32.GetCursorPos(ctypes.byref(pt)):
            return pt.x, pt.y
        return 0, 0
    if root is not None:
        try:
            return root.winfo_pointerx(), root.winfo_pointery()
        except Exception:
            pass
    return 0, 0


def get_virtual_screen_rect(root=None):
    if IS_WIN:
        x = user32.GetSystemMetrics(76)
        y = user32.GetSystemMetrics(77)
        w = user32.GetSystemMetrics(78)
        h = user32.GetSystemMetrics(79)
        return x, y, x + w, y + h
    if root is not None:
        try:
            return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()
        except Exception:
            pass
    return 0, 0, 1440, 900


def get_monitor_work_rect(x, y, root=None):
    if IS_WIN:
        pt = POINT(int(x), int(y))
        hmon = user32.MonitorFromPoint(pt, 2)
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if hmon and user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            r = mi.rcWork
            return r.left, r.top, r.right, r.bottom
        return get_virtual_screen_rect(root)
    vx0, vy0, vx1, vy1 = get_virtual_screen_rect(root)
    top_pad = 25 if IS_MAC else 0
    return vx0, vy0 + top_pad, vx1, vy1


def find_snap_target_rects():
    """查找可磁吸对齐的同类悬浮窗"""
    if not IS_WIN:
        return []
    rects = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)

    def cb(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        title = ctypes.create_unicode_buffer(128)
        user32.GetWindowTextW(hwnd, title, 128)
        if title.value == "CryptoMonitor":
            r = RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            if (r.right - r.left) >= 40 and (r.bottom - r.top) >= 20:
                rects.append((r.left, r.top, r.right, r.bottom))
        return True

    try:
        user32.EnumWindows(WNDENUMPROC(cb), 0)
    except Exception:
        pass
    return rects


def play_alert_sound(root=None):
    if IS_WIN and winsound:
        try:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            return
        except Exception:
            pass
    if IS_MAC:
        try:
            subprocess.Popen(
                ["afplay", "/System/Library/Sounds/Ping.aiff"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        except Exception:
            pass
    if root is not None:
        try:
            root.bell()
        except Exception:
            pass


def is_autostart_enabled():
    if IS_WIN:
        return bool(STARTUP_VBS) and os.path.exists(STARTUP_VBS)
    if IS_MAC:
        return bool(MAC_LAUNCH_AGENT) and os.path.exists(MAC_LAUNCH_AGENT)
    return False


def set_autostart(enabled):
    if IS_WIN and STARTUP_VBS:
        try:
            if enabled:
                if IS_FROZEN:
                    cmd = f'"""{SCRIPT_PATH}"""'
                else:
                    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                    if not os.path.exists(pyw):
                        pyw = "pythonw"
                    cmd = f'"""{pyw}"" ""{SCRIPT_PATH}"""'
                vbs = f'Set sh = CreateObject("WScript.Shell")\nsh.Run {cmd}, 0, False\n'
                with open(STARTUP_VBS, "w", encoding="utf-8") as f:
                    f.write(vbs)
            elif os.path.exists(STARTUP_VBS):
                os.remove(STARTUP_VBS)
        except Exception:
            pass
    elif IS_MAC and MAC_LAUNCH_AGENT:
        try:
            if enabled:
                os.makedirs(os.path.dirname(MAC_LAUNCH_AGENT), exist_ok=True)
                prog_args = [SCRIPT_PATH] if IS_FROZEN else [sys.executable, SCRIPT_PATH]
                plist_data = {
                    "Label": "com.asharemonitor.app",
                    "ProgramArguments": prog_args,
                    "RunAtLoad": True,
                }
                with open(MAC_LAUNCH_AGENT, "wb") as f:
                    plistlib.dump(plist_data, f)
            elif os.path.exists(MAC_LAUNCH_AGENT):
                os.remove(MAC_LAUNCH_AGENT)
        except Exception:
            pass


# --- A股代码规范、行情抓取与模糊搜索 ---


def normalize_stock_code(raw):
    """将用户输入规范化为腾讯接口格式，如 sh600519 / sz000001 / bj430047"""
    s = (raw or "").strip().lower()
    if not s:
        return ""
    # 支持 600519.SH / 000001.SZ 格式
    m_dot = re.match(r"^(\d{6})\.(sh|sz|bj)$", s)
    if m_dot:
        return f"{m_dot.group(2)}{m_dot.group(1)}"
    m_pref = re.match(r"^(sh|sz|bj)(\d{6})$", s)
    if m_pref:
        return f"{m_pref.group(1)}{m_pref.group(2)}"
    digits = re.sub(r"\D", "", s)
    if len(digits) != 6:
        return s
    if digits.startswith(("6", "5", "9")):
        if digits.startswith("92"):
            return f"bj{digits}"
        return f"sh{digits}"
    if digits.startswith(("0", "3", "1", "2")):
        return f"sz{digits}"
    if digits.startswith(("4", "8")):
        return f"bj{digits}"
    return f"sh{digits}"


def is_etf_or_fund(code):
    c = (code or "").lower()
    if len(c) == 8 and c[:2] in ("sh", "sz"):
        num = c[2:]
        return num.startswith(("51", "56", "58", "50", "15", "16"))
    return False


def is_ashare_trading_time(now=None):
    """判断当前是否处于 A股 交易时段（周一~周五 9:14-11:32, 12:58-15:05）"""
    dt = now or datetime.datetime.now()
    if dt.weekday() >= 5:
        return False
    hm = dt.hour * 100 + dt.minute
    return (914 <= hm <= 1132) or (1258 <= hm <= 1505)


def fetch_tencent_quotes(session, codes):
    """批量拉取腾讯财经实时行情（国内直连，跳过代理）"""
    if not codes:
        return {}
    url = "https://qt.gtimg.cn/q=" + ",".join(codes)
    r = session.get(url, timeout=6, proxies={"http": None, "https": None})
    r.raise_for_status()
    r.encoding = "gbk"
    result = {}
    for line in r.text.splitlines():
        line = line.strip()
        if not line or "=" not in line:
            continue
        left, right = line.split("=", 1)
        code = left.replace("v_", "").strip().lower()
        body = right.strip().strip(";").strip('"')
        if not body:
            continue
        parts = body.split("~")
        if len(parts) < 35:
            continue
        try:
            name = parts[1].strip()
            price = float(parts[3]) if parts[3] else 0.0
            prev_close = float(parts[4]) if parts[4] else 0.0
            open_p = float(parts[5]) if parts[5] else 0.0
            change = float(parts[31]) if parts[31] else 0.0
            pct = float(parts[32]) if parts[32] else 0.0
            high = float(parts[33]) if parts[33] else 0.0
            low = float(parts[34]) if parts[34] else 0.0
            # 盘前或停牌时 price 可能为 0，回退到昨收
            if price <= 0 and prev_close > 0:
                price = prev_close
                change = 0.0
                pct = 0.0
            result[code] = {
                "code": code,
                "name": name,
                "price": price,
                "prev_close": prev_close,
                "open": open_p,
                "change": change,
                "pct": pct,
                "high": high,
                "low": low,
            }
        except (ValueError, IndexError):
            continue
    return result


def search_tencent_stocks(keyword, limit=15):
    """通过腾讯 smartbox 接口按代码/名称/拼音模糊搜索 A股、ETF、指数"""
    kw = (keyword or "").strip()
    if not kw:
        return []
    url = f"https://smartbox.gtimg.cn/s3/?v=2&q={quote(kw)}&t=all"
    r = requests.get(url, timeout=5, proxies={"http": None, "https": None})
    r.raise_for_status()
    m = re.search(r'v_hint="([^"]*)"', r.text)
    if not m:
        return []
    raw = m.group(1)
    if not raw or raw == "N":
        return []
    items = []
    seen = set()
    for entry in raw.split("^"):
        parts = entry.split("~")
        if len(parts) < 5:
            continue
        market, num, raw_name, pinyin, sec_type = parts[0].lower(), parts[1], parts[2], parts[3], parts[4]
        if market not in ("sh", "sz", "bj"):
            continue
        if not re.match(r"^\d{6}$", num):
            continue
        try:
            name = raw_name.encode("utf-8").decode("unicode_escape")
        except Exception:
            name = raw_name
        full_code = f"{market}{num}"
        if full_code in seen:
            continue
        seen.add(full_code)
        type_cn = "股票"
        if "ZS" in sec_type.upper():
            type_cn = "指数"
        elif "FJ" in sec_type.upper() or "ETF" in sec_type.upper() or is_etf_or_fund(full_code):
            type_cn = "ETF/基金"
        items.append({
            "code": full_code,
            "num": num,
            "name": name,
            "pinyin": pinyin,
            "type": type_cn,
        })
        if len(items) >= limit:
            break
    return items


# --- 格式化与盈亏计算 ---


def parse_optional_float(val):
    s = str(val).strip() if val is not None else ""
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_optional_int(val):
    f = parse_optional_float(val)
    if f is None:
        return 0
    return max(0, int(round(f)))


def format_price(price, code="", decimals=None):
    if price is None:
        return "--"
    if decimals is not None:
        return f"{price:.{int(decimals)}f}"
    if is_etf_or_fund(code):
        return f"{price:.3f}"
    return f"{price:.2f}"


def format_cny(val):
    if val is None:
        return "--"
    abs_v = abs(val)
    if abs_v >= 100000:
        return f"{val / 10000:+.2f}万"
    if abs_v >= 1000:
        return f"{val:+,.0f}"
    return f"{val:+.1f}"


def calc_stock_pnl(stock, quote_data):
    """返回 (today_pnl, total_pnl, total_roe_pct, market_value)"""
    shares = int(stock.get("shares") or 0)
    cost = float(stock.get("cost") or 0.0)
    if shares <= 0 or not quote_data:
        return None, None, None, None
    price = quote_data.get("price")
    prev_close = quote_data.get("prev_close")
    if price is None or price <= 0:
        return None, None, None, None
    mkt_val = price * shares
    today_pnl = (price - prev_close) * shares if (prev_close and prev_close > 0) else None
    if cost > 0:
        total_pnl = (price - cost) * shares
        total_roe = (price - cost) / cost * 100.0
    else:
        total_pnl, total_roe = None, None
    return today_pnl, total_pnl, total_roe, mkt_val


def load_config():
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            cfg = copy.deepcopy(DEFAULT_CONFIG)
            cfg["window"].update(data.get("window", {}))
            cfg["settings"].update(data.get("settings", {}))
            if isinstance(data.get("stocks"), list):
                cfg["stocks"] = data["stocks"]
            return cfg
        except Exception:
            pass
    save_config(DEFAULT_CONFIG)
    return copy.deepcopy(DEFAULT_CONFIG)


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        return os.path.getmtime(CONFIG_PATH)
    except Exception:
        return 0.0


# --- 管理股票与仓位对话框 ---


class ManageDialog(tk.Toplevel):
    def __init__(self, parent, cfg, on_save, initial_index=0):
        super().__init__(parent)
        self.title("A股悬浮窗 - 搜索选股、仓位与盯盘提醒")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.cfg = copy.deepcopy(cfg)
        self.on_save = on_save
        self.current_idx = None
        self._search_after_id = None
        self._search_results = []
        self._search_seq = 0

        self._build_ui()
        self._refresh_listbox()
        if self.cfg["stocks"]:
            idx = max(0, min(initial_index, len(self.cfg["stocks"]) - 1))
            self.listbox.selection_set(idx)
            self._load_stock_to_form(idx)

        self.update_idletasks()
        px, py = parent.winfo_x(), parent.winfo_y()
        ml, mt, mr, mb = get_monitor_work_rect(px, py, parent)
        w, h = self.winfo_width(), self.winfo_height()
        nx = max(ml + 20, min(px - w // 2, mr - w - 20))
        ny = max(mt + 20, min(py, mb - h - 20))
        self.geometry(f"+{nx}+{ny}")

    def _build_ui(self):
        main = ttk.Frame(self, padding=10)
        main.pack(fill="both", expand=True)

        # 顶部：快速搜索添加栏
        search_box = ttk.LabelFrame(main, text="搜索添加股票 / ETF / 指数（输入6位代码、中文简称或拼音首字母）", padding=8)
        search_box.pack(fill="x", pady=(0, 8))

        s_row = ttk.Frame(search_box)
        s_row.pack(fill="x")
        self.var_search = tk.StringVar()
        self.search_entry = ttk.Entry(s_row, textvariable=self.var_search, width=34)
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.search_entry.bind("<KeyRelease>", self._on_search_key)
        self.search_entry.bind("<Return>", self._on_search_enter)

        ttk.Button(s_row, text="搜索", width=7, command=self._trigger_search_now).pack(side="left", padx=(0, 4))
        ttk.Button(s_row, text="+ 添加选中", width=10, command=self._add_selected_search).pack(side="left", padx=(0, 4))
        ttk.Button(s_row, text="按代码直加", width=10, command=self._add_direct_code).pack(side="left")

        self.search_list = tk.Listbox(search_box, height=4, exportselection=False)
        self.search_list.pack(fill="x", pady=(6, 0))
        self.search_list.bind("<Double-Button-1>", lambda _e: self._add_selected_search())

        self.var_search_status = tk.StringVar(value="提示：输入如 600519、茅台、gzmt、510300，双击下方结果即可加入监控")
        ttk.Label(search_box, textvariable=self.var_search_status, foreground="#666666").pack(anchor="w", pady=(3, 0))

        # 中部：左列表 + 右详情
        mid = ttk.Frame(main)
        mid.pack(fill="both", expand=True)

        left = ttk.LabelFrame(mid, text="已监控自选股", padding=8)
        left.pack(side="left", fill="y", padx=(0, 10))

        self.listbox = tk.Listbox(left, width=20, height=13, exportselection=False)
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self._on_select_stock)

        btn_row1 = ttk.Frame(left)
        btn_row1.pack(fill="x", pady=(6, 2))
        ttk.Button(btn_row1, text="+ 手动新增", width=9, command=self._add_blank_stock).pack(side="left", padx=(0, 4))
        ttk.Button(btn_row1, text="- 删除", width=8, command=self._del_stock).pack(side="left")

        btn_row2 = ttk.Frame(left)
        btn_row2.pack(fill="x", pady=(2, 0))
        ttk.Button(btn_row2, text="上移", width=9, command=lambda: self._move_stock(-1)).pack(side="left", padx=(0, 4))
        ttk.Button(btn_row2, text="下移", width=8, command=lambda: self._move_stock(1)).pack(side="left")

        right = ttk.Frame(mid)
        right.pack(side="left", fill="both", expand=True)

        basic = ttk.LabelFrame(right, text="股票信息与持仓（无持仓将持股数留空或填 0）", padding=8)
        basic.pack(fill="x", pady=(0, 8))

        self.var_name = tk.StringVar()
        self.var_code = tk.StringVar()
        self.var_shares = tk.StringVar()
        self.var_cost = tk.StringVar()
        self.var_decimals = tk.StringVar(value="自动")
        self.var_note = tk.StringVar()

        ttk.Label(basic, text="股票名称:").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Entry(basic, textvariable=self.var_name, width=15).grid(row=0, column=1, sticky="w", padx=(4, 12), pady=3)

        ttk.Label(basic, text="证券代码:").grid(row=0, column=2, sticky="w", pady=3)
        code_entry = ttk.Entry(basic, textvariable=self.var_code, width=15)
        code_entry.grid(row=0, column=3, sticky="w", padx=4, pady=3)
        code_entry.bind("<FocusOut>", self._normalize_code_field)

        ttk.Label(basic, text="持股数量(股):").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(basic, textvariable=self.var_shares, width=15).grid(row=1, column=1, sticky="w", padx=(4, 12), pady=3)

        ttk.Label(basic, text="持仓成本(元):").grid(row=1, column=2, sticky="w", pady=3)
        ttk.Entry(basic, textvariable=self.var_cost, width=15).grid(row=1, column=3, sticky="w", padx=4, pady=3)

        ttk.Label(basic, text="价格小数位:").grid(row=2, column=0, sticky="w", pady=3)
        ttk.Combobox(
            basic,
            textvariable=self.var_decimals,
            values=["自动", "2", "3"],
            state="readonly",
            width=12,
        ).grid(row=2, column=1, sticky="w", padx=(4, 12), pady=3)

        ttk.Label(basic, text="备注/计划:").grid(row=3, column=0, sticky="w", pady=3)
        ttk.Entry(basic, textvariable=self.var_note, width=42).grid(row=3, column=1, columnspan=3, sticky="we", padx=4, pady=3)

        alert_box = ttk.LabelFrame(right, text="单股盯盘提醒（留空表示不提醒）", padding=8)
        alert_box.pack(fill="x", pady=(0, 8))

        self.var_alert_enabled = tk.BooleanVar(value=True)
        self.var_price_above = tk.StringVar()
        self.var_price_below = tk.StringVar()
        self.var_loss_cny = tk.StringVar()
        self.var_profit_cny = tk.StringVar()
        self.var_spike_pct = tk.StringVar()

        ttk.Checkbutton(alert_box, text="启用该股提醒", variable=self.var_alert_enabled).grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 4)
        )

        ttk.Label(alert_box, text="价格高于 ≥:").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(alert_box, textvariable=self.var_price_above, width=14).grid(row=1, column=1, sticky="w", padx=(4, 12), pady=3)

        ttk.Label(alert_box, text="价格低于 ≤:").grid(row=1, column=2, sticky="w", pady=3)
        ttk.Entry(alert_box, textvariable=self.var_price_below, width=14).grid(row=1, column=3, sticky="w", padx=4, pady=3)

        ttk.Label(alert_box, text="总浮亏超(元):").grid(row=2, column=0, sticky="w", pady=3)
        ttk.Entry(alert_box, textvariable=self.var_loss_cny, width=14).grid(row=2, column=1, sticky="w", padx=(4, 12), pady=3)

        ttk.Label(alert_box, text="总浮盈达(元):").grid(row=2, column=2, sticky="w", pady=3)
        ttk.Entry(alert_box, textvariable=self.var_profit_cny, width=14).grid(row=2, column=3, sticky="w", padx=4, pady=3)

        ttk.Label(alert_box, text="异动阈值(%):").grid(row=3, column=0, sticky="w", pady=3)
        ttk.Entry(alert_box, textvariable=self.var_spike_pct, width=14).grid(row=3, column=1, sticky="w", padx=(4, 12), pady=3)
        ttk.Label(alert_box, text="5分钟急拉/急跌，留空用全局", foreground="#666666").grid(row=3, column=2, columnspan=2, sticky="w", pady=3)

        # 全局设置
        gbox = ttk.LabelFrame(main, text="全局设置", padding=8)
        gbox.pack(fill="x", pady=(8, 8))

        s = self.cfg["settings"]
        self.var_g_alerts = tk.BooleanVar(value=bool(s.get("alerts_enabled", True)))
        self.var_g_sound = tk.BooleanVar(value=bool(s.get("sound_enabled", True)))
        self.var_g_spike = tk.BooleanVar(value=bool(s.get("spike_enabled", True)))
        self.var_g_throttle = tk.BooleanVar(value=bool(s.get("off_hours_throttle", True)))
        self.var_g_autostart = tk.BooleanVar(value=is_autostart_enabled())
        self.var_g_spike_pct = tk.StringVar(value=str(s.get("spike_default_pct", 2.0)))
        self.var_g_total_loss = tk.StringVar(
            value="" if s.get("total_loss_alert") is None else str(s.get("total_loss_alert"))
        )
        self.var_g_refresh = tk.StringVar(value=str(s.get("refresh_seconds", 3)))

        ttk.Checkbutton(gbox, text="全局提醒", variable=self.var_g_alerts).grid(row=0, column=0, sticky="w", padx=(0, 10))
        ttk.Checkbutton(gbox, text="提示音", variable=self.var_g_sound).grid(row=0, column=1, sticky="w", padx=(0, 10))
        ttk.Checkbutton(gbox, text="异动雷达", variable=self.var_g_spike).grid(row=0, column=2, sticky="w", padx=(0, 10))
        ttk.Checkbutton(gbox, text="非交易时段降频", variable=self.var_g_throttle).grid(row=0, column=3, sticky="w", padx=(0, 10))
        ttk.Checkbutton(gbox, text="开机自启动", variable=self.var_g_autostart).grid(row=0, column=4, sticky="w")

        ttk.Label(gbox, text="刷新间隔(秒):").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(gbox, textvariable=self.var_g_refresh, width=8).grid(row=1, column=1, sticky="w", pady=(6, 0))

        ttk.Label(gbox, text="默认异动(%):").grid(row=1, column=2, sticky="w", pady=(6, 0))
        ttk.Entry(gbox, textvariable=self.var_g_spike_pct, width=8).grid(row=1, column=3, sticky="w", pady=(6, 0))

        ttk.Label(gbox, text="总浮亏提醒(元):").grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(gbox, textvariable=self.var_g_total_loss, width=10).grid(row=2, column=1, sticky="w", pady=(6, 0))

        cur_theme_key = self.cfg["window"].get("theme", "light")
        if cur_theme_key not in THEMES:
            cur_theme_key = "light"
        self._theme_label_to_key = {THEMES[k]["name"]: k for k in THEME_ORDER}
        self.var_g_theme = tk.StringVar(value=THEMES[cur_theme_key]["name"])
        ttk.Label(gbox, text="界面皮肤:").grid(row=2, column=2, sticky="w", pady=(6, 0))
        ttk.Combobox(
            gbox,
            textvariable=self.var_g_theme,
            values=[THEMES[k]["name"] for k in THEME_ORDER],
            state="readonly",
            width=18,
        ).grid(row=2, column=3, columnspan=2, sticky="w", pady=(6, 0))

        all_fonts = get_available_fonts(self)
        cur_font = (self.cfg["window"].get("font_family") or "").strip() or "系统默认"
        if cur_font not in all_fonts:
            all_fonts.insert(1, cur_font)
        self.var_g_font = tk.StringVar(value=cur_font)
        self.var_g_font_size = tk.StringVar(value=str(self.cfg["window"].get("font_size", 9)))

        ttk.Label(gbox, text="显示字体:").grid(row=3, column=0, sticky="w", pady=(6, 0))
        ttk.Combobox(
            gbox,
            textvariable=self.var_g_font,
            values=all_fonts,
            state="readonly",
            width=16,
        ).grid(row=3, column=1, columnspan=2, sticky="w", pady=(6, 0))

        ttk.Label(gbox, text="字号:").grid(row=3, column=3, sticky="w", pady=(6, 0))
        ttk.Combobox(
            gbox,
            textvariable=self.var_g_font_size,
            values=[str(sz) for sz in FONT_SIZES],
            state="readonly",
            width=6,
        ).grid(row=3, column=4, sticky="w", pady=(6, 0))

        bottom = ttk.Frame(main)
        bottom.pack(fill="x")
        ttk.Button(bottom, text="取消", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(bottom, text="保存并应用", command=self._save_all).pack(side="right")

    # --- 搜索逻辑 ---

    def _on_search_key(self, event=None):
        if event and event.keysym in ("Return", "Up", "Down", "Left", "Right"):
            return
        if self._search_after_id:
            try:
                self.after_cancel(self._search_after_id)
            except Exception:
                pass
        self._search_after_id = self.after(300, self._trigger_search_now)

    def _on_search_enter(self, _event=None):
        if self._search_results:
            if not self.search_list.curselection():
                self.search_list.selection_set(0)
            self._add_selected_search()
        else:
            self._trigger_search_now()

    def _trigger_search_now(self):
        self._search_after_id = None
        kw = self.var_search.get().strip()
        if not kw:
            self._search_results = []
            self.search_list.delete(0, tk.END)
            self.var_search_status.set("提示：输入如 600519、茅台、gzmt、510300，双击下方结果即可加入监控")
            return
        self._search_seq += 1
        seq = self._search_seq
        self.var_search_status.set("搜索中...")

        def worker():
            try:
                items = search_tencent_stocks(kw, limit=15)
                self.after(0, lambda: self._on_search_done(seq, items, None))
            except Exception as e:
                self.after(0, lambda: self._on_search_done(seq, [], str(e)))

        threading.Thread(target=worker, daemon=True).start()

    def _on_search_done(self, seq, items, err):
        if seq != self._search_seq or not self.winfo_exists():
            return
        self._search_results = items
        self.search_list.delete(0, tk.END)
        if err:
            self.var_search_status.set("搜索失败，可点右侧“按代码直加”直接输入6位代码添加")
            return
        if not items:
            self.var_search_status.set("未找到匹配标的，可尝试输入6位代码后点“按代码直加”")
            return
        for it in items:
            self.search_list.insert(tk.END, f"{it['name']}  ({it['code']})  [{it['type']}]")
        self.search_list.selection_set(0)
        self.var_search_status.set(f"找到 {len(items)} 条结果，双击或点击“+ 添加选中”加入监控")

    def _append_stock_item(self, code, name):
        if self.current_idx is not None and not self._save_form_to_current():
            return
        norm_code = normalize_stock_code(code)
        for i, st in enumerate(self.cfg["stocks"]):
            if normalize_stock_code(st.get("code")) == norm_code:
                self.listbox.selection_clear(0, tk.END)
                self.listbox.selection_set(i)
                self._load_stock_to_form(i)
                self.var_search_status.set(f"「{st.get('name') or norm_code}」已在监控列表中，已为你定位")
                return
        new_stock = {
            "code": norm_code,
            "name": name or norm_code,
            "decimals": 3 if is_etf_or_fund(norm_code) else None,
            "shares": 0,
            "cost": 0.0,
            "alert_enabled": True,
            "alert_price_above": None,
            "alert_price_below": None,
            "alert_loss_cny": None,
            "alert_profit_cny": None,
            "spike_pct": None,
            "note": "",
        }
        self.cfg["stocks"].append(new_stock)
        idx = len(self.cfg["stocks"]) - 1
        self._refresh_listbox()
        self.listbox.selection_clear(0, tk.END)
        self.listbox.selection_set(idx)
        self._load_stock_to_form(idx)
        self.var_search_status.set(f"已添加：{new_stock['name']} ({norm_code})，可在右侧填写持股数与成本价")

    def _add_selected_search(self):
        sel = self.search_list.curselection()
        if not sel or sel[0] >= len(self._search_results):
            return
        it = self._search_results[sel[0]]
        self._append_stock_item(it["code"], it["name"])

    def _add_direct_code(self):
        raw = self.var_search.get().strip()
        if not raw:
            messagebox.showinfo("提示", "请先在搜索框输入 6 位股票代码（如 600519 或 sh600519）", parent=self)
            return
        code = normalize_stock_code(raw)
        if not re.match(r"^(sh|sz|bj)\d{6}$", code):
            messagebox.showwarning("提示", "请输入有效的 6 位 A股/ETF 代码（如 600519、000001、510300）", parent=self)
            return
        self._append_stock_item(code, code[2:])

    # --- 列表与表单 ---

    def _refresh_listbox(self):
        self.listbox.delete(0, tk.END)
        for st in self.cfg["stocks"]:
            tag = " [持]" if int(st.get("shares") or 0) > 0 else ""
            name = st.get("name") or st.get("code", "?")
            self.listbox.insert(tk.END, f"{name}{tag}")

    def _normalize_code_field(self, _event=None):
        raw = self.var_code.get().strip()
        if raw:
            self.var_code.set(normalize_stock_code(raw))

    def _save_form_to_current(self):
        if self.current_idx is None or self.current_idx >= len(self.cfg["stocks"]):
            return True
        code = normalize_stock_code(self.var_code.get())
        if not re.match(r"^(sh|sz|bj)\d{6}$", code):
            messagebox.showwarning("提示", "证券代码格式无效，请输入6位代码（如 600519 或 sh600519）", parent=self)
            return False
        name = self.var_name.get().strip() or code[2:]
        shares = parse_optional_int(self.var_shares.get())
        cost = max(0.0, parse_optional_float(self.var_cost.get()) or 0.0)
        dec_raw = self.var_decimals.get().strip()
        decimals = int(dec_raw) if dec_raw in ("2", "3") else None

        st = self.cfg["stocks"][self.current_idx]
        st["code"] = code
        st["name"] = name
        st["shares"] = shares
        st["cost"] = cost
        st["decimals"] = decimals
        st["note"] = self.var_note.get().strip()
        st["alert_enabled"] = bool(self.var_alert_enabled.get())
        st["alert_price_above"] = parse_optional_float(self.var_price_above.get())
        st["alert_price_below"] = parse_optional_float(self.var_price_below.get())
        loss_v = parse_optional_float(self.var_loss_cny.get())
        st["alert_loss_cny"] = abs(loss_v) if loss_v is not None else None
        prof_v = parse_optional_float(self.var_profit_cny.get())
        st["alert_profit_cny"] = abs(prof_v) if prof_v is not None else None
        spike_v = parse_optional_float(self.var_spike_pct.get())
        st["spike_pct"] = abs(spike_v) if spike_v is not None and spike_v > 0 else None
        return True

    def _load_stock_to_form(self, idx):
        self.current_idx = idx
        st = self.cfg["stocks"][idx]
        self.var_name.set(st.get("name", ""))
        self.var_code.set(st.get("code", ""))
        shares = int(st.get("shares") or 0)
        self.var_shares.set("" if shares <= 0 else str(shares))
        cost = float(st.get("cost") or 0.0)
        self.var_cost.set("" if cost <= 0 else f"{cost:g}")
        dec = st.get("decimals")
        self.var_decimals.set(str(dec) if dec in (2, 3) else "自动")
        self.var_note.set(st.get("note", ""))
        self.var_alert_enabled.set(bool(st.get("alert_enabled", True)))
        self.var_price_above.set("" if st.get("alert_price_above") is None else str(st.get("alert_price_above")))
        self.var_price_below.set("" if st.get("alert_price_below") is None else str(st.get("alert_price_below")))
        self.var_loss_cny.set("" if st.get("alert_loss_cny") is None else str(st.get("alert_loss_cny")))
        self.var_profit_cny.set("" if st.get("alert_profit_cny") is None else str(st.get("alert_profit_cny")))
        self.var_spike_pct.set("" if st.get("spike_pct") is None else str(st.get("spike_pct")))

    def _on_select_stock(self, _event=None):
        sel = self.listbox.curselection()
        if not sel:
            return
        new_idx = sel[0]
        if new_idx == self.current_idx:
            return
        if self.current_idx is not None:
            if not self._save_form_to_current():
                self.listbox.selection_clear(0, tk.END)
                self.listbox.selection_set(self.current_idx)
                return
            self._refresh_listbox()
            self.listbox.selection_set(new_idx)
        self._load_stock_to_form(new_idx)

    def _add_blank_stock(self):
        self._append_stock_item("sz000001", "平安银行")

    def _del_stock(self):
        if self.current_idx is None or not self.cfg["stocks"]:
            return
        if len(self.cfg["stocks"]) == 1:
            messagebox.showinfo("提示", "至少保留一只监控标的", parent=self)
            return
        del self.cfg["stocks"][self.current_idx]
        new_idx = min(self.current_idx, len(self.cfg["stocks"]) - 1)
        self.current_idx = None
        self._refresh_listbox()
        self.listbox.selection_set(new_idx)
        self._load_stock_to_form(new_idx)

    def _move_stock(self, delta):
        if self.current_idx is None:
            return
        if not self._save_form_to_current():
            return
        new_idx = self.current_idx + delta
        if 0 <= new_idx < len(self.cfg["stocks"]):
            stocks = self.cfg["stocks"]
            stocks[self.current_idx], stocks[new_idx] = stocks[new_idx], stocks[self.current_idx]
            self.current_idx = new_idx
            self._refresh_listbox()
            self.listbox.selection_set(new_idx)

    def _save_all(self):
        if self.current_idx is not None and not self._save_form_to_current():
            return
        refresh = parse_optional_float(self.var_g_refresh.get())
        if refresh is None or refresh < 1:
            refresh = 3
        total_loss = parse_optional_float(self.var_g_total_loss.get())
        sp = parse_optional_float(self.var_g_spike_pct.get())

        s = self.cfg["settings"]
        s["alerts_enabled"] = bool(self.var_g_alerts.get())
        s["sound_enabled"] = bool(self.var_g_sound.get())
        s["spike_enabled"] = bool(self.var_g_spike.get())
        s["off_hours_throttle"] = bool(self.var_g_throttle.get())
        s["spike_default_pct"] = abs(sp) if sp is not None and sp > 0 else 2.0
        s["total_loss_alert"] = abs(total_loss) if total_loss is not None else None
        s["refresh_seconds"] = int(max(1, min(60, round(refresh))))
        self.cfg["window"]["theme"] = self._theme_label_to_key.get(self.var_g_theme.get(), "light")
        chosen_font = self.var_g_font.get().strip()
        self.cfg["window"]["font_family"] = "" if chosen_font == "系统默认" else chosen_font
        try:
            self.cfg["window"]["font_size"] = max(8, min(14, int(self.var_g_font_size.get())))
        except ValueError:
            self.cfg["window"]["font_size"] = 9

        set_autostart(bool(self.var_g_autostart.get()))
        self.on_save(self.cfg)
        self.destroy()


# --- Main Floating App ---


class AShareMonitorApp:
    def __init__(self):
        enable_dpi_awareness()
        self.cfg = load_config()
        self._config_mtime = os.path.getmtime(CONFIG_PATH) if os.path.exists(CONFIG_PATH) else 0.0

        self.root = tk.Tk()
        self.root.title("AShareMonitor")
        self.root.overrideredirect(True)
        self._use_chroma = IS_WIN
        if self._use_chroma:
            self.root.configure(bg=CHROMA_KEY)
            try:
                self.root.wm_attributes("-transparentcolor", CHROMA_KEY)
            except Exception:
                self._use_chroma = False
        if not self._use_chroma:
            init_bg = THEMES.get(self.cfg["window"].get("theme", "light"), THEMES["light"])["bg"]
            self.root.configure(bg=init_bg)

        self.scale = max(1.0, self.root.winfo_fpixels("1i") / 96.0) if IS_WIN else 1.0
        self.quotes = {}            # code -> quote dict
        self.price_history = {}     # code -> list of (ts, price)
        self.flash_state = {}       # code -> ("up"|"down", expire_ts)
        self._flash_after_id = None
        self.last_error = None
        self.active_alerts = {}
        self.dismissed_alerts = set()
        self.row_hitboxes = []
        self.stop_event = threading.Event()
        self.wake_event = threading.Event()
        self._boss_hidden = False
        self._hotkey_thread_id = None

        self.win_w = self.s(182)
        self.win_h = self.s(94)
        self._drag_x = 0
        self._drag_y = 0
        self._dragging = False
        self._snap_rects_cache = []
        self._manage_win = None

        # Edge auto-hide state
        self._docked_edge = None
        self._hidden = False
        self._shown_pos = (int(self.cfg["window"].get("x", 1100)), int(self.cfg["window"].get("y", 260)))
        self._leave_ts = None

        # Tooltip state
        self._tip_win = None
        self._tip_after_id = None
        self._tip_stock_idx = None

        canvas_bg = CHROMA_KEY if self._use_chroma else THEMES.get(self.cfg["window"].get("theme", "light"), THEMES["light"])["bg"]
        self.canvas = tk.Canvas(self.root, bg=canvas_bg, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)

        self._apply_window_attrs()
        self._bind_events()
        self._render()
        self._update_docked_edge()

        self.worker = threading.Thread(target=self._poll_loop, daemon=True)
        self.worker.start()

        if IS_WIN:
            self.hotkey_worker = threading.Thread(target=self._hotkey_loop, daemon=True)
            self.hotkey_worker.start()

        self.root.after(150, self._edge_hide_tick)
        self.root.after(3000, self._config_watch_tick)

    def _hotkey_loop(self):
        if not IS_WIN:
            return
        # Global Boss Key: Alt + A (与加密币悬浮窗 Alt + C 区分)
        MOD_ALT = 0x0001
        MOD_NOREPEAT = 0x4000
        WM_HOTKEY = 0x0312
        HOTKEY_ID = 1002
        self._hotkey_thread_id = kernel32.GetCurrentThreadId()
        if not user32.RegisterHotKey(None, HOTKEY_ID, MOD_ALT | MOD_NOREPEAT, ord("A")):
            return
        msg = wt.MSG()
        try:
            while not self.stop_event.is_set():
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:
                    break
                if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                    try:
                        self.root.after(0, self._toggle_boss_hide)
                    except Exception:
                        break
        finally:
            user32.UnregisterHotKey(None, HOTKEY_ID)

    def _toggle_boss_hide(self):
        self._hide_tooltip()
        if self._boss_hidden:
            self._boss_hidden = False
            self._hidden = False
            self.root.deiconify()
            sx, sy = self._shown_pos
            self.root.geometry(f"{self.win_w}x{self.win_h}+{sx}+{sy}")
            self.root.attributes("-topmost", bool(self.cfg["window"].get("topmost", True)))
        else:
            self._boss_hidden = True
            self.root.withdraw()

    def s(self, px):
        return int(round(px * self.scale))

    def _save_cfg(self):
        self._config_mtime = save_config(self.cfg)

    def _apply_window_attrs(self):
        wcfg = self.cfg["window"]
        self.root.attributes("-topmost", bool(wcfg.get("topmost", True)))
        self.root.attributes("-alpha", float(wcfg.get("alpha", 0.92)))
        vx0, vy0, vx1, vy1 = get_virtual_screen_rect(self.root)
        x = int(wcfg.get("x", 1100))
        y = int(wcfg.get("y", 260))
        x = max(vx0, min(x, vx1 - 80))
        y = max(vy0, min(y, vy1 - 60))
        self._shown_pos = (x, y)
        self.root.geometry(f"+{x}+{y}")

    def _bind_events(self):
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        self.canvas.bind("<Button-3>", self._on_right_click)
        if IS_MAC:
            self.canvas.bind("<Button-2>", self._on_right_click)
            self.canvas.bind("<Control-Button-1>", self._on_right_click)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)

    # --- Tooltip ---

    def _hide_tooltip(self):
        if self._tip_after_id:
            try:
                self.root.after_cancel(self._tip_after_id)
            except Exception:
                pass
            self._tip_after_id = None
        if self._tip_win is not None:
            try:
                self._tip_win.destroy()
            except Exception:
                pass
            self._tip_win = None
        self._tip_stock_idx = None

    def _on_motion(self, event):
        if self._dragging or self._hidden:
            self._hide_tooltip()
            return
        hit = None
        for y0, y1, idx in self.row_hitboxes:
            if y0 <= event.y <= y1:
                hit = idx
                break
        if hit != self._tip_stock_idx:
            self._hide_tooltip()
            if hit is not None:
                self._tip_stock_idx = hit
                self._tip_after_id = self.root.after(450, lambda i=hit: self._show_tooltip(i))

    def _on_leave(self, _event=None):
        self._hide_tooltip()

    def _show_tooltip(self, stock_idx):
        if self._dragging or self._hidden or stock_idx >= len(self.cfg.get("stocks", [])):
            return
        st = self.cfg["stocks"][stock_idx]
        code = normalize_stock_code(st.get("code"))
        q = self.quotes.get(code)
        dec = st.get("decimals")
        name = (q.get("name") if q and q.get("name") else None) or st.get("name") or code

        lines = [f"{name} ({code})"]
        if q:
            lines.append(
                f"现价 {format_price(q['price'], code, dec)}  昨收 {format_price(q['prev_close'], code, dec)}  "
                f"涨跌 {q['pct']:+.2f}%"
            )
            if q.get("high") and q.get("low"):
                lines.append(
                    f"最高 {format_price(q['high'], code, dec)}  最低 {format_price(q['low'], code, dec)}"
                )

        shares = int(st.get("shares") or 0)
        cost = float(st.get("cost") or 0.0)
        if shares > 0:
            today_pnl, total_pnl, total_roe, mkt_val = calc_stock_pnl(st, q)
            cost_str = format_price(cost, code, dec) if cost > 0 else "--"
            mv_str = f"{mkt_val:,.0f}元" if mkt_val is not None else "--"
            lines.append(f"持仓: {shares:,}股 @ 成本 {cost_str} | 市值 {mv_str}")
            pnl_parts = []
            if today_pnl is not None:
                pnl_parts.append(f"今日 {today_pnl:+,.1f}元")
            if total_pnl is not None:
                pnl_parts.append(f"总浮盈 {total_pnl:+,.1f}元 ({total_roe:+.2f}%)")
            if pnl_parts:
                lines.append("盈亏: " + " | ".join(pnl_parts))

        alerts = []
        if st.get("alert_enabled", True):
            if st.get("alert_price_above") is not None:
                alerts.append(f"价≥{format_price(st['alert_price_above'], code, dec)}")
            if st.get("alert_price_below") is not None:
                alerts.append(f"价≤{format_price(st['alert_price_below'], code, dec)}")
            if st.get("alert_loss_cny") is not None:
                alerts.append(f"亏≥{st['alert_loss_cny']:g}元")
            if st.get("alert_profit_cny") is not None:
                alerts.append(f"盈≥{st['alert_profit_cny']:g}元")
        if alerts:
            lines.append("提醒: " + " | ".join(alerts))
        if st.get("note"):
            lines.append("备注: " + st["note"])

        t = THEMES.get(self.cfg["window"].get("theme", "light"), THEMES["light"])
        tip = tk.Toplevel(self.root)
        tip.overrideredirect(True)
        tip.attributes("-topmost", True)
        tip.configure(bg=t["tip_border"])
        font_fam, font_sz = resolve_font_settings(self.cfg["window"])
        lbl = tk.Label(
            tip,
            text="\n".join(lines),
            justify="left",
            bg=t["tip_bg"],
            fg=t["value"],
            font=(font_fam, max(8, font_sz - 1)),
            padx=7,
            pady=5,
        )
        lbl.pack(padx=1, pady=1)
        tip.update_idletasks()
        tw, th = tip.winfo_width(), tip.winfo_height()
        wx, wy = self.root.winfo_x(), self.root.winfo_y()
        ml, mt, mr, mb = get_monitor_work_rect(wx + self.win_w // 2, wy + self.win_h // 2, self.root)
        tx = wx - tw - 6
        if tx < ml:
            tx = wx + self.win_w + 6
        ty = max(mt + 4, min(wy, mb - th - 4))
        tip.geometry(f"+{tx}+{ty}")
        self._tip_win = tip

    # --- Drag & Magnetic Snap ---

    def _on_press(self, event):
        self._hide_tooltip()
        items = self.canvas.find_overlapping(event.x - 2, event.y - 2, event.x + 2, event.y + 2)
        for item in items:
            if "dismiss_alert" in self.canvas.gettags(item):
                self._dismiss_active_alerts()
                return
        if self.cfg["window"].get("locked", False):
            return
        if self._hidden:
            self._reveal_window()
        self._dragging = True
        self._drag_x = event.x_root - self.root.winfo_x()
        self._drag_y = event.y_root - self.root.winfo_y()
        self._snap_rects_cache = find_snap_target_rects()

    def _snap_position(self, nx, ny):
        w, h = self.win_w, self.win_h
        for tl, tt, tr, tb in self._snap_rects_cache:
            if abs(ny - tb) <= SNAP_DIST and (nx + w >= tl - SNAP_DIST and nx <= tr + SNAP_DIST):
                ny = tb + 2
                if abs(nx - tl) <= SNAP_DIST:
                    nx = tl
                elif abs((nx + w) - tr) <= SNAP_DIST:
                    nx = tr - w
            elif abs((ny + h) - tt) <= SNAP_DIST and (nx + w >= tl - SNAP_DIST and nx <= tr + SNAP_DIST):
                ny = tt - h - 2
                if abs(nx - tl) <= SNAP_DIST:
                    nx = tl
                elif abs((nx + w) - tr) <= SNAP_DIST:
                    nx = tr - w
            if abs((nx + w) - tl) <= SNAP_DIST and (ny + h >= tt - SNAP_DIST and ny <= tb + SNAP_DIST):
                nx = tl - w - 2
                if abs(ny - tt) <= SNAP_DIST:
                    ny = tt
                elif abs((ny + h) - tb) <= SNAP_DIST:
                    ny = tb - h
            elif abs(nx - tr) <= SNAP_DIST and (ny + h >= tt - SNAP_DIST and ny <= tb + SNAP_DIST):
                nx = tr + 2
                if abs(ny - tt) <= SNAP_DIST:
                    ny = tt
                elif abs((ny + h) - tb) <= SNAP_DIST:
                    ny = tb - h

        ml, mt, mr, mb = get_monitor_work_rect(nx + w // 2, ny + h // 2, self.root)
        if abs(nx - ml) <= EDGE_SNAP_DIST:
            nx = ml
        elif abs((nx + w) - mr) <= EDGE_SNAP_DIST:
            nx = mr - w
        if abs(ny - mt) <= EDGE_SNAP_DIST:
            ny = mt
        elif abs((ny + h) - mb) <= EDGE_SNAP_DIST:
            ny = mb - h
        return nx, ny

    def _on_drag(self, event):
        if not self._dragging:
            return
        nx = event.x_root - self._drag_x
        ny = event.y_root - self._drag_y
        nx, ny = self._snap_position(nx, ny)
        self.root.geometry(f"+{nx}+{ny}")

    def _on_release(self, _event):
        if self._dragging:
            self._dragging = False
            x, y = self.root.winfo_x(), self.root.winfo_y()
            self._shown_pos = (x, y)
            self.cfg["window"]["x"] = x
            self.cfg["window"]["y"] = y
            self._save_cfg()
            self._update_docked_edge()

    # --- Screen-Edge Auto-Hide & Hover Reveal ---

    def _update_docked_edge(self):
        if not self.cfg["window"].get("auto_hide", True):
            self._docked_edge = None
            return
        x, y = self._shown_pos
        ml, mt, mr, _mb = get_monitor_work_rect(x + self.win_w // 2, y + self.win_h // 2, self.root)
        if x <= ml + 4:
            self._docked_edge = "left"
        elif x + self.win_w >= mr - 4:
            self._docked_edge = "right"
        elif y <= mt + 4:
            self._docked_edge = "top"
        else:
            self._docked_edge = None

    def _hide_to_edge(self):
        if self._hidden or not self._docked_edge:
            return
        self._hide_tooltip()
        x, y = self._shown_pos
        ml, mt, mr, _mb = get_monitor_work_rect(x + self.win_w // 2, y + self.win_h // 2, self.root)
        if self._docked_edge == "left":
            hx, hy = ml - self.win_w + PEEK_PX, y
        elif self._docked_edge == "right":
            hx, hy = mr - PEEK_PX, y
        elif self._docked_edge == "top":
            hx, hy = x, mt - self.win_h + PEEK_PX
        else:
            return
        self._hidden = True
        self.root.geometry(f"+{hx}+{hy}")

    def _reveal_window(self):
        if not self._hidden:
            return
        self._hidden = False
        self._leave_ts = None
        sx, sy = self._shown_pos
        self.root.geometry(f"+{sx}+{sy}")

    def _edge_hide_tick(self):
        if self.stop_event.is_set():
            return
        try:
            if self._boss_hidden:
                self.root.after(150, self._edge_hide_tick)
                return
            auto_hide = bool(self.cfg["window"].get("auto_hide", True))
            if not auto_hide or not self._docked_edge or self._dragging or self.active_alerts:
                if self._hidden:
                    self._reveal_window()
                self._leave_ts = None
            elif self._manage_win is not None and self._manage_win.winfo_exists():
                if self._hidden:
                    self._reveal_window()
                self._leave_ts = None
            else:
                cx, cy = get_cursor_pos(self.root)
                wx, wy = self.root.winfo_x(), self.root.winfo_y()
                pad = 6
                inside = (wx - pad <= cx <= wx + self.win_w + pad) and (wy - pad <= cy <= wy + self.win_h + pad)
                if self._hidden:
                    if inside:
                        self._reveal_window()
                else:
                    if inside:
                        self._leave_ts = None
                    else:
                        now = time.time()
                        if self._leave_ts is None:
                            self._leave_ts = now
                        elif now - self._leave_ts >= 0.45:
                            self._hide_to_edge()
        except Exception:
            pass
        self.root.after(120, self._edge_hide_tick)

    # --- External Config Hot-Reload ---

    def _config_watch_tick(self):
        if self.stop_event.is_set():
            return
        try:
            if os.path.exists(CONFIG_PATH):
                mtime = os.path.getmtime(CONFIG_PATH)
                if mtime > self._config_mtime + 0.05:
                    self._config_mtime = mtime
                    new_cfg = load_config()
                    new_cfg["window"]["x"] = self._shown_pos[0]
                    new_cfg["window"]["y"] = self._shown_pos[1]
                    self.cfg = new_cfg
                    self.dismissed_alerts.clear()
                    self._evaluate_alerts(play_sound=False)
                    self._render()
                    self._update_docked_edge()
                    self._force_refresh()
        except Exception:
            pass
        self.root.after(3000, self._config_watch_tick)

    # --- Menus & Actions ---

    def _on_double_click(self, event):
        self._hide_tooltip()
        stock_idx = 0
        for y0, y1, idx in self.row_hitboxes:
            if y0 <= event.y <= y1:
                stock_idx = idx
                break
        self._open_manage(stock_idx)

    def _on_right_click(self, event):
        self._hide_tooltip()
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="搜索选股与仓位管理...", command=lambda: self._open_manage(0))
        menu.add_command(label="立即刷新行情", command=self._force_refresh)
        menu.add_separator()

        if self.active_alerts:
            menu.add_command(label="关闭当前提醒", command=self._dismiss_active_alerts)

        alerts_on = bool(self.cfg["settings"].get("alerts_enabled", True))
        menu.add_command(
            label=f"全局提醒：{'开（点击关闭）' if alerts_on else '关（点击开启）'}",
            command=self._toggle_alerts,
        )
        sound_on = bool(self.cfg["settings"].get("sound_enabled", True))
        menu.add_command(
            label=f"提示音：{'开' if sound_on else '关'}",
            command=self._toggle_sound,
        )
        spike_on = bool(self.cfg["settings"].get("spike_enabled", True))
        menu.add_command(
            label=f"{'✓ ' if spike_on else ''}异动雷达（5m急拉跌）",
            command=self._toggle_spike,
        )
        flash_on = bool(self.cfg["settings"].get("tick_flash", True))
        menu.add_command(
            label=f"{'✓ ' if flash_on else ''}价格跳动微闪",
            command=self._toggle_flash,
        )
        menu.add_separator()

        if IS_WIN:
            menu.add_command(label="老板键隐身 (Alt+A)", command=self._toggle_boss_hide)
        auto_hide = bool(self.cfg["window"].get("auto_hide", True))
        menu.add_command(
            label=f"{'✓ ' if auto_hide else ''}贴边自动隐藏",
            command=self._toggle_auto_hide,
        )
        theme_key = self.cfg["window"].get("theme", "light")
        if theme_key not in THEMES:
            theme_key = "light"
        theme_menu = tk.Menu(menu, tearoff=0)
        for tk_key in THEME_ORDER:
            mark = "✓ " if tk_key == theme_key else ""
            theme_menu.add_command(
                label=f"{mark}{THEMES[tk_key]['name']}",
                command=lambda k=tk_key: self._set_theme(k),
            )
        menu.add_cascade(label=f"皮肤主题（{THEMES[theme_key]['name']}）", menu=theme_menu)

        cur_font_raw = (self.cfg["window"].get("font_family") or "").strip()
        cur_font_label = cur_font_raw or "系统默认"
        cur_font_sz = int(self.cfg["window"].get("font_size") or 9)
        font_menu = tk.Menu(menu, tearoff=0)
        quick_fonts = ["系统默认"] + [f for f in PREFERRED_FONTS if f in set(get_available_fonts(self.root))]
        for fam in quick_fonts:
            mark = "✓ " if fam == cur_font_label else ""
            font_menu.add_command(label=f"{mark}{fam}", command=lambda f=fam: self._set_font_family(f))
        font_menu.add_separator()
        size_menu = tk.Menu(font_menu, tearoff=0)
        for sz in FONT_SIZES:
            mark = "✓ " if sz == cur_font_sz else ""
            size_menu.add_command(label=f"{mark}{sz} 号", command=lambda v=sz: self._set_font_size(v))
        font_menu.add_cascade(label=f"字号（当前 {cur_font_sz}）", menu=size_menu)
        font_menu.add_command(label="更多系统字体...", command=lambda: self._open_manage(0))
        menu.add_cascade(label=f"字体与字号（{cur_font_label} {cur_font_sz}）", menu=font_menu)

        alpha_menu = tk.Menu(menu, tearoff=0)
        cur_alpha = round(float(self.cfg["window"].get("alpha", 0.92)), 2)
        for label, val in [("100%", 1.0), ("92%", 0.92), ("80%", 0.8), ("60%", 0.6), ("40%", 0.4)]:
            mark = "✓ " if abs(cur_alpha - val) < 0.04 else ""
            alpha_menu.add_command(label=f"{mark}{label}", command=lambda v=val: self._set_alpha(v))
        menu.add_cascade(label="不透明度", menu=alpha_menu)

        topmost = bool(self.cfg["window"].get("topmost", True))
        menu.add_command(label=f"{'✓ ' if topmost else ''}窗口置顶", command=self._toggle_topmost)

        locked = bool(self.cfg["window"].get("locked", False))
        menu.add_command(label=f"{'✓ ' if locked else ''}锁定位置", command=self._toggle_locked)

        autostart = is_autostart_enabled()
        menu.add_command(label=f"{'✓ ' if autostart else ''}开机自动启动", command=self._toggle_autostart)

        menu.add_separator()
        menu.add_command(label="退出", command=self._quit)

        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _open_manage(self, initial_index=0):
        if self._hidden:
            self._reveal_window()
        if self._manage_win is not None and self._manage_win.winfo_exists():
            self._manage_win.lift()
            return
        self._manage_win = ManageDialog(self.root, self.cfg, self._on_config_saved, initial_index=initial_index)

    def _on_config_saved(self, new_cfg):
        self.cfg = new_cfg
        self._save_cfg()
        self.dismissed_alerts.clear()
        self.active_alerts.clear()
        self._apply_window_attrs()
        self._evaluate_alerts(play_sound=False)
        self._render()
        self._update_docked_edge()
        self._force_refresh()

    def _force_refresh(self):
        self.wake_event.set()

    def _dismiss_active_alerts(self):
        for k in list(self.active_alerts.keys()):
            self.dismissed_alerts.add(k)
        self.active_alerts.clear()
        self._render()

    def _toggle_alerts(self):
        cur = bool(self.cfg["settings"].get("alerts_enabled", True))
        self.cfg["settings"]["alerts_enabled"] = not cur
        if cur:
            self.active_alerts.clear()
        else:
            self.dismissed_alerts.clear()
        self._save_cfg()
        self._evaluate_alerts(play_sound=False)
        self._render()

    def _toggle_sound(self):
        cur = bool(self.cfg["settings"].get("sound_enabled", True))
        self.cfg["settings"]["sound_enabled"] = not cur
        self._save_cfg()

    def _toggle_spike(self):
        cur = bool(self.cfg["settings"].get("spike_enabled", True))
        self.cfg["settings"]["spike_enabled"] = not cur
        self._save_cfg()
        self._evaluate_alerts(play_sound=False)
        self._render()

    def _toggle_flash(self):
        cur = bool(self.cfg["settings"].get("tick_flash", True))
        self.cfg["settings"]["tick_flash"] = not cur
        if cur:
            self.flash_state.clear()
        self._save_cfg()
        self._render()

    def _toggle_auto_hide(self):
        cur = bool(self.cfg["window"].get("auto_hide", True))
        self.cfg["window"]["auto_hide"] = not cur
        self._save_cfg()
        if cur and self._hidden:
            self._reveal_window()
        self._update_docked_edge()

    def _set_theme(self, theme_key):
        if theme_key not in THEMES:
            return
        self.cfg["window"]["theme"] = theme_key
        self._save_cfg()
        self._render()

    def _set_font_family(self, family):
        self.cfg["window"]["font_family"] = "" if family == "系统默认" else family
        self._save_cfg()
        self._render()

    def _set_font_size(self, size):
        self.cfg["window"]["font_size"] = max(8, min(14, int(size)))
        self._save_cfg()
        self._render()
        self._update_docked_edge()

    def _set_alpha(self, val):
        self.cfg["window"]["alpha"] = val
        self._save_cfg()
        self.root.attributes("-alpha", val)

    def _toggle_topmost(self):
        cur = bool(self.cfg["window"].get("topmost", True))
        self.cfg["window"]["topmost"] = not cur
        self._save_cfg()
        self.root.attributes("-topmost", not cur)

    def _toggle_locked(self):
        cur = bool(self.cfg["window"].get("locked", False))
        self.cfg["window"]["locked"] = not cur
        self._save_cfg()

    def _toggle_autostart(self):
        set_autostart(not is_autostart_enabled())

    def _quit(self):
        self._hide_tooltip()
        self.stop_event.set()
        self.wake_event.set()
        if IS_WIN and self._hotkey_thread_id:
            try:
                user32.PostThreadMessageW(self._hotkey_thread_id, 0x0012, 0, 0)
            except Exception:
                pass
        self.root.destroy()

    # --- Market Data Polling ---

    def _poll_loop(self):
        session = requests.Session()
        while not self.stop_event.is_set():
            settings = self.cfg.get("settings", {})
            stocks = list(self.cfg.get("stocks", []))
            codes = []
            for st in stocks:
                c = normalize_stock_code(st.get("code"))
                if c and c not in codes:
                    codes.append(c)

            updated = {}
            err = None
            if codes:
                try:
                    updated = fetch_tencent_quotes(session, codes)
                except Exception as e:
                    err = str(e)

            if updated:
                now = time.time()
                win_sec = max(60, int(settings.get("spike_window_min", 5)) * 60)
                flash_on = bool(settings.get("tick_flash", True))
                name_changed = False
                for code, q in updated.items():
                    new_p = q["price"]
                    old_q = self.quotes.get(code)
                    old_p = old_q["price"] if old_q else None
                    if flash_on and old_p is not None and new_p != old_p:
                        self.flash_state[code] = ("up" if new_p > old_p else "down", now + 0.65)
                    hist = self.price_history.setdefault(code, [])
                    hist.append((now, new_p))
                    cutoff = now - win_sec
                    while hist and hist[0][0] < cutoff:
                        hist.pop(0)
                    # 若用户按代码直加导致名称仍是数字，自动回填真实中文简称
                    for st in self.cfg.get("stocks", []):
                        if normalize_stock_code(st.get("code")) == code:
                            if q.get("name") and (not st.get("name") or st["name"].isdigit()):
                                st["name"] = q["name"]
                                name_changed = True
                self.quotes.update(updated)
                if name_changed:
                    self._save_cfg()
                self.last_error = None
            elif err:
                self.last_error = "行情重连中"

            if not self.stop_event.is_set():
                try:
                    self.root.after(0, self._on_data_updated)
                except Exception:
                    break

            base_interval = max(1, int(settings.get("refresh_seconds", 3)))
            if settings.get("off_hours_throttle", True) and not is_ashare_trading_time():
                interval = max(base_interval, 60)
            else:
                interval = base_interval

            self.wake_event.wait(timeout=interval)
            self.wake_event.clear()

    def _on_data_updated(self):
        self._evaluate_alerts(play_sound=True)
        self._render()
        if self.flash_state:
            if self._flash_after_id:
                try:
                    self.root.after_cancel(self._flash_after_id)
                except Exception:
                    pass
            self._flash_after_id = self.root.after(700, self._clear_expired_flashes)

    def _clear_expired_flashes(self):
        self._flash_after_id = None
        now = time.time()
        expired = [k for k, (_d, exp) in self.flash_state.items() if now >= exp]
        for k in expired:
            self.flash_state.pop(k, None)
        if expired:
            self._render()

    def _evaluate_alerts(self, play_sound=True):
        settings = self.cfg.get("settings", {})
        if not settings.get("alerts_enabled", True):
            self.active_alerts.clear()
            return

        triggered_now = {}
        total_pnl_sum = 0.0
        has_pos = False

        for st in self.cfg.get("stocks", []):
            code = normalize_stock_code(st.get("code"))
            q = self.quotes.get(code)
            if not q:
                continue
            price = q["price"]
            name = (st.get("name") or q.get("name") or code)[:4]
            dec = st.get("decimals")
            _today_pnl, total_pnl, _roe, _mv = calc_stock_pnl(st, q)
            if total_pnl is not None:
                total_pnl_sum += total_pnl
                has_pos = True

            if not st.get("alert_enabled", True) or price is None or price <= 0:
                continue

            above = st.get("alert_price_above")
            if above is not None and price >= above:
                triggered_now[f"{code}:above"] = f"{name}≥{format_price(above, code, dec)}"

            below = st.get("alert_price_below")
            if below is not None and price <= below:
                triggered_now[f"{code}:below"] = f"{name}≤{format_price(below, code, dec)}"

            loss_cny = st.get("alert_loss_cny")
            if loss_cny is not None and total_pnl is not None and total_pnl <= -abs(loss_cny):
                triggered_now[f"{code}:loss"] = f"{name}亏{abs(total_pnl):.0f}"

            profit_cny = st.get("alert_profit_cny")
            if profit_cny is not None and total_pnl is not None and total_pnl >= abs(profit_cny):
                triggered_now[f"{code}:profit"] = f"{name}盈{total_pnl:.0f}"

            if settings.get("spike_enabled", True) and is_ashare_trading_time():
                sp_thr = st.get("spike_pct")
                if sp_thr is None:
                    sp_thr = float(settings.get("spike_default_pct", 2.0))
                hist = self.price_history.get(code, [])
                if len(hist) >= 2 and sp_thr > 0:
                    vals = [p for _ts, p in hist]
                    lo, hi = min(vals), max(vals)
                    up_pct = ((price - lo) / lo * 100.0) if lo > 0 else 0.0
                    dn_pct = ((hi - price) / hi * 100.0) if hi > 0 else 0.0
                    if up_pct >= sp_thr:
                        triggered_now[f"{code}:spike_up"] = f"{name}急拉+{up_pct:.1f}%"
                    elif dn_pct >= sp_thr:
                        triggered_now[f"{code}:spike_dn"] = f"{name}急跌-{dn_pct:.1f}%"

        total_loss = settings.get("total_loss_alert")
        if has_pos and total_loss is not None and total_pnl_sum <= -abs(total_loss):
            triggered_now["total:loss"] = f"总亏{abs(total_pnl_sum):.0f}元"

        for k in list(self.dismissed_alerts):
            if k not in triggered_now:
                self.dismissed_alerts.discard(k)

        new_trigger = False
        new_active = {}
        for k, msg in triggered_now.items():
            if k in self.dismissed_alerts:
                continue
            if k not in self.active_alerts:
                new_trigger = True
            new_active[k] = msg

        self.active_alerts = new_active
        if new_trigger:
            if self._hidden:
                self._reveal_window()
            if play_sound and settings.get("sound_enabled", True):
                play_alert_sound(self.root)

    # --- Rendering (红涨绿跌极简圆角卡片) ---

    def _draw_rounded_card(self, w, h, r, fill, outline):
        c = self.canvas
        x0, y0, x1, y1 = 1, 1, w - 2, h - 2
        c.create_rectangle(x0 + r, y0, x1 - r, y1, fill=fill, outline="")
        c.create_rectangle(x0, y0 + r, x1, y1 - r, fill=fill, outline="")
        c.create_oval(x0, y0, x0 + 2 * r, y0 + 2 * r, fill=fill, outline="")
        c.create_oval(x1 - 2 * r, y0, x1, y0 + 2 * r, fill=fill, outline="")
        c.create_oval(x0, y1 - 2 * r, x0 + 2 * r, y1, fill=fill, outline="")
        c.create_oval(x1 - 2 * r, y1 - 2 * r, x1, y1, fill=fill, outline="")
        c.create_arc(x0, y0, x0 + 2 * r, y0 + 2 * r, start=90, extent=90, style="arc", outline=outline)
        c.create_arc(x1 - 2 * r, y0, x1, y0 + 2 * r, start=0, extent=90, style="arc", outline=outline)
        c.create_arc(x0, y1 - 2 * r, x0 + 2 * r, y1, start=180, extent=90, style="arc", outline=outline)
        c.create_arc(x1 - 2 * r, y1 - 2 * r, x1, y1, start=270, extent=90, style="arc", outline=outline)
        c.create_line(x0 + r, y0, x1 - r, y0, fill=outline)
        c.create_line(x0 + r, y1, x1 - r, y1, fill=outline)
        c.create_line(x0, y0 + r, x0, y1 - r, fill=outline)
        c.create_line(x1, y0 + r, x1, y1 - r, fill=outline)

    def _dir_color(self, val, theme):
        if val is None or abs(val) < 1e-9:
            return theme["flat"]
        return theme["up"] if val > 0 else theme["down"]

    def _render(self):
        t = THEMES.get(self.cfg["window"].get("theme", "light"), THEMES["light"])
        stocks = self.cfg.get("stocks", [])

        font_fam, font_sz = resolve_font_settings(self.cfg["window"])
        fs_ratio = font_sz / 9.0

        pad_x = self.s(7)
        pad_y = self.s(4)
        row_h = self.s(int(round(23 * fs_ratio)))
        pnl_h = self.s(int(round(16 * fs_ratio)))
        footer_h = self.s(int(round(20 * fs_ratio)))
        alert_h = self.s(int(round(22 * fs_ratio)))
        width = self.s(int(round(182 * fs_ratio)))

        sub_sz = max(7, font_sz - 1)
        font_main = (font_fam, font_sz)
        font_val = (font_fam, font_sz)
        font_pct = (font_fam, sub_sz)
        font_sub = (font_fam, sub_sz)
        font_alert = (font_fam, sub_sz, "bold")

        pos_count = 0
        sum_today_pnl = 0.0
        sum_total_pnl = 0.0
        has_today_pnl = False
        has_total_pnl = False
        for st in stocks:
            code = normalize_stock_code(st.get("code"))
            if int(st.get("shares") or 0) > 0:
                pos_count += 1
                tp, tot, _roe, _mv = calc_stock_pnl(st, self.quotes.get(code))
                if tp is not None:
                    sum_today_pnl += tp
                    has_today_pnl = True
                if tot is not None:
                    sum_total_pnl += tot
                    has_total_pnl = True

        show_total = pos_count >= 2 and (has_today_pnl or has_total_pnl)
        show_alert = bool(self.active_alerts)
        show_error = bool(self.last_error) and not self.quotes

        total_h = pad_y * 2
        for st in stocks:
            total_h += row_h
            if int(st.get("shares") or 0) > 0:
                total_h += pnl_h
        if show_total:
            total_h += footer_h
        if show_error:
            total_h += footer_h
        if show_alert:
            total_h += alert_h + self.s(2)

        self.win_w = width
        self.win_h = total_h
        self.canvas.delete("all")
        if not self._use_chroma:
            self.root.configure(bg=t["bg"])
            self.canvas.config(bg=t["bg"])
        self.canvas.config(width=width, height=total_h)
        if self._boss_hidden:
            return
        if self._hidden:
            self.root.geometry(f"{width}x{total_h}")
        else:
            sx, sy = self._shown_pos
            self.root.geometry(f"{width}x{total_h}+{sx}+{sy}")

        if self._use_chroma:
            self._draw_rounded_card(width, total_h, self.s(7), t["bg"], t["border"])
        else:
            self.canvas.create_rectangle(1, 1, width - 2, total_h - 2, fill=t["bg"], outline=t["border"])

        self.row_hitboxes = []
        y = pad_y
        pct_right_x = width - pad_x
        price_right_x = width - pad_x - self.s(int(round(46 * fs_ratio)))

        for idx, st in enumerate(stocks):
            code = normalize_stock_code(st.get("code"))
            q = self.quotes.get(code)
            raw_name = st.get("name") or (q.get("name") if q else None) or code[2:]
            disp_name = raw_name[:5]
            shares = int(st.get("shares") or 0)
            has_pos = shares > 0
            block_h = row_h + (pnl_h if has_pos else 0)
            y_start = y

            stock_alerted = any(k.startswith(f"{code}:") for k in self.active_alerts)
            if stock_alerted:
                self.canvas.create_rectangle(
                    self.s(3), y + 1, width - self.s(3), y + block_h - 1,
                    fill=t["alert_bg"], outline="",
                )

            cy = y + row_h // 2
            self.canvas.create_text(pad_x, cy, text=disp_name, anchor="w", font=font_main, fill=t["label"])

            price = q["price"] if q else None
            pct = q["pct"] if q else None
            price_str = format_price(price, code, st.get("decimals"))
            pct_str = f"{pct:+.2f}%" if pct is not None else "--"

            val_color = t["value"]
            fl = self.flash_state.get(code)
            if fl and time.time() < fl[1]:
                val_color = t["up"] if fl[0] == "up" else t["down"]
            pct_color = self._dir_color(pct, t)

            self.canvas.create_text(price_right_x, cy, text=price_str, anchor="e", font=font_val, fill=val_color)
            self.canvas.create_text(pct_right_x, cy, text=pct_str, anchor="e", font=font_pct, fill=pct_color)
            y += row_h

            if has_pos:
                today_pnl, total_pnl, total_roe, _mv = calc_stock_pnl(st, q)
                sy = y + pnl_h // 2 - self.s(1)
                if today_pnl is not None:
                    left_sub = f"今{format_cny(today_pnl)}"
                    left_col = self._dir_color(today_pnl, t)
                else:
                    left_sub = f"{shares}股"
                    left_col = t["muted"]

                if total_pnl is not None and total_roe is not None:
                    right_sub = f"总{format_cny(total_pnl)}({total_roe:+.1f}%)"
                    right_col = self._dir_color(total_pnl, t)
                else:
                    right_sub = "填成本算总盈"
                    right_col = t["muted"]

                self.canvas.create_text(pad_x, sy, text=left_sub, anchor="w", font=font_sub, fill=left_col)
                self.canvas.create_text(pct_right_x, sy, text=right_sub, anchor="e", font=font_sub, fill=right_col)
                y += pnl_h

            self.row_hitboxes.append((y_start, y, idx))

            is_last_block = (idx == len(stocks) - 1) and not show_total and not show_error and not show_alert
            if not is_last_block:
                self.canvas.create_line(pad_x - self.s(1), y, width - pad_x + self.s(1), y, fill=t["divider"])

        if show_total:
            cy = y + footer_h // 2
            left_txt = f"今{format_cny(sum_today_pnl)}" if has_today_pnl else "合计"
            left_col = self._dir_color(sum_today_pnl, t) if has_today_pnl else t["label"]
            right_txt = f"总{format_cny(sum_total_pnl)}" if has_total_pnl else "--"
            right_col = self._dir_color(sum_total_pnl, t) if has_total_pnl else t["muted"]
            self.canvas.create_text(pad_x, cy, text=left_txt, anchor="w", font=font_sub, fill=left_col)
            self.canvas.create_text(pct_right_x, cy, text=right_txt, anchor="e", font=font_sub, fill=right_col)
            y += footer_h
            if show_error or show_alert:
                self.canvas.create_line(pad_x - self.s(1), y, width - pad_x + self.s(1), y, fill=t["divider"])

        if show_error:
            cy = y + footer_h // 2
            self.canvas.create_text(width // 2, cy, text=self.last_error, anchor="center", font=font_sub, fill=t["up"])
            y += footer_h

        if show_alert:
            y += self.s(2)
            first_msg = next(iter(self.active_alerts.values()))
            extra = f"+{len(self.active_alerts) - 1}" if len(self.active_alerts) > 1 else ""
            banner_txt = f"⚠{first_msg}{extra}"
            self.canvas.create_rectangle(
                self.s(4), y, width - self.s(4), y + alert_h - self.s(2),
                fill=t["alert_bg"], outline="",
            )
            ay = y + (alert_h - self.s(2)) // 2
            self.canvas.create_text(pad_x, ay, text=banner_txt, anchor="w", font=font_alert, fill=t["alert_fg"])
            self.canvas.create_text(
                pct_right_x, ay, text="[关]", anchor="e", font=font_alert,
                fill=t["alert_btn"], tags=("dismiss_alert",),
            )

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    if not acquire_single_instance():
        sys.exit(0)
    app = AShareMonitorApp()
    app.run()
