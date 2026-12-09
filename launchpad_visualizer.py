import argparse
import colorsys
from dataclasses import asdict, dataclass, field
import json
import math
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

try:
    import pyaudiowpatch as pyaudio
except ImportError:
    print("Missing dependency 'PyAudioWPatch'. Install with:")
    print("    pip install PyAudioWPatch")
    sys.exit(1)

try:
    import mido
except ImportError:
    print("Missing dependency 'mido'/'python-rtmidi'. Install with:")
    print("    pip install mido python-rtmidi")
    sys.exit(1)


# ==========================================================================
# Launchpad MK2 硬件常量与 Pattern 定义
# ==========================================================================

GRID_SIZE = 8
TOP_LEDS = [104, 105, 106, 107, 108, 109, 110, 111]
RIGHT_LEDS = [19, 29, 39, 49, 59, 69, 79, 89]
MK2_SYSEX_HEADER = [0x00, 0x20, 0x29, 0x02, 0x18]
MK2_CMD_SET_RGB = 0x0B

TOP_PREV_PRESET_CC = 104
TOP_NEXT_PRESET_CC = 105
TOP_ROTATE_CCW_CC = 106
TOP_ROTATE_CW_CC = 107

MIDI_CH_DEFAULT = 0
MIDI_CH_USER = 5

PATTERN_RADIAL_1 = "radial_1"
PATTERN_RADIAL_2 = "radial_2"
PATTERN_RADIAL_2_DIAG = "radial_2_diag"
PATTERN_RADIAL_4 = "radial_4"
PATTERN_RADIAL_8 = "radial_8"
PATTERN_COLUMN_8 = "column_8"
PATTERN_CROSS_QUAD_OUT = "cross_quad_out"
PATTERN_CROSS_QUAD_IN = "cross_quad_in"
PATTERN_CORNERS_IN_4 = "corners_in_4"
PATTERN_CORNERS_IN_2_DIAG = "corners_in_2_diag"
PATTERN_CORNERS_IN_1 = "corners_in_1"
PATTERN_CORNER_BASS_MID_FAN_4 = "corner_bass_mid_fan_4"
PATTERN_CORNER_BASS_MID_FAN_2_DIAG = "corner_bass_mid_fan_2_diag"
PATTERN_CORNER_BASS_MID_FAN_1 = "corner_bass_mid_fan_1"
PATTERN_CORNER_BASS_MID_HV_4 = "corner_bass_mid_hv_4"
PATTERN_CORNER_BASS_MID_HV_2_DIAG = "corner_bass_mid_hv_2_diag"
PATTERN_CORNER_BASS_MID_HV_1 = "corner_bass_mid_hv_1"

PATTERN_ORDER = [
    PATTERN_RADIAL_1,
    PATTERN_RADIAL_2,
    PATTERN_RADIAL_2_DIAG,
    PATTERN_RADIAL_4,
    PATTERN_RADIAL_8,
    PATTERN_COLUMN_8,
    PATTERN_CROSS_QUAD_OUT,
    PATTERN_CROSS_QUAD_IN,
    PATTERN_CORNERS_IN_4,
    PATTERN_CORNERS_IN_2_DIAG,
    PATTERN_CORNERS_IN_1,
    PATTERN_CORNER_BASS_MID_FAN_4,
    PATTERN_CORNER_BASS_MID_FAN_2_DIAG,
    PATTERN_CORNER_BASS_MID_FAN_1,
    PATTERN_CORNER_BASS_MID_HV_4,
    PATTERN_CORNER_BASS_MID_HV_2_DIAG,
    PATTERN_CORNER_BASS_MID_HV_1,
]

PATTERN_SPECS = {
    PATTERN_RADIAL_1: {"label": "径向 1 频段", "bands": 1, "kind": "radial"},
    PATTERN_RADIAL_2: {"label": "径向 2 频段", "bands": 2, "kind": "radial"},
    PATTERN_RADIAL_2_DIAG: {"label": "径向 2 频段·对角同频", "bands": 2, "kind": "radial_2_diag"},
    PATTERN_RADIAL_4: {"label": "径向 4 频段", "bands": 4, "kind": "radial"},
    PATTERN_RADIAL_8: {"label": "径向 8 频段", "bands": 8, "kind": "radial"},
    PATTERN_COLUMN_8: {"label": "柱状 8 频段", "bands": 8, "kind": "column"},
    PATTERN_CROSS_QUAD_OUT: {"label": "十字+四角外扩 (6频段)", "bands": 6, "kind": "cross_quad_out"},
    PATTERN_CROSS_QUAD_IN: {"label": "十字+四角内扩 (6频段)", "bands": 6, "kind": "cross_quad_in"},
    PATTERN_CORNERS_IN_4: {"label": "四角向中心内扩 (4频段)", "bands": 4, "kind": "corners_in_4"},
    PATTERN_CORNERS_IN_2_DIAG: {"label": "四角对角向中心 (2频段)", "bands": 2, "kind": "corners_in_2_diag"},
    PATTERN_CORNERS_IN_1: {"label": "四角向中心内扩 (1频段)", "bands": 1, "kind": "corners_in_1"},
    PATTERN_CORNER_BASS_MID_FAN_4: {"label": "四角低频臂+中4格扇扩 (4频段)", "bands": 4, "kind": "corner_bass_mid"},
    PATTERN_CORNER_BASS_MID_FAN_2_DIAG: {"label": "四角低频臂+中4格扇扩·对角 (2频段)", "bands": 2, "kind": "corner_bass_mid"},
    PATTERN_CORNER_BASS_MID_FAN_1: {"label": "四角低频臂+中4格扇扩 (1频段)", "bands": 1, "kind": "corner_bass_mid"},
    PATTERN_CORNER_BASS_MID_HV_4: {"label": "四角低频臂+中4格横纵扩 (4频段)", "bands": 4, "kind": "corner_bass_mid"},
    PATTERN_CORNER_BASS_MID_HV_2_DIAG: {"label": "四角低频臂+中4格横纵扩·对角 (2频段)", "bands": 2, "kind": "corner_bass_mid"},
    PATTERN_CORNER_BASS_MID_HV_1: {"label": "四角低频臂+中4格横纵扩 (1频段)", "bands": 1, "kind": "corner_bass_mid"},
}

DEFAULT_BUTTON_MAP_CH1 = {
    PATTERN_RADIAL_1: 89,
    PATTERN_RADIAL_2: 79,
    PATTERN_RADIAL_2_DIAG: 69,
    PATTERN_RADIAL_4: 59,
    PATTERN_RADIAL_8: 49,
    PATTERN_COLUMN_8: 39,
    PATTERN_CROSS_QUAD_OUT: 29,
    PATTERN_CROSS_QUAD_IN: 19,
    PATTERN_CORNERS_IN_4: 88,
    PATTERN_CORNERS_IN_2_DIAG: 78,
    PATTERN_CORNERS_IN_1: 68,
    PATTERN_CORNER_BASS_MID_FAN_4: 58,
    PATTERN_CORNER_BASS_MID_FAN_2_DIAG: 48,
    PATTERN_CORNER_BASS_MID_FAN_1: 38,
    PATTERN_CORNER_BASS_MID_HV_4: 28,
    PATTERN_CORNER_BASS_MID_HV_2_DIAG: 18,
    PATTERN_CORNER_BASS_MID_HV_1: 87,
}

DEFAULT_BUTTON_MAP_CH6 = dict(DEFAULT_BUTTON_MAP_CH1)

DEFAULT_ROTATE_CCW_CH1 = TOP_ROTATE_CCW_CC
DEFAULT_ROTATE_CW_CH1 = TOP_ROTATE_CW_CC
DEFAULT_ROTATE_CCW_CH6 = TOP_ROTATE_CCW_CC
DEFAULT_ROTATE_CW_CH6 = TOP_ROTATE_CW_CC

DEFAULT_STOP_NOTES_CH1 = [77]
DEFAULT_STOP_NOTES_CH6 = [77]

DEFAULT_BASS_COLOR_LOW = [0, 72, 255]
DEFAULT_BASS_COLOR_HIGH = [255, 152, 0]

DEFAULT_BASS_MAX_DB = -12.0
DEFAULT_BASS_FLOOR_DB = -55.0


def get_app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


CONFIG_PATH = os.path.join(get_app_dir(), "launchpad_mk2_config.json")
COLOR_PRESETS_PATH = os.path.join(get_app_dir(), "launchpad_mk2_rgb_presets.json")


def led_grid_note(row, col):
    row = max(0, min(GRID_SIZE - 1, row))
    col = max(0, min(GRID_SIZE - 1, col))
    return 10 * (row + 1) + (col + 1)


def note_to_grid_rc(note_val):
    if not isinstance(note_val, int):
        return None
    tens = note_val // 10
    ones = note_val % 10
    if 1 <= tens <= 8 and 1 <= ones <= 8:
        return tens - 1, ones - 1
    return None


def rotate_coords(row, col, quarter_turns: int):
    k = int(quarter_turns) % 4
    r, c = row, col
    for _ in range(k):
        r, c = (GRID_SIZE - 1) - c, r
    return r, c


def unrotate_coords(phys_r, phys_c, quarter_turns: int):
    k = int(quarter_turns) % 4
    return rotate_coords(phys_r, phys_c, (-k) % 4)


def rotate_grid_8x8(grid_8x8, quarter_turns: int):
    k = int(quarter_turns) % 4
    out = [[None] * GRID_SIZE for _ in range(GRID_SIZE)]
    for lr in range(GRID_SIZE):
        for lc in range(GRID_SIZE):
            pr, pc = rotate_coords(lr, lc, k)
            out[pr][pc] = grid_8x8[lr][lc]
    return out


# ==========================================================================
# 颜色预设（包含 8x8 网格 + 低频弱/强颜色）
# ==========================================================================

def make_default_grid_rgb_8x8() -> list:
    row_colors = [
        [255, 35, 30],
        [255, 115, 20],
        [245, 210, 25],
        [45, 235, 75],
        [25, 215, 220],
        [45, 125, 255],
        [155, 75, 255],
        [255, 55, 170],
    ]
    grid = []
    for r in range(GRID_SIZE):
        row_cols = []
        base = row_colors[r]
        for c in range(GRID_SIZE):
            c_shift = (c - 3.5) * 14.0
            rr = max(0, min(255, int(round(base[0] + c_shift * 0.4))))
            gg = max(0, min(255, int(round(base[1] - c_shift * 0.25))))
            bb = max(0, min(255, int(round(base[2] + c_shift * 0.45))))
            row_cols.append([rr, gg, bb])
        grid.append(row_cols)
    return grid


def _sanitize_rgb_triple(raw, fallback):
    if isinstance(raw, (list, tuple)) and len(raw) == 3:
        try:
            return [
                max(0, min(255, int(round(float(raw[0]))))),
                max(0, min(255, int(round(float(raw[1]))))),
                max(0, min(255, int(round(float(raw[2]))))),
            ]
        except (TypeError, ValueError):
            pass
    return [int(fallback[0]), int(fallback[1]), int(fallback[2])]


def _sanitize_grid_rgb_8x8(raw) -> list:
    fallback = make_default_grid_rgb_8x8()
    if not isinstance(raw, list) or len(raw) != GRID_SIZE:
        return fallback
    out = []
    for r in range(GRID_SIZE):
        row_raw = raw[r]
        if not isinstance(row_raw, list) or len(row_raw) != GRID_SIZE:
            return fallback
        clean_row = []
        for c in range(GRID_SIZE):
            clean_row.append(_sanitize_rgb_triple(row_raw[c], fallback[r][c]))
        out.append(clean_row)
    return out


def _normalize_preset_entry(raw_entry) -> dict:
    if isinstance(raw_entry, dict):
        return {
            "grid": _sanitize_grid_rgb_8x8(raw_entry.get("grid")),
            "bass_color_low": _sanitize_rgb_triple(raw_entry.get("bass_color_low"), DEFAULT_BASS_COLOR_LOW),
            "bass_color_high": _sanitize_rgb_triple(raw_entry.get("bass_color_high"), DEFAULT_BASS_COLOR_HIGH),
        }
    return {
        "grid": _sanitize_grid_rgb_8x8(raw_entry),
        "bass_color_low": list(DEFAULT_BASS_COLOR_LOW),
        "bass_color_high": list(DEFAULT_BASS_COLOR_HIGH),
    }


def _clone_preset_entry(entry: dict) -> dict:
    norm = _normalize_preset_entry(entry)
    return {
        "grid": [[list(cell) for cell in row] for row in norm["grid"]],
        "bass_color_low": list(norm["bass_color_low"]),
        "bass_color_high": list(norm["bass_color_high"]),
    }


def get_builtin_rgb_presets() -> dict:
    p1 = make_default_grid_rgb_8x8()
    p2 = [
        [[40, 220, 255] if (r + c) % 2 == 0 else [220, 60, 255] for c in range(GRID_SIZE)]
        for r in range(GRID_SIZE)
    ]
    p3 = [
        [[255, 55, 35] if r < 4 else [35, 175, 255] for c in range(GRID_SIZE)]
        for r in range(GRID_SIZE)
    ]
    p4 = [
        [[255, 190, 40] if (r == c or r + c == 7) else [30, 140, 255] for c in range(GRID_SIZE)]
        for r in range(GRID_SIZE)
    ]
    return {
        "默认彩虹网格": {
            "grid": p1,
            "bass_color_low": [0, 72, 255],
            "bass_color_high": [255, 152, 0],
        },
        "青紫棋盘格": {
            "grid": p2,
            "bass_color_low": [25, 180, 255],
            "bass_color_high": [230, 50, 255],
        },
        "下赤焰上冰蓝": {
            "grid": p3,
            "bass_color_low": [255, 45, 25],
            "bass_color_high": [30, 210, 255],
        },
        "金芒星海": {
            "grid": p4,
            "bass_color_low": [20, 110, 255],
            "bass_color_high": [255, 200, 35],
        },
    }


class RgbPresetStore:
    def __init__(self, path=COLOR_PRESETS_PATH):
        self.path = path
        self.presets = self._load()

    def _load(self) -> dict:
        data = get_builtin_rgb_presets()
        if not os.path.exists(self.path):
            self._save_dict(data)
            return data
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                loaded = {}
                for name, entry_raw in raw.items():
                    if isinstance(name, str):
                        loaded[name] = _normalize_preset_entry(entry_raw)
                if loaded:
                    return loaded
        except Exception as e:
            print(f"Failed to load RGB presets: {e}")
        return data

    def _save_dict(self, d: dict):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Failed to save RGB presets: {e}")

    def names(self) -> list:
        return list(self.presets.keys())

    def get(self, name: str):
        entry = self.presets.get(name)
        return _clone_preset_entry(entry) if entry is not None else None

    def save_preset(self, name: str, grid_8x8: list, bass_color_low=None, bass_color_high=None):
        low_c = _sanitize_rgb_triple(
            bass_color_low if bass_color_low is not None else DEFAULT_BASS_COLOR_LOW,
            DEFAULT_BASS_COLOR_LOW,
        )
        high_c = _sanitize_rgb_triple(
            bass_color_high if bass_color_high is not None else DEFAULT_BASS_COLOR_HIGH,
            DEFAULT_BASS_COLOR_HIGH,
        )
        self.presets[name] = {
            "grid": _sanitize_grid_rgb_8x8(grid_8x8),
            "bass_color_low": low_c,
            "bass_color_high": high_c,
        }
        self._save_dict(self.presets)

    def delete_preset(self, name: str):
        if name in self.presets:
            del self.presets[name]
            self._save_dict(self.presets)


# ==========================================================================
# 每个 Pattern 独立的参数配置 + 全局参数配置
# ==========================================================================

@dataclass
class PatternParams:
    fps: float = 60.0
    gain: float = 8.0
    smoothing: float = 0.35
    freq_min: float = 35.0
    freq_max: float = 16000.0
    high_freq_boost: float = 4.0
    freq_tilt_power: float = 2.4
    spectrum_scale: float = 5.0
    rotation_quarter_turns: int = 0

    grid_palette: list = field(default_factory=make_default_grid_rgb_8x8)

    grid_bass_brightness_depth: float = 0.70
    grid_bass_temp_shift: float = 160.0
    grid_bass_temp_mix: float = 1.0

    bass_freq_max: float = 140.0
    bass_gain: float = 1.35
    bass_smoothing: float = 0.35
    bass_min_brightness: float = 0.04
    bass_max_brightness: float = 1.00
    bass_color_low: list = field(default_factory=lambda: list(DEFAULT_BASS_COLOR_LOW))
    bass_color_high: list = field(default_factory=lambda: list(DEFAULT_BASS_COLOR_HIGH))


def make_default_pattern_configs() -> dict:
    cfgs = {}
    for pid in PATTERN_ORDER:
        p = PatternParams()
        if pid in (PATTERN_RADIAL_4, PATTERN_CORNERS_IN_4, PATTERN_CORNERS_IN_2_DIAG):
            p.smoothing = 0.30
        elif pid == PATTERN_COLUMN_8:
            p.smoothing = 0.35
        cfgs[pid] = p
    return cfgs


def _clean_note_list(raw):
    if not isinstance(raw, list):
        return []
    out = []
    seen = set()
    for item in raw:
        try:
            n = int(item)
        except (TypeError, ValueError):
            continue
        if 0 <= n <= 127 and n not in seen:
            seen.add(n)
            out.append(n)
    return out


def _clean_pattern_map(raw, fallback):
    res = dict(fallback)
    if isinstance(raw, dict):
        for pid in PATTERN_ORDER:
            if pid in raw:
                try:
                    n = int(raw[pid])
                    if 0 <= n <= 127:
                        res[pid] = n
                except (TypeError, ValueError):
                    pass
    return res


def _clean_db_val(val, fallback, min_v=-120.0, max_v=12.0):
    try:
        x = float(val)
        if math.isfinite(x):
            return max(min_v, min(max_v, x))
    except (TypeError, ValueError):
        pass
    return float(fallback)


@dataclass
class AppConfig:
    active_pattern: str = PATTERN_RADIAL_4
    grid_stopped: bool = False
    active_preset_name: str = "默认彩虹网格"
    bass_max_db: float = DEFAULT_BASS_MAX_DB
    bass_floor_db: float = DEFAULT_BASS_FLOOR_DB
    patterns: dict = field(default_factory=make_default_pattern_configs)
    button_map_ch1: dict = field(default_factory=lambda: dict(DEFAULT_BUTTON_MAP_CH1))
    button_map_ch6: dict = field(default_factory=lambda: dict(DEFAULT_BUTTON_MAP_CH6))
    rotate_ccw_ch1: int = TOP_ROTATE_CCW_CC
    rotate_cw_ch1: int = TOP_ROTATE_CW_CC
    rotate_ccw_ch6: int = TOP_ROTATE_CCW_CC
    rotate_cw_ch6: int = TOP_ROTATE_CW_CC
    stop_notes_ch1: list = field(default_factory=lambda: list(DEFAULT_STOP_NOTES_CH1))
    stop_notes_ch6: list = field(default_factory=lambda: list(DEFAULT_STOP_NOTES_CH6))

    def get_active_params(self) -> PatternParams:
        if self.active_pattern not in self.patterns:
            self.patterns[self.active_pattern] = PatternParams()
        return self.patterns[self.active_pattern]

    def to_dict(self) -> dict:
        return {
            "active_pattern": self.active_pattern,
            "grid_stopped": self.grid_stopped,
            "active_preset_name": self.active_preset_name,
            "bass_max_db": float(self.bass_max_db),
            "bass_floor_db": float(self.bass_floor_db),
            "patterns": {pid: asdict(p) for pid, p in self.patterns.items()},
            "button_map_ch1": dict(self.button_map_ch1),
            "button_map_ch6": dict(self.button_map_ch6),
            "rotate_ccw_ch1": TOP_ROTATE_CCW_CC,
            "rotate_cw_ch1": TOP_ROTATE_CW_CC,
            "rotate_ccw_ch6": TOP_ROTATE_CCW_CC,
            "rotate_cw_ch6": TOP_ROTATE_CW_CC,
            "stop_notes_ch1": list(self.stop_notes_ch1),
            "stop_notes_ch6": list(self.stop_notes_ch6),
        }

    def save(self, path=CONFIG_PATH):
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Failed to save config: {e}")

    @classmethod
    def load(cls, path=CONFIG_PATH) -> "AppConfig":
        cfg = cls()
        if not os.path.exists(path):
            return cfg
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return cfg
            active = data.get("active_pattern", PATTERN_RADIAL_4)
            if active in PATTERN_SPECS:
                cfg.active_pattern = active

            cfg.grid_stopped = bool(data.get("grid_stopped", False))
            if isinstance(data.get("active_preset_name"), str):
                cfg.active_preset_name = data["active_preset_name"]

            raw_patterns = data.get("patterns", {})
            if "bass_max_db" in data:
                cfg.bass_max_db = _clean_db_val(data.get("bass_max_db"), DEFAULT_BASS_MAX_DB)
            elif isinstance(raw_patterns, dict):
                for src in raw_patterns.values():
                    if isinstance(src, dict) and "bass_max_db" in src:
                        cfg.bass_max_db = _clean_db_val(src.get("bass_max_db"), DEFAULT_BASS_MAX_DB)
                        break

            if "bass_floor_db" in data:
                cfg.bass_floor_db = _clean_db_val(data.get("bass_floor_db"), DEFAULT_BASS_FLOOR_DB)
            if cfg.bass_floor_db >= cfg.bass_max_db - 5.0:
                cfg.bass_floor_db = cfg.bass_max_db - 40.0

            if isinstance(raw_patterns, dict):
                for pid in PATTERN_ORDER:
                    base = PatternParams()
                    defaults = asdict(base)
                    src = raw_patterns.get(pid, {})
                    if isinstance(src, dict):
                        for k, v in src.items():
                            if k in defaults:
                                setattr(base, k, v)
                    base.rotation_quarter_turns = int(base.rotation_quarter_turns) % 4
                    base.grid_palette = _sanitize_grid_rgb_8x8(base.grid_palette)
                    base.bass_color_low = _sanitize_rgb_triple(base.bass_color_low, DEFAULT_BASS_COLOR_LOW)
                    base.bass_color_high = _sanitize_rgb_triple(base.bass_color_high, DEFAULT_BASS_COLOR_HIGH)
                    cfg.patterns[pid] = base

            cfg.button_map_ch1 = _clean_pattern_map(
                data.get("button_map_ch1"), DEFAULT_BUTTON_MAP_CH1
            )
            cfg.button_map_ch6 = _clean_pattern_map(
                data.get("button_map_ch6"), DEFAULT_BUTTON_MAP_CH6
            )
            cfg.stop_notes_ch1 = _clean_note_list(data.get("stop_notes_ch1"))
            cfg.stop_notes_ch6 = _clean_note_list(data.get("stop_notes_ch6"))
        except Exception as e:
            print(f"Failed to load config, using defaults: {e}")
        return cfg


# ==========================================================================
# 颜色与低频调制辅助函数
# ==========================================================================

def rgb255_to_mk2(r, g, b):
    return (
        max(0, min(63, int(round(r / 255.0 * 63)))),
        max(0, min(63, int(round(g / 255.0 * 63)))),
        max(0, min(63, int(round(b / 255.0 * 63)))),
    )


def clamp63(val):
    return max(0, min(63, int(round(val))))


def clamp255(val):
    return max(0.0, min(255.0, float(val)))


def lerp_rgb255(c1, c2, t):
    t = max(0.0, min(1.0, float(t)))
    return (
        c1[0] + (c2[0] - c1[0]) * t,
        c1[1] + (c2[1] - c1[1]) * t,
        c1[2] + (c2[2] - c1[2]) * t,
    )


def apply_bass_to_rgb255(rgb255_val, bass_level, p: PatternParams):
    b = max(0.0, min(1.0, float(bass_level)))

    temp_factor = (b - 0.5) * 2.0
    shift = float(p.grid_bass_temp_shift) * temp_factor
    warmed = (
        clamp255(rgb255_val[0] + shift),
        clamp255(rgb255_val[1] + shift * 0.3),
        clamp255(rgb255_val[2] - shift),
    )
    temp_mix = max(0.0, min(1.0, float(p.grid_bass_temp_mix)))
    toned = lerp_rgb255(rgb255_val, warmed, temp_mix)

    depth = max(0.0, float(p.grid_bass_brightness_depth))
    low_mult = max(0.08, 1.0 - depth * 0.85)
    high_mult = 1.0 + depth * 0.25
    brightness_mult = low_mult + (high_mult - low_mult) * (b ** 0.75)

    return (
        clamp255(toned[0] * brightness_mult),
        clamp255(toned[1] * brightness_mult),
        clamp255(toned[2] * brightness_mult),
    )


def scale_rgb255_to_mk2(rgb255_val, brightness):
    b = max(0.0, float(brightness))
    return rgb255_to_mk2(
        rgb255_val[0] * b,
        rgb255_val[1] * b,
        rgb255_val[2] * b,
    )


# ==========================================================================
# 各 Pattern 空间激活条件计算
# ==========================================================================

def build_radial_cell_meta(n_bands: int, diagonal_same_band: bool = False):
    n_bands = max(1, int(n_bands))
    max_r = math.hypot(3.5, 3.5)
    center = (GRID_SIZE - 1) / 2.0

    meta = [[None] * GRID_SIZE for _ in range(GRID_SIZE)]
    for row in range(GRID_SIZE):
        for col in range(GRID_SIZE):
            dx = col - center
            dy = row - center
            norm_dist = min(1.0, math.hypot(dx, dy) / max_r)
            angle_deg = (math.degrees(math.atan2(dy, dx)) + 360.0) % 360.0
            if diagonal_same_band and n_bands == 2:
                quad = min(3, int(angle_deg / 90.0))
                sector = 0 if quad in (0, 2) else 1
            else:
                sector = min(n_bands - 1, int(angle_deg / (360.0 / n_bands)))
            meta[row][col] = (sector, norm_dist)
    return meta


def build_cross_quad_meta(inward_corners: bool):
    center = 3.5
    max_center_dist = math.hypot(3.5, 3.5)
    max_corner_dist = math.hypot(2.0, 2.0)

    meta = [[None] * GRID_SIZE for _ in range(GRID_SIZE)]
    for row in range(GRID_SIZE):
        for col in range(GRID_SIZE):
            is_h_mid = row in (3, 4)
            is_v_mid = col in (3, 4)

            if is_h_mid or is_v_mid:
                if is_h_mid and is_v_mid:
                    band_idx = 0 if (row == 3 and col == 3) else 1
                elif is_h_mid:
                    band_idx = 0 if row == 3 else 1
                else:
                    band_idx = 0 if col == 3 else 1

                if is_h_mid and not is_v_mid:
                    norm_pos = min(1.0, abs(col - center) / 3.5)
                elif is_v_mid and not is_h_mid:
                    norm_pos = min(1.0, abs(row - center) / 3.5)
                else:
                    norm_pos = 0.0
            else:
                bottom = row <= 2
                left = col <= 2
                if bottom and left:
                    band_idx = 2
                    corner_r, corner_c = 0.0, 0.0
                elif bottom and not left:
                    band_idx = 3
                    corner_r, corner_c = 0.0, 7.0
                elif not bottom and left:
                    band_idx = 4
                    corner_r, corner_c = 7.0, 0.0
                else:
                    band_idx = 5
                    corner_r, corner_c = 7.0, 7.0

                if inward_corners:
                    d_corner = math.hypot(row - corner_r, col - corner_c)
                    norm_pos = min(1.0, d_corner / max_corner_dist)
                else:
                    d_center = math.hypot(row - center, col - center)
                    norm_pos = min(1.0, d_center / max_center_dist)

            meta[row][col] = (band_idx, norm_pos)
    return meta


def build_corners_inward_meta(mode: str):
    max_quad_dist = math.hypot(3.0, 3.0)
    meta = [[None] * GRID_SIZE for _ in range(GRID_SIZE)]

    for row in range(GRID_SIZE):
        for col in range(GRID_SIZE):
            bottom = row < 4
            left = col < 4
            if bottom and left:
                quad_idx = 0
                corner_r, corner_c = 0.0, 0.0
            elif bottom and not left:
                quad_idx = 1
                corner_r, corner_c = 0.0, 7.0
            elif not bottom and left:
                quad_idx = 2
                corner_r, corner_c = 7.0, 0.0
            else:
                quad_idx = 3
                corner_r, corner_c = 7.0, 7.0

            d_corner = math.hypot(row - corner_r, col - corner_c)
            norm_pos = min(1.0, d_corner / max_quad_dist)

            if mode == PATTERN_CORNERS_IN_4:
                band_idx = quad_idx
            elif mode == PATTERN_CORNERS_IN_2_DIAG:
                band_idx = 0 if quad_idx in (0, 3) else 1
            else:
                band_idx = 0

            meta[row][col] = (band_idx, norm_pos)
    return meta


def build_corner_bass_mid_meta(pattern_id: str):
    is_hv = "hv" in pattern_id
    if "4" in pattern_id:
        mid_bands = 4
    elif "2_diag" in pattern_id:
        mid_bands = 2
    else:
        mid_bands = 1

    corner_arms = {}
    corners = [
        (0, 0, +1, +1),
        (0, 7, +1, -1),
        (7, 0, -1, +1),
        (7, 7, -1, -1),
    ]
    for cr, cc, dr_sign, dc_sign in corners:
        for step in range(5):
            r_arm = cr + step * dr_sign
            if 0 <= r_arm < GRID_SIZE:
                prev = corner_arms.get((r_arm, cc))
                d_norm = step / 4.0
                if prev is None or d_norm < prev:
                    corner_arms[(r_arm, cc)] = d_norm
            c_arm = cc + step * dc_sign
            if 0 <= c_arm < GRID_SIZE:
                prev = corner_arms.get((cr, c_arm))
                d_norm = step / 4.0
                if prev is None or d_norm < prev:
                    corner_arms[(cr, c_arm)] = d_norm

    center = 3.5
    max_fan_dist = math.hypot(3.5, 3.5)

    meta = [[{"kind": None}] * GRID_SIZE for _ in range(GRID_SIZE)]
    for r in range(GRID_SIZE):
        for c in range(GRID_SIZE):
            if (r, c) in corner_arms:
                meta[r][c] = {
                    "kind": "bass_arm",
                    "band_idx": -1,
                    "norm_pos": corner_arms[(r, c)],
                }
            else:
                if r < center and c < center:
                    slot = 0
                elif r < center and c >= center:
                    slot = 1
                elif r >= center and c < center:
                    slot = 2
                else:
                    slot = 3

                if mid_bands == 4:
                    band_idx = slot
                elif mid_bands == 2:
                    band_idx = 0 if slot in (0, 3) else 1
                else:
                    band_idx = 0

                norm_pos = 0.0 if is_hv else min(1.0, math.hypot(r - center, c - center) / max_fan_dist)
                meta[r][c] = {
                    "kind": "mid_cell",
                    "slot": slot,
                    "band_idx": band_idx,
                    "norm_pos": norm_pos,
                }
    return meta


def compute_logical_rgb_frame(
    cur_pid: str,
    spec: dict,
    levels,
    bass_level: float,
    p: PatternParams,
    radial_meta,
    radial_2_diag_meta,
    cross_out_meta,
    cross_in_meta,
    corners_in_meta,
    corner_bass_mid_meta,
):
    off = (0.0, 0.0, 0.0)
    frame = [[off] * GRID_SIZE for _ in range(GRID_SIZE)]
    kind = spec["kind"]
    n_bands = len(levels)

    def cell_rgb(r, c):
        base = p.grid_palette[r][c]
        return apply_bass_to_rgb255(base, bass_level, p)

    if kind == "radial":
        for r in range(GRID_SIZE):
            for c in range(GRID_SIZE):
                sector, norm_dist = radial_meta[r][c]
                sec_level = float(levels[sector % n_bands])
                if sec_level > 1e-4 and norm_dist <= sec_level:
                    frame[r][c] = cell_rgb(r, c)

    elif kind == "radial_2_diag":
        for r in range(GRID_SIZE):
            for c in range(GRID_SIZE):
                sector, norm_dist = radial_2_diag_meta[r][c]
                sec_level = float(levels[sector % n_bands])
                if sec_level > 1e-4 and norm_dist <= sec_level:
                    frame[r][c] = cell_rgb(r, c)

    elif kind == "column":
        for c in range(GRID_SIZE):
            band_lvl = float(levels[c])
            if band_lvl <= 1e-4:
                continue
            height = int(round(band_lvl * GRID_SIZE))
            for r in range(height):
                frame[r][c] = cell_rgb(r, c)

    elif kind in ("cross_quad_out", "cross_quad_in"):
        meta_grid = cross_out_meta if kind == "cross_quad_out" else cross_in_meta
        for r in range(GRID_SIZE):
            for c in range(GRID_SIZE):
                band_idx, norm_pos = meta_grid[r][c]
                band_lvl = float(levels[band_idx])
                if band_lvl > 1e-4 and norm_pos <= band_lvl:
                    frame[r][c] = cell_rgb(r, c)

    elif kind in (PATTERN_CORNERS_IN_4, PATTERN_CORNERS_IN_2_DIAG, PATTERN_CORNERS_IN_1):
        for r in range(GRID_SIZE):
            for c in range(GRID_SIZE):
                band_idx, norm_pos = corners_in_meta[r][c]
                band_lvl = float(levels[band_idx % n_bands])
                if band_lvl > 1e-4 and norm_pos <= band_lvl:
                    frame[r][c] = cell_rgb(r, c)

    elif kind == "corner_bass_mid":
        is_hv = "hv" in cur_pid
        if bass_level > 1e-4:
            for r in range(GRID_SIZE):
                for c in range(GRID_SIZE):
                    cell = corner_bass_mid_meta[r][c]
                    if cell["kind"] == "bass_arm" and cell["norm_pos"] <= bass_level:
                        frame[r][c] = cell_rgb(r, c)

        if not is_hv:
            for r in range(GRID_SIZE):
                for c in range(GRID_SIZE):
                    cell = corner_bass_mid_meta[r][c]
                    if cell["kind"] == "mid_cell":
                        b_lvl = float(levels[cell["band_idx"] % n_bands])
                        if b_lvl > 1e-4 and cell["norm_pos"] <= b_lvl:
                            frame[r][c] = cell_rgb(r, c)
        else:
            slot_coords = [
                (3, 3, -1, -1),
                (3, 4, -1, +1),
                (4, 3, +1, -1),
                (4, 4, +1, +1),
            ]
            for sr, sc, dr_s, dc_s in slot_coords:
                cell = corner_bass_mid_meta[sr][sc]
                b_lvl = float(levels[cell["band_idx"] % n_bands])
                if b_lvl <= 1e-4:
                    continue
                reach = int(round(b_lvl * 3.0))
                for step in range(reach + 1):
                    rr = sr + step * dr_s
                    if 0 <= rr < GRID_SIZE:
                        frame[rr][sc] = cell_rgb(rr, sc)
                    cc = sc + step * dc_s
                    if 0 <= cc < GRID_SIZE:
                        frame[sr][cc] = cell_rgb(sr, cc)

    return frame


# ==========================================================================
# MIDI / Launchpad MK2 输出与按键监听
# ==========================================================================

def find_launchpad_output_port():
    for name in mido.get_output_names():
        if "launchpad" in name.lower():
            return name
    return None


def find_launchpad_input_port(preferred_output_name=None):
    inputs = mido.get_input_names()
    if preferred_output_name and preferred_output_name in inputs:
        return preferred_output_name
    for name in inputs:
        if "launchpad" in name.lower():
            return name
    return None


class LaunchpadMK2:
    def __init__(self, port_name):
        self.port_name = port_name
        self.port = mido.open_output(port_name)
        self.all_grid_notes = [
            led_grid_note(row, col)
            for row in range(GRID_SIZE)
            for col in range(GRID_SIZE)
        ]
        self.prev_grid_rgb = {}
        self.prev_side_rgb = {}
        self.flash_led = None
        self.flash_until = 0.0
        self.flash_rgb63 = (63, 63, 63)
        self.clear()

    def trigger_button_flash(self, led_id, rgb63=(63, 63, 63), duration=0.25):
        self.flash_led = led_id
        self.flash_rgb63 = rgb63
        self.flash_until = time.monotonic() + duration

    def set_led_rgb63(self, led_id, rgb63, cache_dict):
        r, g, b = clamp63(rgb63[0]), clamp63(rgb63[1]), clamp63(rgb63[2])
        rgb_tuple = (r, g, b)
        if cache_dict.get(led_id) == rgb_tuple:
            return
        msg = mido.Message("sysex", data=MK2_SYSEX_HEADER + [MK2_CMD_SET_RGB, led_id, r, g, b])
        self.port.send(msg)
        cache_dict[led_id] = rgb_tuple

    def clear_grid_only(self):
        for led_id in self.all_grid_notes:
            self.set_led_rgb63(led_id, (0, 0, 0), self.prev_grid_rgb)

    def clear(self):
        self.clear_grid_only()
        for led_id in TOP_LEDS + RIGHT_LEDS:
            self.set_led_rgb63(led_id, (0, 0, 0), self.prev_side_rgb)

    def render(self, grid_rgb63_frame, side_rgb63, grid_stopped=False):
        if grid_stopped:
            self.clear_grid_only()
        else:
            for row in range(GRID_SIZE):
                for col in range(GRID_SIZE):
                    led_id = led_grid_note(row, col)
                    self.set_led_rgb63(led_id, grid_rgb63_frame[row][col], self.prev_grid_rgb)

        for led_id in TOP_LEDS:
            self.set_led_rgb63(led_id, side_rgb63, self.prev_side_rgb)

        flashing = time.monotonic() < self.flash_until
        for led_id in RIGHT_LEDS:
            if flashing and led_id == self.flash_led:
                self.set_led_rgb63(led_id, self.flash_rgb63, self.prev_side_rgb)
            else:
                self.set_led_rgb63(led_id, side_rgb63, self.prev_side_rgb)

    def close(self):
        try:
            self.clear()
        except Exception:
            pass
        try:
            self.port.close()
        except Exception:
            pass

    def test_pattern(self, p: PatternParams):
        rot_k = int(p.rotation_quarter_turns) % 4
        rotated_palette = rotate_grid_8x8(p.grid_palette, rot_k)
        for row in range(GRID_SIZE):
            for col in range(GRID_SIZE):
                led_id = led_grid_note(row, col)
                c_rgb = rotated_palette[row][col]
                self.set_led_rgb63(led_id, rgb255_to_mk2(*c_rgb), self.prev_grid_rgb)
                time.sleep(0.01)
        side_test = rgb255_to_mk2(*p.bass_color_high)
        for led_id in TOP_LEDS + RIGHT_LEDS:
            self.set_led_rgb63(led_id, side_test, self.prev_side_rgb)


# ==========================================================================
# 音频采集与频谱/分贝分析
# ==========================================================================

class AudioAnalyzer:
    def __init__(self, samplerate, chunk, n_bands: int, p: PatternParams):
        self.samplerate = samplerate
        self.chunk = chunk
        self.n_bands = max(1, int(n_bands))
        self.levels = np.zeros(self.n_bands, dtype=np.float32)
        self.bass_level = 0.0
        self.bass_db = -80.0
        self.window = np.hanning(chunk).astype(np.float32)
        self.rebuild_bands(self.n_bands, p)

    def rebuild_bands(self, n_bands: int, p: PatternParams):
        new_n = max(1, int(n_bands))
        if new_n != self.n_bands:
            self.n_bands = new_n
            self.levels = np.zeros(self.n_bands, dtype=np.float32)

        nyquist = self.samplerate * 0.5
        f_max = min(float(p.freq_max), nyquist * 0.95)
        f_min = max(20.0, min(float(p.freq_min), f_max * 0.5))

        edges = np.logspace(np.log10(f_min), np.log10(f_max), self.n_bands + 1)
        freqs = np.fft.rfftfreq(self.chunk, d=1.0 / self.samplerate)

        self.bin_ranges = []
        self.band_weights = np.ones(self.n_bands, dtype=np.float32)

        boost = float(p.high_freq_boost)
        power = float(p.freq_tilt_power)

        for i in range(self.n_bands):
            lo = int(np.searchsorted(freqs, edges[i]))
            hi = int(max(lo + 1, np.searchsorted(freqs, edges[i + 1])))
            self.bin_ranges.append((lo, min(hi, len(freqs))))

            if self.n_bands > 1:
                band_pos = i / (self.n_bands - 1)
                self.band_weights[i] = 1.0 + max(0.0, boost - 1.0) * (band_pos ** power)
            else:
                self.band_weights[i] = 1.0

        bass_lo = int(np.searchsorted(freqs, f_min))
        bass_hi = int(max(bass_lo + 1, np.searchsorted(freqs, float(p.bass_freq_max))))
        self.bass_bins = (bass_lo, min(bass_hi, len(freqs)))

    def process(self, samples, p: PatternParams, bass_max_db: float, bass_floor_db: float):
        windowed = samples * self.window
        spectrum = np.abs(np.fft.rfft(windowed))

        raw = np.zeros(self.n_bands, dtype=np.float32)
        for i, (lo, hi) in enumerate(self.bin_ranges):
            if hi > lo:
                seg = spectrum[lo:hi]
                band_energy = 0.65 * np.mean(seg) + 0.35 * np.max(seg)
                raw[i] = band_energy * self.band_weights[i]

        scale = max(0.5, float(p.spectrum_scale))
        raw = np.log1p(raw * float(p.gain)) / scale
        raw = np.clip(raw, 0.0, 1.0)

        smoothing = max(0.0, min(0.95, float(p.smoothing)))
        for i in range(self.n_bands):
            if raw[i] > self.levels[i]:
                self.levels[i] = raw[i]
            else:
                self.levels[i] = (
                    self.levels[i] * smoothing
                    + raw[i] * (1.0 - smoothing)
                )

        b_lo, b_hi = self.bass_bins
        if b_hi > b_lo:
            bass_seg = spectrum[b_lo:b_hi]
            win_amp_corr = 2.0 / max(1.0, float(np.sum(self.window)))
            rms_amp = float(np.sqrt(np.mean((bass_seg * win_amp_corr) ** 2))) * max(0.05, float(p.bass_gain))
            inst_db = 20.0 * math.log10(max(rms_amp, 1e-6))
        else:
            inst_db = -80.0

        bass_smoothing = max(0.0, min(0.95, float(p.bass_smoothing)))
        if inst_db > self.bass_db:
            self.bass_db = self.bass_db * 0.25 + inst_db * 0.75
        else:
            self.bass_db = self.bass_db * bass_smoothing + inst_db * (1.0 - bass_smoothing)

        db_max = float(bass_max_db)
        db_floor = float(bass_floor_db)
        if db_max <= db_floor + 1e-3:
            db_floor = db_max - 40.0

        norm_db = (self.bass_db - db_floor) / (db_max - db_floor)
        self.bass_level = float(max(0.0, min(1.0, norm_db)))

        return self.levels.copy(), float(self.bass_level), float(self.bass_db)


def list_devices():
    p = pyaudio.PyAudio()
    print("\n=== Audio output (loopback) devices ===")
    try:
        wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
    except OSError:
        print("WASAPI not available on this system.")
        p.terminate()
        return
    default_speakers = p.get_device_info_by_index(wasapi_info["defaultOutputDevice"])
    print(f"Default output device: {default_speakers['name']}")
    for loopback in p.get_loopback_device_info_generator():
        print(f"  [{loopback['index']}] {loopback['name']}")
    p.terminate()

    print("\n=== MIDI output devices ===")
    for name in mido.get_output_names():
        print(f"  {name}")
    print("\n=== MIDI input devices ===")
    for name in mido.get_input_names():
        print(f"  {name}")
    print()


def get_default_loopback_device(p):
    wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
    default_speakers = p.get_device_info_by_index(wasapi_info["defaultOutputDevice"])
    if not default_speakers.get("isLoopbackDevice", False):
        for loopback in p.get_loopback_device_info_generator():
            if default_speakers["name"] in loopback["name"]:
                return loopback
        raise RuntimeError(
            "Could not find a loopback device matching your default output. "
            "Run with --list-devices to see what's available."
        )
    return default_speakers


# ==========================================================================
# 后台音频 + MIDI 渲染与多键并行监听引擎
# ==========================================================================

class VisualizerEngine:
    def __init__(
        self,
        cfg: AppConfig,
        preset_store: RgbPresetStore,
        status_callback=None,
        pattern_callback=None,
        midi_callback=None,
        held_keys_callback=None,
        preset_callback=None,
        bass_callback=None,
        midi_learn_callback=None,
    ):
        self.cfg = cfg
        self.preset_store = preset_store
        self.status_callback = status_callback
        self.pattern_callback = pattern_callback
        self.midi_callback = midi_callback
        self.held_keys_callback = held_keys_callback
        self.preset_callback = preset_callback
        self.bass_callback = bass_callback
        self.midi_learn_callback = midi_learn_callback

        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.rebuild_flag = threading.Event()
        self.test_requested = threading.Event()
        self.flash_led = None
        self.flash_signal = threading.Event()
        self.thread = None
        self.midi_in_thread = None
        self.running = False
        self._last_switch_ts = 0.0
        self._last_rot_ts = 0.0
        self._last_preset_ts = 0.0

        self.pattern_switch_locked = False
        self.held_grid_notes = set()
        self.latest_bass_level = 0.0
        self.latest_bass_db = -80.0
        self._learn_target = None  # e.g. ("stop", "ch1") or ("pattern", ("ch6", pid))

    def set_learn_target(self, target):
        with self.lock:
            self._learn_target = target

    def get_learn_target(self):
        with self.lock:
            return self._learn_target

    def _set_status(self, text):
        if self.status_callback:
            try:
                self.status_callback(text)
            except Exception:
                pass

    def _notify_pattern(self, pid):
        if self.pattern_callback:
            try:
                self.pattern_callback(pid)
            except Exception:
                pass

    def _notify_midi(self, text):
        if self.midi_callback:
            try:
                self.midi_callback(text)
            except Exception:
                pass

    def _notify_held_keys(self):
        if self.held_keys_callback:
            try:
                with self.lock:
                    snap = sorted(self.held_grid_notes)
                self.held_keys_callback(snap)
            except Exception:
                pass

    def _notify_preset_changed(self, preset_name):
        if self.preset_callback:
            try:
                self.preset_callback(preset_name)
            except Exception:
                pass

    def _notify_bass(self, bass_val, bass_db):
        if self.bass_callback:
            try:
                self.bass_callback(bass_val, bass_db)
            except Exception:
                pass

    def _notify_midi_learned(self, target, note_num):
        if self.midi_learn_callback:
            try:
                self.midi_learn_callback(target, note_num)
            except Exception:
                pass

    def set_pattern_switch_locked(self, locked: bool):
        with self.lock:
            self.pattern_switch_locked = bool(locked)

    def is_pattern_switch_locked(self) -> bool:
        with self.lock:
            return bool(self.pattern_switch_locked)

    def get_held_grid_notes_snapshot(self):
        with self.lock:
            return sorted(self.held_grid_notes)

    def get_latest_bass_snapshot(self):
        with self.lock:
            return float(self.latest_bass_level), float(self.latest_bass_db)

    def request_rebuild(self):
        self.rebuild_flag.set()

    def request_test_pattern(self):
        self.test_requested.set()

    def set_grid_stopped(self, stopped: bool, reason=""):
        with self.lock:
            self.cfg.grid_stopped = bool(stopped)
            self.cfg.save(CONFIG_PATH)
            pid = self.cfg.active_pattern
        if stopped:
            self._set_status(f"8x8 频谱已停止 [{reason}] | {PATTERN_SPECS[pid]['label']}")
        else:
            self._set_status(f"8x8 频谱已恢复 [{reason}] | {PATTERN_SPECS[pid]['label']}")

    def step_color_preset(self, delta: int, source="顶部按键"):
        now = time.monotonic()
        if now - self._last_preset_ts < 0.12:
            return
        self._last_preset_ts = now

        names = self.preset_store.names()
        if not names:
            return

        with self.lock:
            cur_name = self.cfg.active_preset_name
            if cur_name in names:
                idx = (names.index(cur_name) + int(delta)) % len(names)
            else:
                idx = 0
            target_name = names[idx]
            entry = self.preset_store.get(target_name)
            if entry is not None:
                p = self.cfg.get_active_params()
                p.grid_palette = entry["grid"]
                p.bass_color_low = list(entry["bass_color_low"])
                p.bass_color_high = list(entry["bass_color_high"])
                self.cfg.active_preset_name = target_name
                self.cfg.save(CONFIG_PATH)
                pid = self.cfg.active_pattern

        self.rebuild_flag.set()
        self._notify_preset_changed(target_name)
        self._set_status(f"[{source}] 切换颜色预设: {target_name} ({PATTERN_SPECS[pid]['label']})")

    def rotate_active_pattern(self, delta_quarter_turns: int, source="顶部第3/4键"):
        now = time.monotonic()
        if now - self._last_rot_ts < 0.12:
            return
        self._last_rot_ts = now

        with self.lock:
            p = self.cfg.get_active_params()
            p.rotation_quarter_turns = (int(p.rotation_quarter_turns) + int(delta_quarter_turns)) % 4
            deg = p.rotation_quarter_turns * 90
            pid = self.cfg.active_pattern
            self.cfg.save(CONFIG_PATH)

        self.rebuild_flag.set()
        self._notify_pattern(pid)
        self._set_status(f"[{source}] {PATTERN_SPECS[pid]['label']} 旋转至 {deg}°")

    def select_pattern(self, pid: str, source="UI", note_pressed=None, resume_grid=True):
        if pid not in PATTERN_SPECS:
            return
        if source != "UI" and self.is_pattern_switch_locked():
            self._set_status(f"调色面板打开中：已拦截 [{source}] 切换 Pattern")
            return

        now = time.monotonic()
        if now - self._last_switch_ts < 0.12:
            return
        self._last_switch_ts = now

        with self.lock:
            self.cfg.active_pattern = pid
            if resume_grid:
                self.cfg.grid_stopped = False
            self.cfg.save(CONFIG_PATH)

        if note_pressed is not None and note_pressed in RIGHT_LEDS:
            self.flash_led = note_pressed
            self.flash_signal.set()

        self.rebuild_flag.set()
        self._notify_pattern(pid)
        self._set_status(f"模式 [{source}]: {PATTERN_SPECS[pid]['label']}")

    def _get_channel_tables_locked(self, ch: int):
        if ch == MIDI_CH_USER:
            raw_map = self.cfg.button_map_ch6
            stop_list = self.cfg.stop_notes_ch6
        else:
            raw_map = self.cfg.button_map_ch1
            stop_list = self.cfg.stop_notes_ch1

        note_to_pattern = {}
        for pid, note_val in raw_map.items():
            if pid in PATTERN_SPECS and isinstance(note_val, int) and 0 <= note_val <= 127:
                note_to_pattern[note_val] = pid
        return note_to_pattern, set(stop_list)

    def start(self):
        if self.running:
            return
        self.stop_event.clear()
        self.running = True
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=2.0)
        self.running = False

    def _snapshot_active(self):
        with self.lock:
            pid = self.cfg.active_pattern
            params = PatternParams(**asdict(self.cfg.get_active_params()))
            params.grid_palette = [[list(cell) for cell in row] for row in params.grid_palette]
            params.bass_color_low = list(params.bass_color_low)
            params.bass_color_high = list(params.bass_color_high)
            stopped = bool(self.cfg.grid_stopped)
            bass_max_db = float(self.cfg.bass_max_db)
            bass_floor_db = float(self.cfg.bass_floor_db)
        return pid, params, stopped, bass_max_db, bass_floor_db

    def _midi_input_loop(self, in_port_name):
        try:
            with mido.open_input(in_port_name) as in_port:
                while not self.stop_event.is_set():
                    held_changed = False
                    for msg in in_port.iter_pending():
                        if msg.type == "note_on":
                            if note_to_grid_rc(msg.note) is not None:
                                with self.lock:
                                    if msg.velocity > 0:
                                        if msg.note not in self.held_grid_notes:
                                            self.held_grid_notes.add(msg.note)
                                            held_changed = True
                                    else:
                                        if msg.note in self.held_grid_notes:
                                            self.held_grid_notes.discard(msg.note)
                                            held_changed = True
                        elif msg.type == "note_off":
                            if note_to_grid_rc(msg.note) is not None:
                                with self.lock:
                                    if msg.note in self.held_grid_notes:
                                        self.held_grid_notes.discard(msg.note)
                                        held_changed = True

                        pressed_num = None
                        msg_kind = ""
                        if msg.type == "note_on" and msg.velocity > 0:
                            pressed_num = msg.note
                            msg_kind = f"Note={msg.note} Vel={msg.velocity}"
                        elif msg.type == "control_change" and msg.value > 0:
                            pressed_num = msg.control
                            msg_kind = f"CC={msg.control} Val={msg.value}"

                        if pressed_num is None:
                            continue

                        ch = getattr(msg, "channel", MIDI_CH_DEFAULT)
                        ch_disp = ch + 1
                        with self.lock:
                            held_snap = sorted(self.held_grid_notes)
                        held_str = f" | 按住8x8: {held_snap}" if held_snap else ""
                        self._notify_midi(f"输入 [Ch {ch_disp}]: {msg_kind}{held_str}")

                        with self.lock:
                            learn_target = self._learn_target
                            if learn_target is not None:
                                self._learn_target = None

                        if learn_target is not None:
                            self._notify_midi_learned(learn_target, pressed_num)
                            continue

                        if msg.type == "control_change" and pressed_num == TOP_PREV_PRESET_CC:
                            self.step_color_preset(-1, source=f"顶部键{pressed_num}")
                            continue
                        if msg.type == "control_change" and pressed_num == TOP_NEXT_PRESET_CC:
                            self.step_color_preset(+1, source=f"顶部键{pressed_num}")
                            continue

                        if msg.type == "control_change" and pressed_num == TOP_ROTATE_CCW_CC:
                            self.rotate_active_pattern(-1, source=f"Ch{ch_disp} 顶部第3键({pressed_num})")
                            continue
                        if msg.type == "control_change" and pressed_num == TOP_ROTATE_CW_CC:
                            self.rotate_active_pattern(+1, source=f"Ch{ch_disp} 顶部第4键({pressed_num})")
                            continue

                        with self.lock:
                            note_to_pattern, stop_notes = self._get_channel_tables_locked(ch)

                        if pressed_num in note_to_pattern:
                            pid = note_to_pattern[pressed_num]
                            self.select_pattern(
                                pid,
                                source=f"Ch{ch_disp} 键{pressed_num}",
                                note_pressed=pressed_num,
                                resume_grid=True,
                            )
                        elif pressed_num in stop_notes:
                            self.set_grid_stopped(True, reason=f"Ch{ch_disp} 停止键{pressed_num}")

                    if held_changed:
                        self._notify_held_keys()

                    time.sleep(0.005)
        except Exception as e:
            print(f"MIDI input listener warning: {e}")

    def _run_loop(self):
        port_name = find_launchpad_output_port()
        if port_name is None:
            self._set_status("未检测到 Launchpad MK2 MIDI 输出端口，请连接设备后重启。")
            self.running = False
            return

        in_port_name = find_launchpad_input_port(port_name)
        if in_port_name:
            self.midi_in_thread = threading.Thread(
                target=self._midi_input_loop, args=(in_port_name,), daemon=True
            )
            self.midi_in_thread.start()

        lp = None
        p = None
        stream = None
        try:
            lp = LaunchpadMK2(port_name)
            p = pyaudio.PyAudio()
            device = get_default_loopback_device(p)
            samplerate = int(device["defaultSampleRate"])
            channels = int(device["maxInputChannels"])
            chunk = 1024

            cur_pid, p_snap, _, _, _ = self._snapshot_active()
            spec = PATTERN_SPECS[cur_pid]
            analyzer = AudioAnalyzer(samplerate, chunk, spec["bands"], p_snap)
            radial_meta = build_radial_cell_meta(spec["bands"], diagonal_same_band=False)
            radial_2_diag_meta = build_radial_cell_meta(2, diagonal_same_band=True)
            cross_out_meta = build_cross_quad_meta(False)
            cross_in_meta = build_cross_quad_meta(True)
            corners_in_meta = build_corners_inward_meta(spec["kind"])
            corner_bass_mid_meta = build_corner_bass_mid_meta(cur_pid)

            latest_samples = np.zeros(chunk, dtype=np.float32)
            samples_lock = threading.Lock()

            def audio_callback(in_data, frame_count, time_info, status):
                nonlocal latest_samples
                data = np.frombuffer(in_data, dtype=np.float32)
                if channels > 1:
                    data = data.reshape(-1, channels).mean(axis=1)
                if len(data) >= chunk:
                    seg = data[-chunk:].astype(np.float32)
                else:
                    seg = np.pad(data, (chunk - len(data), 0)).astype(np.float32)
                with samples_lock:
                    latest_samples = seg
                return (None, pyaudio.paContinue)

            stream = p.open(
                format=pyaudio.paFloat32,
                channels=channels,
                rate=samplerate,
                frames_per_buffer=chunk,
                input=True,
                input_device_index=device["index"],
                stream_callback=audio_callback,
            )
            stream.start_stream()
            self._set_status(f"运行中 [{spec['label']}] | MIDI: {port_name}")

            last_bass_ui_ts = 0.0
            while not self.stop_event.is_set():
                t0 = time.time()
                cur_pid, p_snap, grid_stopped, bass_max_db, bass_floor_db = self._snapshot_active()
                spec = PATTERN_SPECS[cur_pid]
                rot_k = int(p_snap.rotation_quarter_turns) % 4

                if self.flash_signal.is_set():
                    self.flash_signal.clear()
                    if self.flash_led is not None:
                        flash_col = (63, 63, 63) if "radial" in spec["kind"] else (0, 63, 45)
                        lp.trigger_button_flash(self.flash_led, flash_col, duration=0.25)

                if self.test_requested.is_set():
                    self.test_requested.clear()
                    self.set_grid_stopped(False, reason="灯效测试")
                    grid_stopped = False
                    self._set_status("正在播放 Launchpad MK2 测试图案...")
                    lp.test_pattern(p_snap)
                    self._set_status(f"运行中 [{spec['label']}] | MIDI: {port_name}")

                if self.rebuild_flag.is_set():
                    self.rebuild_flag.clear()
                    analyzer.rebuild_bands(spec["bands"], p_snap)
                    radial_meta = build_radial_cell_meta(spec["bands"], diagonal_same_band=False)
                    radial_2_diag_meta = build_radial_cell_meta(2, diagonal_same_band=True)
                    cross_out_meta = build_cross_quad_meta(False)
                    cross_in_meta = build_cross_quad_meta(True)
                    corners_in_meta = build_corners_inward_meta(spec["kind"])
                    corner_bass_mid_meta = build_corner_bass_mid_meta(cur_pid)

                with samples_lock:
                    samples_copy = latest_samples.copy()

                levels, bass_level, bass_db = analyzer.process(
                    samples_copy, p_snap, bass_max_db, bass_floor_db
                )
                with self.lock:
                    self.latest_bass_level = bass_level
                    self.latest_bass_db = bass_db

                now_m = time.monotonic()
                if now_m - last_bass_ui_ts >= 0.06:
                    last_bass_ui_ts = now_m
                    self._notify_bass(bass_level, bass_db)

                logical_rgb_frame = [[(0.0, 0.0, 0.0)] * GRID_SIZE for _ in range(GRID_SIZE)]
                if not grid_stopped:
                    logical_rgb_frame = compute_logical_rgb_frame(
                        cur_pid=cur_pid,
                        spec=spec,
                        levels=levels,
                        bass_level=bass_level,
                        p=p_snap,
                        radial_meta=radial_meta,
                        radial_2_diag_meta=radial_2_diag_meta,
                        cross_out_meta=cross_out_meta,
                        cross_in_meta=cross_in_meta,
                        corners_in_meta=corners_in_meta,
                        corner_bass_mid_meta=corner_bass_mid_meta,
                    )

                grid_rgb63_frame = [[(0, 0, 0)] * GRID_SIZE for _ in range(GRID_SIZE)]
                if not grid_stopped:
                    for r in range(GRID_SIZE):
                        for c in range(GRID_SIZE):
                            pr, pc = rotate_coords(r, c, rot_k)
                            grid_rgb63_frame[pr][pc] = rgb255_to_mk2(*logical_rgb_frame[r][c])

                bass_color255 = lerp_rgb255(p_snap.bass_color_low, p_snap.bass_color_high, bass_level)
                bass_brightness = (
                    float(p_snap.bass_min_brightness)
                    + (float(p_snap.bass_max_brightness) - float(p_snap.bass_min_brightness))
                    * bass_level
                )
                side_rgb63 = scale_rgb255_to_mk2(bass_color255, bass_brightness)

                lp.render(grid_rgb63_frame, side_rgb63, grid_stopped=grid_stopped)

                fps = max(5.0, min(120.0, float(p_snap.fps)))
                elapsed = time.time() - t0
                time.sleep(max(0.0, (1.0 / fps) - elapsed))

        except Exception as e:
            self._set_status(f"运行出错: {e}")
        finally:
            if stream is not None:
                try:
                    stream.stop_stream()
                    stream.close()
                except Exception:
                    pass
            if p is not None:
                try:
                    p.terminate()
                except Exception:
                    pass
            if lp is not None:
                lp.close()
            self.running = False


# ==========================================================================
# 调色面板（8x8 网格 + 低频弱/强颜色 + 预设编辑 + 打开时锁定切 Pattern）
# ==========================================================================

class ColorPanelWindow:
    SV_SIZE = 210
    HUE_W = 24
    HUE_H = 210

    def __init__(self, parent: tk.Tk, app: "ControlApp"):
        self.parent = parent
        self.app = app
        self.cfg = app.cfg
        self.engine = app.engine
        self.preset_store = app.preset_store

        self.engine.set_pattern_switch_locked(True)

        self.win = tk.Toplevel(parent)
        self.win.title("调色面板（8×8 网格 & 低频弱/强颜色 · 打开时锁定切 Pattern）")
        self.win.geometry("1000x920")
        self.win.minsize(880, 800)
        self.win.protocol("WM_DELETE_WINDOW", self._on_close)

        self.held_info_var = tk.StringVar(value="当前按住的实体 8×8 按键: 无")
        self.bass_live_var = tk.StringVar(value="当前 bass 音量: -80.0 dB | 实时 bass 能量: 0.00 | 旋转: 0°")
        self.preset_dirty_var = tk.StringVar(value="")

        self.h_deg = 322.0
        self.s_pct = 71.0
        self.v_pct = 100.0
        self._last_hue_img_deg = None
        self._updating_fields = False

        self.r_var = tk.StringVar(value="255")
        self.g_var = tk.StringVar(value="75")
        self.b_var = tk.StringVar(value="190")
        self.h_var = tk.StringVar(value="322")
        self.s_var = tk.StringVar(value="71")
        self.v_var = tk.StringVar(value="100")
        self.hex_var = tk.StringVar(value="FF4BBE")

        self.manual_selected_phys_rc = set()
        self.selected_bass_target = None

        self._norm_buttons = [[None] * GRID_SIZE for _ in range(GRID_SIZE)]
        self._bass0_buttons = [[None] * GRID_SIZE for _ in range(GRID_SIZE)]

        self._build_ui()
        self._sync_ui_from_hsv(apply_to_target=False)
        self.refresh()

    def _on_close(self):
        self.engine.set_pattern_switch_locked(False)
        try:
            self.win.destroy()
        except Exception:
            pass
        if self.app.color_panel is self:
            self.app.color_panel = None

    def _check_preset_dirty_locked(self) -> bool:
        name = self.cfg.active_preset_name
        entry = self.preset_store.get(name)
        if entry is None:
            return False
        p = self.cfg.get_active_params()
        if p.grid_palette != entry["grid"]:
            return True
        if list(p.bass_color_low) != list(entry["bass_color_low"]):
            return True
        if list(p.bass_color_high) != list(entry["bass_color_high"]):
            return True
        return False

    def _update_dirty_label(self):
        with self.engine.lock:
            dirty = self._check_preset_dirty_locked()
        self.preset_dirty_var.set("● 已修改（点“编辑预设”覆盖原预设）" if dirty else "✓ 已与预设同步")

    def _build_ui(self):
        main = ttk.Frame(self.win, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        preset_box = ttk.LabelFrame(
            main,
            text="颜色预设库（含 8×8 网格 + 低频弱/强颜色 · 顶部 CC104/CC105 切换预设）",
            padding=8,
        )
        preset_box.pack(fill=tk.X, pady=(0, 8))

        r1 = ttk.Frame(preset_box)
        r1.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(r1, text="当前预设:", width=11).pack(side=tk.LEFT)
        self.preset_var = tk.StringVar(value=self.cfg.active_preset_name)
        self.preset_combo = ttk.Combobox(
            r1, textvariable=self.preset_var, state="readonly", width=20
        )
        self.preset_combo.pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(r1, text="上一个", command=lambda: self.engine.step_color_preset(-1, "面板按钮")).pack(side=tk.LEFT, padx=2)
        ttk.Button(r1, text="下一个", command=lambda: self.engine.step_color_preset(+1, "面板按钮")).pack(side=tk.LEFT, padx=2)
        ttk.Button(r1, text="加载预设", command=self._load_preset_from_combo).pack(side=tk.LEFT, padx=(6, 2))
        ttk.Button(r1, text="编辑预设", command=self._edit_current_preset).pack(side=tk.LEFT, padx=2)
        ttk.Button(r1, text="删除预设", command=self._delete_preset).pack(side=tk.LEFT, padx=2)
        ttk.Label(r1, textvariable=self.preset_dirty_var, foreground="#b45309").pack(side=tk.RIGHT)

        r2 = ttk.Frame(preset_box)
        r2.pack(fill=tk.X)
        ttk.Label(r2, text="另存为预设:", width=11).pack(side=tk.LEFT)
        self.preset_name_entry = ttk.Entry(r2, width=20)
        self.preset_name_entry.pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(r2, text="新建保存为预设", command=self._save_new_preset).pack(side=tk.LEFT)

        side_color_box = ttk.LabelFrame(
            main,
            text="圆形 / 顶部 / 右侧低频指示键颜色（点击下方颜色按钮选中后，在 RGB 选择器调色；打开面板期间已锁定切 Pattern）",
            padding=8,
        )
        side_color_box.pack(fill=tk.X, pady=(0, 8))

        self.btn_bass_low = tk.Button(
            side_color_box,
            text="低频弱时颜色（圆形/侧边·弱）",
            font=("Arial", 10, "bold"),
            relief=tk.RAISED,
            borderwidth=2,
            padx=12,
            pady=6,
            command=lambda: self._on_click_bass_color_btn("low"),
        )
        self.btn_bass_low.pack(side=tk.LEFT, padx=(0, 12))

        self.btn_bass_high = tk.Button(
            side_color_box,
            text="低频强时颜色（圆形/侧边·强）",
            font=("Arial", 10, "bold"),
            relief=tk.RAISED,
            borderwidth=2,
            padx=12,
            pady=6,
            command=lambda: self._on_click_bass_color_btn("high"),
        )
        self.btn_bass_high.pack(side=tk.LEFT, padx=(0, 12))

        ttk.Button(
            side_color_box,
            text="清空全部选中",
            command=self._clear_all_selections,
        ).pack(side=tk.RIGHT)

        info_box = ttk.Frame(main)
        info_box.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(info_box, textvariable=self.held_info_var, foreground="#1d4ed8").pack(side=tk.LEFT)
        ttk.Label(info_box, textvariable=self.bass_live_var, foreground="#0f766e").pack(side=tk.RIGHT)

        grids_row = ttk.Frame(main)
        grids_row.pack(fill=tk.X, pady=(0, 8))

        left_grid_box = ttk.LabelFrame(
            grids_row,
            text="真机同步预览 · 正常颜色（bass = 1.0，已叠加当前旋转角度）",
            padding=8,
        )
        left_grid_box.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))

        right_grid_box = ttk.LabelFrame(
            grids_row,
            text="真机同步预览 · 低频为 0 时颜色（bass = 0.0，已叠加当前旋转角度）",
            padding=8,
        )
        right_grid_box.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(6, 0))

        self._build_8x8_matrix(left_grid_box, is_bass_zero=False)
        self._build_8x8_matrix(right_grid_box, is_bass_zero=True)

        picker_box = ttk.LabelFrame(
            main,
            text="RGB 颜色选择器（选中“低频弱/强颜色”、点选 8×8 预览格或按住实体 8×8 键后调色）",
            padding=10,
        )
        picker_box.pack(fill=tk.BOTH, expand=True)

        picker_inner = tk.Frame(picker_box, bg="#ececec", padx=12, pady=10)
        picker_inner.pack(anchor="center")

        self.sv_canvas = tk.Canvas(
            picker_inner,
            width=self.SV_SIZE,
            height=self.SV_SIZE,
            highlightthickness=1,
            highlightbackground="#888888",
            cursor="crosshair",
        )
        self.sv_canvas.grid(row=0, column=0, rowspan=4, padx=(0, 14), pady=2)
        self.sv_canvas.bind("<Button-1>", self._on_sv_mouse)
        self.sv_canvas.bind("<B1-Motion>", self._on_sv_mouse)

        self.hue_canvas = tk.Canvas(
            picker_inner,
            width=self.HUE_W,
            height=self.HUE_H,
            highlightthickness=1,
            highlightbackground="#888888",
            cursor="sb_v_double_arrow",
        )
        self.hue_canvas.grid(row=0, column=1, rowspan=4, padx=(0, 18), pady=2)
        self.hue_canvas.bind("<Button-1>", self._on_hue_mouse)
        self.hue_canvas.bind("<B1-Motion>", self._on_hue_mouse)
        self._render_hue_bar_image()

        swatch_row = tk.Frame(picker_inner, bg="#ececec")
        swatch_row.grid(row=0, column=2, columnspan=6, sticky="nw", pady=(0, 8))

        self.big_swatch = tk.Label(
            swatch_row,
            bg="#ff4bbe",
            width=8,
            height=3,
            relief=tk.SOLID,
            borderwidth=1,
        )
        self.big_swatch.pack(side=tk.LEFT, anchor="n", padx=(0, 10))

        self.small_swatch = tk.Label(
            swatch_row,
            bg="#ff4bbe",
            width=3,
            height=1,
            relief=tk.SOLID,
            borderwidth=1,
        )
        self.small_swatch.pack(side=tk.LEFT, anchor="n")

        font_lbl = ("Arial", 11)
        font_ent = ("Arial", 11)

        def make_field(row_i, col_base, name_txt, var, unit_txt, commit_cb):
            tk.Label(picker_inner, text=name_txt, font=font_lbl, bg="#ececec").grid(
                row=row_i, column=col_base, sticky="e", padx=(4, 4), pady=4
            )
            ent = tk.Entry(
                picker_inner,
                textvariable=var,
                font=font_ent,
                width=5,
                justify="left",
                relief=tk.SOLID,
                borderwidth=1,
            )
            ent.grid(row=row_i, column=col_base + 1, sticky="w", pady=4)
            ent.bind("<Return>", lambda _e: commit_cb())
            ent.bind("<FocusOut>", lambda _e: commit_cb())
            if unit_txt:
                tk.Label(picker_inner, text=unit_txt, font=font_lbl, bg="#ececec").grid(
                    row=row_i, column=col_base + 2, sticky="w", padx=(4, 8), pady=4
                )

        make_field(1, 2, "R", self.r_var, "", self._on_rgb_entry_commit)
        make_field(2, 2, "G", self.g_var, "", self._on_rgb_entry_commit)
        make_field(3, 2, "B", self.b_var, "", self._on_rgb_entry_commit)

        make_field(1, 5, "H", self.h_var, "°", self._on_hsv_entry_commit)
        make_field(2, 5, "S", self.s_var, "%", self._on_hsv_entry_commit)
        make_field(3, 5, "V", self.v_var, "%", self._on_hsv_entry_commit)

        hex_row = tk.Frame(picker_inner, bg="#ececec")
        hex_row.grid(row=4, column=2, columnspan=6, sticky="w", pady=(6, 0))
        tk.Label(hex_row, text="#", font=font_lbl, bg="#ececec").pack(side=tk.LEFT, padx=(4, 4))
        hex_ent = tk.Entry(
            hex_row,
            textvariable=self.hex_var,
            font=("Consolas", 12, "bold"),
            width=10,
            relief=tk.SOLID,
            borderwidth=1,
        )
        hex_ent.pack(side=tk.LEFT)
        hex_ent.bind("<Return>", lambda _e: self._on_hex_entry_commit())
        hex_ent.bind("<FocusOut>", lambda _e: self._on_hex_entry_commit())

    def _render_hue_bar_image(self):
        w, h = self.HUE_W, self.HUE_H
        img = tk.PhotoImage(width=w, height=h)
        rows_data = []
        for y in range(h):
            deg = (1.0 - y / max(1, h - 1)) * 360.0
            r, g, b = colorsys.hsv_to_rgb((deg % 360.0) / 360.0, 1.0, 1.0)
            hex_c = f"#{int(round(r * 255)):02x}{int(round(g * 255)):02x}{int(round(b * 255)):02x}"
            rows_data.append("{" + " ".join([hex_c] * w) + "}")
        img.put(" ".join(rows_data))
        self._hue_img = img
        self.hue_canvas.delete("all")
        self.hue_canvas.create_image(0, 0, anchor="nw", image=self._hue_img)

    def _render_sv_square_image(self):
        size = self.SV_SIZE
        hue_norm = (self.h_deg % 360.0) / 360.0
        if self._last_hue_img_deg is None or abs(self._last_hue_img_deg - self.h_deg) > 0.25:
            self._last_hue_img_deg = self.h_deg
            hr, hg, hb = colorsys.hsv_to_rgb(hue_norm, 1.0, 1.0)
            img = tk.PhotoImage(width=size, height=size)
            rows_str = []
            denom = float(max(1, size - 1))
            for y in range(size):
                v = 1.0 - (y / denom)
                v255 = v * 255.0
                row_hexes = []
                for x in range(size):
                    s = x / denom
                    rr = int(round(v255 * (1.0 - s + s * hr)))
                    gg = int(round(v255 * (1.0 - s + s * hg)))
                    bb = int(round(v255 * (1.0 - s + s * hb)))
                    row_hexes.append(f"#{rr:02x}{gg:02x}{bb:02x}")
                rows_str.append("{" + " ".join(row_hexes) + "}")
            img.put(" ".join(rows_str))
            self._sv_img = img

        self.sv_canvas.delete("all")
        self.sv_canvas.create_image(0, 0, anchor="nw", image=self._sv_img)

        cx = (self.s_pct / 100.0) * (size - 1)
        cy = (1.0 - self.v_pct / 100.0) * (size - 1)
        r_out = 6
        self.sv_canvas.create_oval(
            cx - r_out, cy - r_out, cx + r_out, cy + r_out,
            outline="#ffffff", width=2
        )
        self.sv_canvas.create_oval(
            cx - (r_out - 1), cy - (r_out - 1), cx + (r_out - 1), cy + (r_out - 1),
            outline="#000000", width=1
        )

    def _draw_hue_indicator(self):
        self.hue_canvas.delete("indicator")
        y = (1.0 - (self.h_deg % 360.0) / 360.0) * (self.HUE_H - 1)
        y = max(2, min(self.HUE_H - 3, y))
        self.hue_canvas.create_rectangle(
            1, y - 2, self.HUE_W - 2, y + 2,
            outline="#000000", fill="#ffffff", width=1, tags="indicator"
        )

    def _on_sv_mouse(self, event):
        size = self.SV_SIZE
        x = max(0, min(size - 1, event.x))
        y = max(0, min(size - 1, event.y))
        self.s_pct = (x / float(size - 1)) * 100.0
        self.v_pct = (1.0 - y / float(size - 1)) * 100.0
        self._sync_ui_from_hsv(apply_to_target=True)

    def _on_hue_mouse(self, event):
        h = self.HUE_H
        y = max(0, min(h - 1, event.y))
        self.h_deg = (1.0 - y / float(h - 1)) * 360.0
        if self.h_deg >= 360.0:
            self.h_deg = 359.9
        self._sync_ui_from_hsv(apply_to_target=True)

    def _hsv_to_rgb255(self):
        r, g, b = colorsys.hsv_to_rgb(
            (self.h_deg % 360.0) / 360.0,
            max(0.0, min(1.0, self.s_pct / 100.0)),
            max(0.0, min(1.0, self.v_pct / 100.0)),
        )
        return (
            int(round(r * 255)),
            int(round(g * 255)),
            int(round(b * 255)),
        )

    def _sync_ui_from_hsv(self, apply_to_target: bool):
        self._updating_fields = True
        try:
            ri, gi, bi = self._hsv_to_rgb255()
            hex_str = f"{ri:02X}{gi:02X}{bi:02X}"
            hex_color = f"#{hex_str}"

            self.r_var.set(str(ri))
            self.g_var.set(str(gi))
            self.b_var.set(str(bi))
            self.h_var.set(str(int(round(self.h_deg)) % 360))
            self.s_var.set(str(int(round(self.s_pct))))
            self.v_var.set(str(int(round(self.v_pct))))
            self.hex_var.set(hex_str)

            self.big_swatch.config(bg=hex_color)
            self.small_swatch.config(bg=hex_color)
            self._render_sv_square_image()
            self._draw_hue_indicator()
        finally:
            self._updating_fields = False

        if apply_to_target:
            self._apply_rgb_to_targets(ri, gi, bi)

    def _set_from_rgb255(self, ri: int, gi: int, bi: int, apply_to_target: bool):
        ri = max(0, min(255, int(ri)))
        gi = max(0, min(255, int(gi)))
        bi = max(0, min(255, int(bi)))
        h, s, v = colorsys.rgb_to_hsv(ri / 255.0, gi / 255.0, bi / 255.0)
        self.h_deg = h * 360.0
        self.s_pct = s * 100.0
        self.v_pct = v * 100.0
        self._sync_ui_from_hsv(apply_to_target=apply_to_target)

    def _on_rgb_entry_commit(self):
        if self._updating_fields:
            return
        try:
            ri = int(self.r_var.get().strip())
            gi = int(self.g_var.get().strip())
            bi = int(self.b_var.get().strip())
        except ValueError:
            return
        self._set_from_rgb255(ri, gi, bi, apply_to_target=True)

    def _on_hsv_entry_commit(self):
        if self._updating_fields:
            return
        try:
            hd = float(self.h_var.get().strip())
            sp = float(self.s_var.get().strip())
            vp = float(self.v_var.get().strip())
        except ValueError:
            return
        self.h_deg = max(0.0, min(359.9, hd % 360.0))
        self.s_pct = max(0.0, min(100.0, sp))
        self.v_pct = max(0.0, min(100.0, vp))
        self._sync_ui_from_hsv(apply_to_target=True)

    def _on_hex_entry_commit(self):
        if self._updating_fields:
            return
        raw = self.hex_var.get().strip().lstrip("#")
        if len(raw) != 6:
            return
        try:
            ri = int(raw[0:2], 16)
            gi = int(raw[2:4], 16)
            bi = int(raw[4:6], 16)
        except ValueError:
            return
        self._set_from_rgb255(ri, gi, bi, apply_to_target=True)

    def _on_click_bass_color_btn(self, target_kind: str):
        if self.selected_bass_target == target_kind:
            self.selected_bass_target = None
        else:
            self.selected_bass_target = target_kind
            with self.engine.lock:
                p = self.engine.cfg.get_active_params()
                rgb = list(p.bass_color_low if target_kind == "low" else p.bass_color_high)
            self._set_from_rgb255(rgb[0], rgb[1], rgb[2], apply_to_target=False)
        self.refresh()

    def _build_8x8_matrix(self, parent, is_bass_zero: bool):
        grid_frame = ttk.Frame(parent)
        grid_frame.pack(anchor="center")

        for disp_r in range(GRID_SIZE):
            phys_r = (GRID_SIZE - 1) - disp_r
            for phys_c in range(GRID_SIZE):
                btn = tk.Button(
                    grid_frame,
                    text="",
                    width=4,
                    height=2,
                    font=("Arial", 7, "bold"),
                    relief=tk.RAISED,
                    borderwidth=2,
                    command=lambda pr=phys_r, pc=phys_c: self._on_click_preview_cell(pr, pc),
                )
                btn.grid(row=disp_r, column=phys_c, padx=2, pady=2)
                if is_bass_zero:
                    self._bass0_buttons[phys_r][phys_c] = btn
                else:
                    self._norm_buttons[phys_r][phys_c] = btn

    def _clear_all_selections(self):
        self.manual_selected_phys_rc.clear()
        self.selected_bass_target = None
        self.refresh()

    def _on_click_preview_cell(self, phys_r: int, phys_c: int):
        key = (phys_r, phys_c)
        if key in self.manual_selected_phys_rc:
            self.manual_selected_phys_rc.discard(key)
        else:
            self.manual_selected_phys_rc.add(key)

        with self.engine.lock:
            p = self.engine.cfg.get_active_params()
            rot_k = int(p.rotation_quarter_turns) % 4
            lr, lc = unrotate_coords(phys_r, phys_c, rot_k)
            rgb = list(p.grid_palette[lr][lc])
        self._set_from_rgb255(rgb[0], rgb[1], rgb[2], apply_to_target=False)
        self.refresh()

    def _apply_rgb_to_targets(self, r_i: int, g_i: int, b_i: int):
        held_notes = self.engine.get_held_grid_notes_snapshot()
        target_phys_cells = set()

        if held_notes:
            for note_val in held_notes:
                rc = note_to_grid_rc(note_val)
                if rc is not None:
                    target_phys_cells.add((rc[0], rc[1]))
        elif self.manual_selected_phys_rc:
            target_phys_cells = set(self.manual_selected_phys_rc)

        bass_target = self.selected_bass_target

        if not target_phys_cells and bass_target is None:
            return

        with self.engine.lock:
            p = self.engine.cfg.get_active_params()
            rot_k = int(p.rotation_quarter_turns) % 4
            for pr, pc in target_phys_cells:
                lr, lc = unrotate_coords(pr, pc, rot_k)
                p.grid_palette[lr][lc] = [int(r_i), int(g_i), int(b_i)]
            if bass_target == "low":
                p.bass_color_low = [int(r_i), int(g_i), int(b_i)]
            elif bass_target == "high":
                p.bass_color_high = [int(r_i), int(g_i), int(b_i)]
            self.cfg.save(CONFIG_PATH)

        self.engine.request_rebuild()
        self._refresh_grids_only()
        self._refresh_bass_buttons()
        self._update_dirty_label()
        self.app._refresh_all_ui()

    def _edit_current_preset(self):
        name = self.preset_var.get().strip()
        if not name:
            messagebox.showwarning("未选择预设", "请先选择一个要编辑的预设。")
            return
        if self.preset_store.get(name) is None:
            messagebox.showwarning("预设不存在", f"预设「{name}」不存在，请使用“新建保存为预设”。")
            return

        with self.engine.lock:
            p = self.engine.cfg.get_active_params()
            grid_copy = [[list(cell) for cell in row] for row in p.grid_palette]
            low_copy = list(p.bass_color_low)
            high_copy = list(p.bass_color_high)
            self.cfg.active_preset_name = name
            self.cfg.save(CONFIG_PATH)

        self.preset_store.save_preset(name, grid_copy, low_copy, high_copy)
        self.refresh()
        self.engine._set_status(f"已更新预设「{name}」（含 8×8 网格与高低频颜色）")

    def _save_new_preset(self):
        name = self.preset_name_entry.get().strip()
        if not name:
            messagebox.showwarning("名称为空", "请输入新预设的名称。")
            return
        with self.engine.lock:
            p = self.engine.cfg.get_active_params()
            grid_copy = [[list(cell) for cell in row] for row in p.grid_palette]
            low_copy = list(p.bass_color_low)
            high_copy = list(p.bass_color_high)
            self.cfg.active_preset_name = name
            self.cfg.save(CONFIG_PATH)
        self.preset_store.save_preset(name, grid_copy, low_copy, high_copy)
        self.preset_name_entry.delete(0, tk.END)
        self.refresh()
        self.engine._set_status(f"已新建并保存预设「{name}」")

    def _load_preset_from_combo(self):
        name = self.preset_var.get().strip()
        entry = self.preset_store.get(name)
        if entry is None:
            messagebox.showwarning("未找到预设", "请选择一个有效的颜色预设。")
            return
        with self.engine.lock:
            p = self.engine.cfg.get_active_params()
            p.grid_palette = entry["grid"]
            p.bass_color_low = list(entry["bass_color_low"])
            p.bass_color_high = list(entry["bass_color_high"])
            self.cfg.active_preset_name = name
            self.cfg.save(CONFIG_PATH)
        self.engine.request_rebuild()
        self.refresh()
        self.app._refresh_all_ui()

    def _delete_preset(self):
        name = self.preset_var.get().strip()
        if not name or self.preset_store.get(name) is None:
            return
        if not messagebox.askyesno("确认删除", f"确定要删除颜色预设「{name}」吗？"):
            return
        self.preset_store.delete_preset(name)
        names = self.preset_store.names()
        with self.engine.lock:
            self.cfg.active_preset_name = names[0] if names else ""
            self.cfg.save(CONFIG_PATH)
        self.refresh()

    def update_bass_display(self, bass_val: float, bass_db: float):
        if self.win.winfo_exists():
            with self.engine.lock:
                rot_deg = (int(self.engine.cfg.get_active_params().rotation_quarter_turns) % 4) * 90
            self.bass_live_var.set(
                f"当前 bass 音量: {bass_db:.1f} dB | 实时 bass 能量: {bass_val:.2f} | 旋转: {rot_deg}°"
            )

    def _refresh_bass_buttons(self):
        if not self.win.winfo_exists():
            return
        with self.engine.lock:
            p = self.engine.cfg.get_active_params()
            low_rgb = list(p.bass_color_low)
            high_rgb = list(p.bass_color_high)

        low_hex = f"#{int(low_rgb[0]):02x}{int(low_rgb[1]):02x}{int(low_rgb[2]):02x}"
        low_fg = "#000000" if (0.299 * low_rgb[0] + 0.587 * low_rgb[1] + 0.114 * low_rgb[2]) > 145 else "#ffffff"
        low_sel = self.selected_bass_target == "low"
        self.btn_bass_low.config(
            text=("● 低频弱时颜色（圆形/侧边·弱）" if low_sel else "低频弱时颜色（圆形/侧边·弱）"),
            bg=low_hex,
            fg=low_fg,
            relief=(tk.SUNKEN if low_sel else tk.RAISED),
            borderwidth=(3 if low_sel else 2),
        )

        high_hex = f"#{int(high_rgb[0]):02x}{int(high_rgb[1]):02x}{int(high_rgb[2]):02x}"
        high_fg = "#000000" if (0.299 * high_rgb[0] + 0.587 * high_rgb[1] + 0.114 * high_rgb[2]) > 145 else "#ffffff"
        high_sel = self.selected_bass_target == "high"
        self.btn_bass_high.config(
            text=("● 低频强时颜色（圆形/侧边·强）" if high_sel else "低频强时颜色（圆形/侧边·强）"),
            bg=high_hex,
            fg=high_fg,
            relief=(tk.SUNKEN if high_sel else tk.RAISED),
            borderwidth=(3 if high_sel else 2),
        )

    def _refresh_grids_only(self):
        if not self.win.winfo_exists():
            return

        held_notes = self.engine.get_held_grid_notes_snapshot()
        held_phys_set = set()
        with self.engine.lock:
            p = PatternParams(**asdict(self.cfg.get_active_params()))
            p.grid_palette = [[list(cell) for cell in row] for row in p.grid_palette]
            rot_k = int(p.rotation_quarter_turns) % 4

        rot_deg = rot_k * 90
        bass_val, bass_db = self.engine.get_latest_bass_snapshot()
        self.bass_live_var.set(
            f"当前 bass 音量: {bass_db:.1f} dB | 实时 bass 能量: {bass_val:.2f} | 旋转: {rot_deg}°"
        )

        for note_val in held_notes:
            rc = note_to_grid_rc(note_val)
            if rc is not None:
                held_phys_set.add((rc[0], rc[1]))

        target_desc = []
        if self.selected_bass_target == "low":
            target_desc.append("低频弱时颜色")
        elif self.selected_bass_target == "high":
            target_desc.append("低频强时颜色")
        if held_notes:
            target_desc.append(f"按住8×8键{held_notes}")
        elif self.manual_selected_phys_rc:
            target_desc.append(f"点选{len(self.manual_selected_phys_rc)}格")

        if target_desc:
            self.held_info_var.set(
                f"当前调色目标: {' + '.join(target_desc)}（旋转 {rot_deg}° · 切 Pattern 已锁定）"
            )
        else:
            self.held_info_var.set(
                f"当前按住的实体 8×8 按键: 无（旋转 {rot_deg}° · 切 Pattern 已锁定，可随意按实体键选格）"
            )

        phys_palette = rotate_grid_8x8(p.grid_palette, rot_k)

        for pr in range(GRID_SIZE):
            for pc in range(GRID_SIZE):
                norm_rgb = phys_palette[pr][pc]
                norm_hex = f"#{int(norm_rgb[0]):02x}{int(norm_rgb[1]):02x}{int(norm_rgb[2]):02x}"

                b0_rgb_f = apply_bass_to_rgb255(norm_rgb, 0.0, p)
                b0_rgb = (int(round(b0_rgb_f[0])), int(round(b0_rgb_f[1])), int(round(b0_rgb_f[2])))
                b0_hex = f"#{b0_rgb[0]:02x}{b0_rgb[1]:02x}{b0_rgb[2]:02x}"

                is_marked = ((pr, pc) in held_phys_set) or ((pr, pc) in self.manual_selected_phys_rc)
                relief = tk.SUNKEN if is_marked else tk.RAISED
                bd = 3 if is_marked else 1
                mark_txt = "*" if is_marked else ""

                n_btn = self._norm_buttons[pr][pc]
                n_fg = "#000000" if (0.299 * norm_rgb[0] + 0.587 * norm_rgb[1] + 0.114 * norm_rgb[2]) > 145 else "#ffffff"
                n_btn.config(text=mark_txt, bg=norm_hex, fg=n_fg, relief=relief, borderwidth=bd)

                z_btn = self._bass0_buttons[pr][pc]
                z_fg = "#000000" if (0.299 * b0_rgb[0] + 0.587 * b0_rgb[1] + 0.114 * b0_rgb[2]) > 145 else "#ffffff"
                z_btn.config(text=mark_txt, bg=b0_hex, fg=z_fg, relief=relief, borderwidth=bd)

    def refresh(self):
        if not self.win.winfo_exists():
            return

        names = self.preset_store.names()
        self.preset_combo["values"] = names
        cur_preset = self.cfg.active_preset_name
        if cur_preset in names:
            self.preset_var.set(cur_preset)
        elif names:
            self.preset_var.set(names[0])

        bass_val, bass_db = self.engine.get_latest_bass_snapshot()
        self.update_bass_display(bass_val, bass_db)
        self._refresh_bass_buttons()
        self._refresh_grids_only()
        self._update_dirty_label()


# ==========================================================================
# 基础控制面板 UI
# ==========================================================================

class ControlApp:
    def __init__(self, root: tk.Tk, cfg: AppConfig):
        self.root = root
        self.cfg = cfg
        self.preset_store = RgbPresetStore(COLOR_PRESETS_PATH)
        self.color_panel = None

        self.root.title("Launchpad MK2 频谱可视化控制台")
        self.root.geometry("780x880")
        self.root.minsize(660, 700)

        self.status_var = tk.StringVar(value="正在初始化...")
        self.midi_var = tk.StringVar(value="输入: 等待按键 (支持 Note 与顶部 CC)")
        self.bass_meter_var = tk.StringVar(value="当前 bass 音量: -80.0 dB | 实时 bass 能量: 0.00")
        self.pattern_var = tk.StringVar(value=self.cfg.active_pattern)
        self.rot_label_var = tk.StringVar(value="")
        self._refresh_callbacks = []
        self._active_learn_btn = None

        self.engine = VisualizerEngine(
            self.cfg,
            self.preset_store,
            status_callback=self._on_engine_status,
            pattern_callback=self._on_pattern_changed,
            midi_callback=self._on_midi_event,
            held_keys_callback=self._on_held_keys_changed,
            preset_callback=self._on_preset_changed,
            bass_callback=self._on_bass_updated,
            midi_learn_callback=self._on_midi_learned,
        )

        self._build_ui()
        self._refresh_all_ui()
        self.engine.start()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_engine_status(self, text):
        self.root.after(0, lambda: self.status_var.set(text))

    def _on_midi_event(self, text):
        self.root.after(0, lambda: self.midi_var.set(text))

    def _on_bass_updated(self, bass_val, bass_db):
        def _apply():
            self.bass_meter_var.set(f"当前 bass 音量: {bass_db:.1f} dB | 实时 bass 能量: {bass_val:.2f}")
            if self.color_panel is not None and self.color_panel.win.winfo_exists():
                self.color_panel.update_bass_display(bass_val, bass_db)
        self.root.after(0, _apply)

    def _on_held_keys_changed(self, _held_list):
        def _apply():
            if self.color_panel is not None and self.color_panel.win.winfo_exists():
                self.color_panel.refresh()
        self.root.after(0, _apply)

    def _on_preset_changed(self, _preset_name):
        def _apply():
            self._refresh_all_ui()
            if self.color_panel is not None and self.color_panel.win.winfo_exists():
                self.color_panel.refresh()
        self.root.after(0, _apply)

    def _on_pattern_changed(self, new_pid):
        def _apply():
            self.pattern_var.set(new_pid)
            self._refresh_all_ui()
            if self.color_panel is not None and self.color_panel.win.winfo_exists():
                self.color_panel.refresh()
        self.root.after(0, _apply)

    def _on_midi_learned(self, target, note_num: int):
        def _apply():
            kind, payload = target
            with self.engine.lock:
                if kind == "stop":
                    ch_key = payload
                    target_list = self.cfg.stop_notes_ch6 if ch_key == "ch6" else self.cfg.stop_notes_ch1
                    if note_num not in target_list:
                        target_list.append(int(note_num))
                elif kind == "pattern":
                    ch_key, pid = payload
                    if pid in PATTERN_SPECS:
                        target_map = self.cfg.button_map_ch6 if ch_key == "ch6" else self.cfg.button_map_ch1
                        target_map[pid] = int(note_num)
                self.cfg.save(CONFIG_PATH)

            self._clear_learn_ui_state()
            self._refresh_all_ui()
            self.engine._set_status(f"已捕获按键 {note_num}")

        self.root.after(0, _apply)

    def _clear_learn_ui_state(self):
        self.engine.set_learn_target(None)
        if self._active_learn_btn is not None:
            try:
                self._active_learn_btn.config(relief=tk.RAISED)
            except Exception:
                pass
            self._active_learn_btn = None

    def _arm_midi_learn(self, target, btn_widget):
        current = self.engine.get_learn_target()
        if current == target:
            self._clear_learn_ui_state()
            self.engine._set_status("已取消 Launchpad 按键捕获")
            return
        self._clear_learn_ui_state()
        self.engine.set_learn_target(target)
        self._active_learn_btn = btn_widget
        try:
            btn_widget.config(relief=tk.SUNKEN)
        except Exception:
            pass
        self.engine._set_status("请在 Launchpad 上按下要绑定的实体按键...")

    def open_color_panel(self):
        if self.color_panel is not None and self.color_panel.win.winfo_exists():
            self.engine.set_pattern_switch_locked(True)
            self.color_panel.win.lift()
            self.color_panel.refresh()
            return
        self.color_panel = ColorPanelWindow(self.root, self)

    def _refresh_all_ui(self):
        deg = int(self._active_params().rotation_quarter_turns) % 4 * 90
        self.rot_label_var.set(f"当前旋转: {deg}°")
        for cb in self._refresh_callbacks:
            cb()

    def _active_params(self) -> PatternParams:
        return self.cfg.get_active_params()

    def _persist(self, rebuild=False):
        self.cfg.save(CONFIG_PATH)
        if rebuild:
            self.engine.request_rebuild()
        if self.color_panel is not None and self.color_panel.win.winfo_exists():
            self.color_panel.refresh()

    def _on_ui_select_pattern(self):
        chosen = self.pattern_var.get()
        self.engine.select_pattern(chosen, source="UI", resume_grid=True)
        self._refresh_all_ui()

    def _add_slider(self, parent, label, attr, from_, to_, resolution=0.01, rebuild=False):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=3)

        ttk.Label(row, text=label, width=24).pack(side=tk.LEFT)

        init_val = float(getattr(self._active_params(), attr))
        val_var = tk.DoubleVar(value=init_val)
        fmt = "{:.0f}" if abs(resolution - 1.0) < 1e-9 else "{:.2f}"
        val_label = ttk.Label(row, text=fmt.format(init_val), width=7, anchor="e")
        val_label.pack(side=tk.RIGHT, padx=(6, 0))

        updating = [False]

        def on_change(v):
            if updating[0]:
                return
            num = float(v)
            if abs(resolution - 1.0) < 1e-9:
                num = int(round(num))
            else:
                num = round(num / resolution) * resolution
            val_label.config(text=fmt.format(num))
            with self.engine.lock:
                setattr(self._active_params(), attr, num)
            self._persist(rebuild=rebuild)

        scale = ttk.Scale(
            row,
            from_=from_,
            to=to_,
            variable=val_var,
            command=on_change,
        )
        scale.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)

        def refresh():
            updating[0] = True
            try:
                cur = float(getattr(self._active_params(), attr))
                val_var.set(cur)
                val_label.config(text=fmt.format(cur))
            finally:
                updating[0] = False

        self._refresh_callbacks.append(refresh)
        return val_var, val_label

    def _add_side_rgb_readonly(self, parent, label, attr):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=3)

        ttk.Label(row, text=label, width=24).pack(side=tk.LEFT)

        rgb = getattr(self._active_params(), attr)
        ri, gi, bi = int(rgb[0]), int(rgb[1]), int(rgb[2])
        hex_init = f"#{ri:02x}{gi:02x}{bi:02x}"

        swatch = tk.Label(row, text="   ", bg=hex_init, relief=tk.SUNKEN, borderwidth=1, width=5)
        swatch.pack(side=tk.LEFT, padx=(6, 8))

        rgb_text_var = tk.StringVar(value=f"RGB({ri}, {gi}, {bi})")
        ttk.Label(row, textvariable=rgb_text_var, width=18, foreground="#333333").pack(side=tk.LEFT)
        ttk.Label(row, text="（请在“调色面板”中修改）", foreground="#777777").pack(side=tk.RIGHT)

        def refresh():
            cur = getattr(self._active_params(), attr)
            r_i, g_i, b_i = int(cur[0]), int(cur[1]), int(cur[2])
            swatch.config(bg=f"#{r_i:02x}{g_i:02x}{b_i:02x}")
            rgb_text_var.set(f"RGB({r_i}, {g_i}, {b_i})")

        self._refresh_callbacks.append(refresh)

    def _build_ui(self):
        self._refresh_callbacks.clear()

        top_bar = ttk.Frame(self.root, padding=(10, 8, 10, 4))
        top_bar.pack(fill=tk.X)

        ttk.Button(
            top_bar,
            text="调色面板",
            command=self.open_color_panel,
        ).pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(
            top_bar,
            text="测试 MK2 灯效",
            command=self.engine.request_test_pattern,
        ).pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(
            top_bar,
            text="恢复 8x8 频谱",
            command=lambda: self.engine.set_grid_stopped(False, reason="UI恢复"),
        ).pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(
            top_bar,
            text="重置当前 Pattern",
            command=self._reset_current_pattern,
        ).pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(
            top_bar,
            text="全部恢复默认",
            command=self._reset_all_patterns,
        ).pack(side=tk.LEFT)

        ttk.Label(top_bar, text=f"配置: {os.path.basename(CONFIG_PATH)}").pack(side=tk.RIGHT)

        status_bar = ttk.Label(
            self.root,
            textvariable=self.status_var,
            padding=(10, 2, 10, 2),
            foreground="#2b547e",
        )
        status_bar.pack(fill=tk.X)

        bass_bar = ttk.Label(
            self.root,
            textvariable=self.bass_meter_var,
            padding=(10, 0, 10, 2),
            foreground="#0f766e",
        )
        bass_bar.pack(fill=tk.X)

        midi_bar = ttk.Label(
            self.root,
            textvariable=self.midi_var,
            padding=(10, 0, 10, 6),
            foreground="#555555",
        )
        midi_bar.pack(fill=tk.X)

        container = ttk.Frame(self.root)
        container.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        canvas = tk.Canvas(container, highlightthickness=0)
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        scroll_frame = ttk.Frame(canvas)

        scroll_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        canvas.bind_all("<MouseWheel>", _on_mousewheel)

        sec_mode = ttk.LabelFrame(
            scroll_frame,
            text="Pattern 选择与中心旋转（旋转固定为顶部第3、4键 CC 106/107）",
            padding=10,
        )
        sec_mode.pack(fill=tk.X, pady=(0, 8))

        for idx, pid in enumerate(PATTERN_ORDER):
            if idx % 2 == 0:
                r_frame = ttk.Frame(sec_mode)
                r_frame.pack(fill=tk.X, pady=2)
            ttk.Radiobutton(
                r_frame,
                text=PATTERN_SPECS[pid]["label"],
                variable=self.pattern_var,
                value=pid,
                command=self._on_ui_select_pattern,
            ).pack(side=tk.LEFT, padx=(0, 14))

        rot_row = ttk.Frame(sec_mode)
        rot_row.pack(fill=tk.X, pady=(6, 0))
        ttk.Label(rot_row, textvariable=self.rot_label_var, width=18).pack(side=tk.LEFT)
        ttk.Button(
            rot_row,
            text="↺ 逆时针 90°",
            command=lambda: self.engine.rotate_active_pattern(-1, source="UI"),
        ).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(
            rot_row,
            text="↻ 顺时针 90°",
            command=lambda: self.engine.rotate_active_pattern(+1, source="UI"),
        ).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(
            rot_row,
            text="归零 0°",
            command=self._reset_rotation_zero,
        ).pack(side=tk.LEFT)

        sec_stop = ttk.LabelFrame(
            scroll_frame,
            text="停止频谱可视化触发键（Ch1 与 Ch6 分别设置；点击捕获槽后按 Launchpad 键自动填入）",
            padding=10,
        )
        sec_stop.pack(fill=tk.X, pady=(0, 8))

        stop_row1 = ttk.Frame(sec_stop)
        stop_row1.pack(fill=tk.X, pady=2)
        ttk.Label(stop_row1, text="停止触发键 (Ch1):", width=18).pack(side=tk.LEFT)
        self.stop_list_ch1 = tk.Listbox(stop_row1, height=2, width=12, exportselection=False)
        self.stop_list_ch1.pack(side=tk.LEFT, padx=(0, 8))
        self.stop_learn_btn_ch1 = tk.Button(
            stop_row1, text="点击按 Ch1 键添加", relief=tk.RAISED, padx=8, pady=2
        )
        self.stop_learn_btn_ch1.config(
            command=lambda: self._arm_midi_learn(("stop", "ch1"), self.stop_learn_btn_ch1)
        )
        self.stop_learn_btn_ch1.pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(stop_row1, text="删除选中", command=lambda: self._del_stop_note("ch1")).pack(side=tk.LEFT)

        stop_row6 = ttk.Frame(sec_stop)
        stop_row6.pack(fill=tk.X, pady=(4, 2))
        ttk.Label(stop_row6, text="停止触发键 (Ch6):", width=18).pack(side=tk.LEFT)
        self.stop_list_ch6 = tk.Listbox(stop_row6, height=2, width=12, exportselection=False)
        self.stop_list_ch6.pack(side=tk.LEFT, padx=(0, 8))
        self.stop_learn_btn_ch6 = tk.Button(
            stop_row6, text="点击按 Ch6 键添加", relief=tk.RAISED, padx=8, pady=2
        )
        self.stop_learn_btn_ch6.config(
            command=lambda: self._arm_midi_learn(("stop", "ch6"), self.stop_learn_btn_ch6)
        )
        self.stop_learn_btn_ch6.pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(stop_row6, text="删除选中", command=lambda: self._del_stop_note("ch6")).pack(side=tk.LEFT)

        def refresh_stop_lists():
            with self.engine.lock:
                s1 = list(self.cfg.stop_notes_ch1)
                s6 = list(self.cfg.stop_notes_ch6)
            self.stop_list_ch1.delete(0, tk.END)
            for n in s1:
                self.stop_list_ch1.insert(tk.END, str(n))
            self.stop_list_ch6.delete(0, tk.END)
            for n in s6:
                self.stop_list_ch6.insert(tk.END, str(n))

        self._refresh_callbacks.append(refresh_stop_lists)

        sec_map = ttk.LabelFrame(
            scroll_frame,
            text="自定义按钮预设（Ch1 与 Ch6 分别映射；点击对应键位槽后按 Launchpad 键自动填入）",
            padding=10,
        )
        sec_map.pack(fill=tk.X, pady=(0, 8))

        hdr = ttk.Frame(sec_map)
        hdr.pack(fill=tk.X, pady=(0, 2))
        ttk.Label(hdr, text="功能 / Pattern", width=32).pack(side=tk.LEFT)
        ttk.Label(hdr, text="Ch1 映射键", width=16).pack(side=tk.LEFT, padx=4)
        ttk.Label(hdr, text="Ch6 映射键", width=16).pack(side=tk.LEFT, padx=4)

        r_ccw_box = ttk.Frame(sec_map)
        r_ccw_box.pack(fill=tk.X, pady=1)
        ttk.Label(r_ccw_box, text="逆时针旋转 90°（固定顶部第3键）", width=32).pack(side=tk.LEFT)
        ttk.Label(r_ccw_box, text=str(TOP_ROTATE_CCW_CC), width=14, foreground="#0f766e").pack(side=tk.LEFT, padx=4)
        ttk.Label(r_ccw_box, text=str(TOP_ROTATE_CCW_CC), width=14, foreground="#0f766e").pack(side=tk.LEFT, padx=4)

        r_cw_box = ttk.Frame(sec_map)
        r_cw_box.pack(fill=tk.X, pady=(1, 4))
        ttk.Label(r_cw_box, text="顺时针旋转 90°（固定顶部第4键）", width=32).pack(side=tk.LEFT)
        ttk.Label(r_cw_box, text=str(TOP_ROTATE_CW_CC), width=14, foreground="#0f766e").pack(side=tk.LEFT, padx=4)
        ttk.Label(r_cw_box, text=str(TOP_ROTATE_CW_CC), width=14, foreground="#0f766e").pack(side=tk.LEFT, padx=4)

        self._map_vars_ch1 = {}
        self._map_vars_ch6 = {}
        for pid in PATTERN_ORDER:
            r_box = ttk.Frame(sec_map)
            r_box.pack(fill=tk.X, pady=1)
            ttk.Label(r_box, text=PATTERN_SPECS[pid]["label"], width=32).pack(side=tk.LEFT)

            v1 = tk.StringVar(value=str(self.cfg.button_map_ch1.get(pid, DEFAULT_BUTTON_MAP_CH1[pid])))
            v6 = tk.StringVar(value=str(self.cfg.button_map_ch6.get(pid, DEFAULT_BUTTON_MAP_CH6[pid])))
            self._map_vars_ch1[pid] = v1
            self._map_vars_ch6[pid] = v6

            b1 = tk.Button(r_box, textvariable=v1, width=13, relief=tk.RAISED, pady=1)
            b1.config(command=lambda p_id=pid, btn_w=b1: self._arm_midi_learn(("pattern", ("ch1", p_id)), btn_w))
            b1.pack(side=tk.LEFT, padx=4)

            b6 = tk.Button(r_box, textvariable=v6, width=13, relief=tk.RAISED, pady=1)
            b6.config(command=lambda p_id=pid, btn_w=b6: self._arm_midi_learn(("pattern", ("ch6", p_id)), btn_w))
            b6.pack(side=tk.LEFT, padx=4)

        map_btn_row = ttk.Frame(sec_map)
        map_btn_row.pack(fill=tk.X, pady=(6, 0))
        ttk.Button(
            map_btn_row, text="恢复默认键位映射", command=self._reset_button_mappings
        ).pack(side=tk.LEFT)

        def refresh_map_entries():
            with self.engine.lock:
                m1 = dict(self.cfg.button_map_ch1)
                m6 = dict(self.cfg.button_map_ch6)
            for pid in PATTERN_ORDER:
                self._map_vars_ch1[pid].set(str(m1.get(pid, DEFAULT_BUTTON_MAP_CH1[pid])))
                self._map_vars_ch6[pid].set(str(m6.get(pid, DEFAULT_BUTTON_MAP_CH6[pid])))

        self._refresh_callbacks.append(refresh_map_entries)

        sec_perf = ttk.LabelFrame(scroll_frame, text="帧率与音量映射（当前 Pattern 独立）", padding=10)
        sec_perf.pack(fill=tk.X, pady=(0, 8))
        self._add_slider(sec_perf, "目标帧率 (FPS)", "fps", 10.0, 90.0, resolution=1.0)
        self._add_slider(sec_perf, "灵敏度增益 (Gain)", "gain", 0.5, 25.0, resolution=0.1)
        self._add_slider(sec_perf, "平滑度 (Smoothing)", "smoothing", 0.0, 0.92, resolution=0.01)
        self._add_slider(sec_perf, "对数压缩分母 (Scale)", "spectrum_scale", 1.5, 10.0, resolution=0.1)

        sec_freq = ttk.LabelFrame(scroll_frame, text="频率范围与高频补偿（当前 Pattern 独立）", padding=10)
        sec_freq.pack(fill=tk.X, pady=(0, 8))
        self._add_slider(sec_freq, "最低频 (Hz)", "freq_min", 20.0, 200.0, resolution=5.0, rebuild=True)
        self._add_slider(sec_freq, "最高频 (Hz)", "freq_max", 4000.0, 20000.0, resolution=500.0, rebuild=True)
        self._add_slider(sec_freq, "高频补偿倍数", "high_freq_boost", 1.0, 12.0, resolution=0.1, rebuild=True)
        self._add_slider(sec_freq, "高频补偿曲线指数", "freq_tilt_power", 0.5, 6.0, resolution=0.05, rebuild=True)

        sec_grid_bass = ttk.LabelFrame(scroll_frame, text="8×8 网格随低频亮度与色温（当前 Pattern 独立）", padding=10)
        sec_grid_bass.pack(fill=tk.X, pady=(0, 8))
        self._add_slider(sec_grid_bass, "低频亮度起伏深度", "grid_bass_brightness_depth", 0.0, 1.0, resolution=0.02)
        self._add_slider(sec_grid_bass, "低频色温偏移量", "grid_bass_temp_shift", -200.0, 200.0, resolution=5.0)
        self._add_slider(sec_grid_bass, "低频色温混合强度", "grid_bass_temp_mix", 0.0, 1.0, resolution=0.02)

        sec_side = ttk.LabelFrame(scroll_frame, text="顶部 + 右侧 16 键低频指示与全局能量校正", padding=10)
        sec_side.pack(fill=tk.X, pady=(0, 8))

        cal_row = ttk.Frame(sec_side)
        cal_row.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(cal_row, text="最大 bass 能量对应 dB (全局):", width=24).pack(side=tk.LEFT)
        self._bass_max_db_entry = ttk.Entry(cal_row, width=8)
        self._bass_max_db_entry.pack(side=tk.LEFT, padx=(4, 4))
        ttk.Label(cal_row, text="dB").pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(cal_row, text="应用", command=self._apply_bass_max_db).pack(side=tk.LEFT)
        ttk.Label(cal_row, text="（全局生效于所有 Pattern）", foreground="#666666").pack(side=tk.LEFT, padx=6)

        def refresh_bass_db_entry():
            self._bass_max_db_entry.delete(0, tk.END)
            self._bass_max_db_entry.insert(0, f"{float(self.cfg.bass_max_db):.1f}")

        self._refresh_callbacks.append(refresh_bass_db_entry)

        self._add_slider(sec_side, "低频判定上限 (Hz)", "bass_freq_max", 60.0, 400.0, resolution=10.0, rebuild=True)
        self._add_slider(sec_side, "低频灯增益", "bass_gain", 0.2, 4.0, resolution=0.05)
        self._add_slider(sec_side, "低频灯平滑度", "bass_smoothing", 0.0, 0.92, resolution=0.01)
        self._add_slider(sec_side, "最低底光亮度", "bass_min_brightness", 0.0, 0.4, resolution=0.01)
        self._add_slider(sec_side, "最高亮度", "bass_max_brightness", 0.2, 1.0, resolution=0.02)
        self._add_side_rgb_readonly(sec_side, "低频弱时颜色", "bass_color_low")
        self._add_side_rgb_readonly(sec_side, "低频强时颜色", "bass_color_high")

    def _apply_bass_max_db(self):
        raw = self._bass_max_db_entry.get().strip()
        try:
            db_val = float(raw)
            if not math.isfinite(db_val) or not (-100.0 <= db_val <= 6.0):
                raise ValueError
        except ValueError:
            messagebox.showwarning("输入无效", "请输入 -100.0 到 6.0 之间的分贝数（例如 -12.0 或 -18.5）。")
            return

        with self.engine.lock:
            self.cfg.bass_max_db = round(db_val, 2)
            if self.cfg.bass_floor_db >= self.cfg.bass_max_db - 5.0:
                self.cfg.bass_floor_db = self.cfg.bass_max_db - 40.0
            self.cfg.save(CONFIG_PATH)

        self._refresh_all_ui()
        self.engine._set_status(f"已全局校正最大 bass 能量对应分贝为 {db_val:.1f} dB（所有 Pattern 同步生效）")

    def _reset_rotation_zero(self):
        with self.engine.lock:
            self._active_params().rotation_quarter_turns = 0
            self.cfg.save(CONFIG_PATH)
        self.engine.request_rebuild()
        self._refresh_all_ui()

    def _del_stop_note(self, ch_key: str):
        listbox = self.stop_list_ch6 if ch_key == "ch6" else self.stop_list_ch1
        sel = listbox.curselection()
        if not sel:
            messagebox.showinfo("提示", "请先在列表中选中要删除的按键编号。")
            return
        idx = sel[0]
        with self.engine.lock:
            target_list = self.cfg.stop_notes_ch6 if ch_key == "ch6" else self.cfg.stop_notes_ch1
            if 0 <= idx < len(target_list):
                target_list.pop(idx)
            self.cfg.save(CONFIG_PATH)
        self._refresh_all_ui()

    def _reset_button_mappings(self):
        self._clear_learn_ui_state()
        with self.engine.lock:
            self.cfg.button_map_ch1 = dict(DEFAULT_BUTTON_MAP_CH1)
            self.cfg.button_map_ch6 = dict(DEFAULT_BUTTON_MAP_CH6)
            self.cfg.stop_notes_ch1 = list(DEFAULT_STOP_NOTES_CH1)
            self.cfg.stop_notes_ch6 = list(DEFAULT_STOP_NOTES_CH6)
            self.cfg.save(CONFIG_PATH)
        self._refresh_all_ui()

    def _reset_current_pattern(self):
        pid = self.cfg.active_pattern
        if not messagebox.askyesno("确认重置", f"确定要将「{PATTERN_SPECS[pid]['label']}」恢复为默认参数吗？"):
            return
        defaults = make_default_pattern_configs()[pid]
        with self.engine.lock:
            self.cfg.patterns[pid] = defaults
            self.cfg.save(CONFIG_PATH)
        self.engine.request_rebuild()
        self._refresh_all_ui()

    def _reset_all_patterns(self):
        if not messagebox.askyesno("确认重置", "确定要将全部 Pattern 的参数与键位映射恢复为默认吗？"):
            return
        self._clear_learn_ui_state()
        fresh = AppConfig()
        with self.engine.lock:
            self.cfg.active_pattern = fresh.active_pattern
            self.cfg.grid_stopped = fresh.grid_stopped
            self.cfg.active_preset_name = fresh.active_preset_name
            self.cfg.bass_max_db = fresh.bass_max_db
            self.cfg.bass_floor_db = fresh.bass_floor_db
            self.cfg.patterns = fresh.patterns
            self.cfg.button_map_ch1 = dict(fresh.button_map_ch1)
            self.cfg.button_map_ch6 = dict(fresh.button_map_ch6)
            self.cfg.stop_notes_ch1 = list(fresh.stop_notes_ch1)
            self.cfg.stop_notes_ch6 = list(fresh.stop_notes_ch6)
            self.cfg.save(CONFIG_PATH)
        self.pattern_var.set(self.cfg.active_pattern)
        self.engine.request_rebuild()
        self._refresh_all_ui()

    def _on_close(self):
        self._clear_learn_ui_state()
        self.cfg.save(CONFIG_PATH)
        self.engine.stop()
        self.root.destroy()


# ==========================================================================
# 入口
# ==========================================================================

def main():
    parser = argparse.ArgumentParser(description="Launchpad MK2 声音频谱可视化")
    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="List audio loopback and MIDI devices, then exit.",
    )
    parser.add_argument("--fps", type=float, default=None, help="Override active pattern FPS.")
    parser.add_argument("--gain", type=float, default=None, help="Override active pattern gain.")
    parser.add_argument("--smoothing", type=float, default=None, help="Override active pattern smoothing.")
    args = parser.parse_args()

    if args.list_devices:
        list_devices()
        return

    cfg = AppConfig.load(CONFIG_PATH)
    p = cfg.get_active_params()
    if args.fps is not None:
        p.fps = args.fps
    if args.gain is not None:
        p.gain = args.gain
    if args.smoothing is not None:
        p.smoothing = args.smoothing

    root = tk.Tk()
    ControlApp(root, cfg)
    root.mainloop()


if __name__ == "__main__":
    main()