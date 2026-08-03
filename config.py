# -*- coding: utf-8 -*-
"""
config.py
=========
Global configuration, branding, FFmpeg/NVENC flags and binary discovery for

        NitroForge 4K  —  Powered by Yuva

Everything that is "tunable" lives here so the engine, GUI and CLI all read
from a single source of truth.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

# ==========================================================================
#  BRANDING
# ==========================================================================
APP_NAME = "NitroForge 4K"
APP_SHORT_NAME = "NitroForge"
APP_VERSION = "1.0.0"
APP_TAGLINE = "GPU-accelerated repair & delivery for massive 4K media"
APP_SUBTITLE = "Fix unplayable high-bitrate camera masters in minutes, not hours."

# Requested footer branding — displayed on every screen of the GUI and CLI.
BRAND_TEXT = "Powered by Yuva"
BRAND_MARK = "◆"

# ==========================================================================
#  PLATFORM
# ==========================================================================
IS_WINDOWS = sys.platform.startswith("win")
IS_MACOS = sys.platform == "darwin"

# Hide the flashing console windows that subprocess spawns on Windows.
_CREATE_NO_WINDOW = 0x08000000

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "NitroForge4K"
LOG_DIR = DATA_DIR / "logs"

# ==========================================================================
#  INPUT DISCOVERY
# ==========================================================================
VIDEO_EXTENSIONS: Tuple[str, ...] = (
    ".mp4", ".mov", ".mkv", ".avi", ".mxf", ".mts", ".m2ts", ".ts",
    ".m4v", ".mpg", ".mpeg", ".m2v", ".wmv", ".flv", ".webm", ".3gp",
    ".vob", ".mpv", ".mod", ".dv", ".r3d",
)

# Files/folders produced by this tool are never re-queued.
TEMP_TAG = ".nfconv-temp"
CONVERTED_SUFFIX = "_converted"

# Skip absurdly small files (broken stubs) — bytes.
MIN_INPUT_SIZE = 1024

# ==========================================================================
#  OUTPUT CONTAINERS
# ==========================================================================
SUPPORTED_CONTAINERS: Tuple[str, ...] = ("mp4", "mov", "mkv")
DEFAULT_CONTAINER = "mp4"
# Containers that accept -movflags / -tag:v hvc1
MOV_LIKE_CONTAINERS = ("mp4", "mov", "m4v")

# ==========================================================================
#  NVENC / VIDEO ENCODING
# ==========================================================================
VIDEO_ENCODER = "hevc_nvenc"          # primary  (H.265)
VIDEO_ENCODER_FALLBACK = "h264_nvenc"  # if the GPU has no HEVC encoder

# Constant-Quality (RF/CQ) settings
DEFAULT_CQ = 21          # "Auto Mode" — visually lossless for camera masters
MIN_CQ = 18              # "Manual Mode" lower bound (highest quality)
MAX_CQ = 28              # "Manual Mode" upper bound (smallest files)

# NVENC presets: p1 (fastest) ... p7 (slowest / best quality)
PRESET_CHOICES: Dict[str, str] = {
    "Speed":    "p3",
    "Balanced": "p5",
    "Quality":  "p7",
}
DEFAULT_PRESET = "p5"
LEGACY_PRESET = "medium"   # used by the compatibility fallback tier

NVENC_TUNE = "hq"
NVENC_RC = "vbr"            # vbr + cq + b:v 0  == constant quality mode
NVENC_MULTIPASS = "qres"    # quarter-res first pass (Turing+)
NVENC_RC_LOOKAHEAD = 32
NVENC_SPATIAL_AQ = 1
NVENC_AQ_STRENGTH = 8
NVENC_BFRAMES = 0           # 0 = maximum hardware compatibility (Pascal safe)
GOP_SECONDS = 2             # keyframe interval in seconds
MAX_GOP = 600

# Demuxer robustness for damaged / huge camera files
ANALYZE_DURATION = "200M"
PROBE_SIZE = "200M"
MAX_MUXING_QUEUE_SIZE = "4096"
THREAD_QUEUE_SIZE = "1024"

# ==========================================================================
#  AUDIO  (kills the LPCM demux bottleneck)
# ==========================================================================
AUDIO_CODEC = "aac"
AUDIO_BITRATE = "256k"
AUDIO_CHANNELS = 2
AUDIO_SAMPLE_RATE = 48000
# Audio already compact enough to simply stream-copy (smart mode)
AUDIO_COPY_OK_CODECS = ("aac",)
AUDIO_COPY_MAX_BITRATE = 320_000

# ==========================================================================
#  BOTTLENECK HEURISTICS (used by media_probe for the diagnosis badges)
# ==========================================================================
LPCM_PREFIXES = ("pcm_", "pcm-")
AUDIO_BOTTLENECK_BPS = 1_000_000        # >1 Mbps audio == uncompressed-ish
VIDEO_BOTTLENECK_BPS = 100_000_000      # >100 Mbps video == player killer
HIGH_FPS_THRESHOLD = 47.0
UHD_WIDTH_THRESHOLD = 3000
INTRA_ONLY_CODECS = (
    "prores", "dnxhd", "mjpeg", "v210", "rawvideo", "cfhd", "hq_hqa",
    "hqx", "jpeg2000", "j2k", "cineform", "dvvideo",
)
HEAVY_CONTAINERS = ("mxf", "mpegts", "mts", "m2ts", "avi")

# ==========================================================================
#  COLOR SCIENCE — ZERO-DEGRADATION PRESERVATION
# ==========================================================================
PRESERVE_COLOR_METADATA = True

PIX_FMT_8BIT = "yuv420p"
PIX_FMT_10BIT = "p010le"
PROFILE_8BIT = "main"
PROFILE_10BIT = "main10"

HDR_TRANSFERS = ("smpte2084", "arib-std-b67", "smpte428", "bt2020-10", "bt2020-12")
HDR_PRIMARIES = ("bt2020",)

# Fallbacks used ONLY when the source carries no color tags at all.
SDR_HD_COLOR = {
    "colorspace": "bt709",
    "color_primaries": "bt709",
    "color_trc": "bt709",
    "color_range": "tv",
}
SDR_SD_COLOR = {
    "colorspace": "smpte170m",
    "color_primaries": "smpte170m",
    "color_trc": "smpte170m",
    "color_range": "tv",
}
HDR_PQ_COLOR = {
    "colorspace": "bt2020nc",
    "color_primaries": "bt2020",
    "color_trc": "smpte2084",
    "color_range": "tv",
}

# FFmpeg sometimes reports aliases; normalise them so -colorspace never errors.
COLORSPACE_ALIASES = {
    "bt2020_ncl": "bt2020nc",
    "bt2020_cl": "bt2020c",
    "bt2020nc": "bt2020nc",
    "unknown": "",
    "reserved": "",
    "n/a": "",
}
TRANSFER_ALIASES = {
    "bt2020_10bit": "bt2020-10",
    "bt2020_12bit": "bt2020-12",
    "iec61966_2_1": "iec61966-2-1",
    "iec61966-2-1": "iec61966-2-1",
    "unknown": "",
    "reserved": "",
    "n/a": "",
}
RANGE_ALIASES = {
    "tv": "tv", "limited": "tv", "mpeg": "tv",
    "pc": "pc", "full": "pc", "jpeg": "pc",
    "unknown": "", "unspecified": "", "n/a": "",
}

# ==========================================================================
#  VERIFICATION (Option 1 safety net)
# ==========================================================================
VERIFY_OUTPUT = True
VERIFY_DURATION_TOLERANCE_RATIO = 0.02   # 2 %
VERIFY_DURATION_TOLERANCE_MIN = 1.0      # seconds
USE_RECYCLE_BIN = True                   # Send2Trash instead of hard delete

# ==========================================================================
#  GUI THEME
# ==========================================================================
THEME: Dict[str, str] = {
    "bg":            "#080910",
    "bg_deep":       "#05060C",
    "panel":         "#12142099",
    "panel_solid":   "#141726",
    "panel_light":   "#1B1F31",
    "card":          "#151828",
    "card_hover":    "#1D2236",
    "border":        "#262B42",
    "border_soft":   "#1E2233",
    "text":          "#EAEDFA",
    "text_dim":      "#9AA1C4",
    "text_faint":    "#6C7396",
    "accent":        "#7C5CFF",
    "accent_2":      "#00E5FF",
    "accent_3":      "#FF3D9A",
    "success":       "#22D07A",
    "warning":       "#FFB020",
    "danger":        "#FF5C5C",
}

WINDOW_MIN_WIDTH = 1080
WINDOW_MIN_HEIGHT = 720
WINDOW_DEFAULT_WIDTH = 1240
WINDOW_DEFAULT_HEIGHT = 860
UI_FPS = 25  # aurora background animation frame rate


# ==========================================================================
#  EXCEPTIONS
# ==========================================================================
class FFmpegNotFoundError(RuntimeError):
    """Raised when ffmpeg/ffprobe cannot be located on this machine."""


INSTALL_HINT = (
    "FFmpeg (with NVENC) was not found.\n\n"
    "Fix it in any of these ways:\n"
    "  1) winget install --id Gyan.FFmpeg     (recommended on Windows 11)\n"
    "  2) Download a build from https://www.gyan.dev/ffmpeg/builds/ and put\n"
    "     ffmpeg.exe + ffprobe.exe inside a 'bin' folder next to main.py\n"
    "  3) Set the environment variables FFMPEG_BINARY / FFPROBE_BINARY\n"
)


# ==========================================================================
#  BINARY DISCOVERY
# ==========================================================================
_BIN_CACHE: Dict[str, Optional[str]] = {}
_VERSION_CACHE: Dict[str, Optional[Tuple[int, int]]] = {}


def _candidates(name: str) -> Iterator[Path]:
    """Yield every plausible location for `ffmpeg` / `ffprobe`."""
    exe = f"{name}.exe" if IS_WINDOWS else name

    env_override = os.getenv(f"{name.upper()}_BINARY")
    if env_override:
        yield Path(env_override)

    yield APP_DIR / "bin" / exe
    yield APP_DIR / "ffmpeg" / "bin" / exe
    yield APP_DIR / exe

    which = shutil.which(name)
    if which:
        yield Path(which)

    if IS_WINDOWS:
        local = os.getenv("LOCALAPPDATA", "")
        program_files = os.getenv("ProgramFiles", r"C:\Program Files")
        for base in (
            r"C:\ffmpeg\bin",
            rf"{program_files}\ffmpeg\bin",
            rf"{program_files}\FFmpeg\bin",
            rf"{local}\Microsoft\WinGet\Links",
            rf"{local}\Programs\ffmpeg\bin",
            r"C:\ProgramData\chocolatey\bin",
        ):
            if base:
                yield Path(base) / exe
    else:
        for base in ("/usr/bin", "/usr/local/bin", "/opt/homebrew/bin", "/snap/bin"):
            yield Path(base) / exe


def find_binary(name: str) -> Optional[str]:
    """Locate a binary once and memoise the result."""
    if name in _BIN_CACHE:
        return _BIN_CACHE[name]
    found: Optional[str] = None
    for candidate in _candidates(name):
        try:
            if candidate and candidate.is_file():
                found = str(candidate)
                break
        except OSError:
            continue
    _BIN_CACHE[name] = found
    return found


def find_ffmpeg() -> Optional[str]:
    return find_binary("ffmpeg")


def find_ffprobe() -> Optional[str]:
    return find_binary("ffprobe")


def get_ffmpeg() -> str:
    path = find_ffmpeg()
    if not path:
        raise FFmpegNotFoundError(INSTALL_HINT)
    return path


def get_ffprobe() -> str:
    path = find_ffprobe()
    if not path:
        raise FFmpegNotFoundError(INSTALL_HINT)
    return path


def subprocess_kwargs() -> dict:
    """Common kwargs so no black console window ever flashes on Windows."""
    kwargs: dict = {}
    if IS_WINDOWS:
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = subprocess.SW_HIDE
        kwargs["startupinfo"] = startupinfo
        kwargs["creationflags"] = _CREATE_NO_WINDOW
    return kwargs


def run_capture(cmd: List[str], timeout: int = 30) -> Tuple[int, str, str]:
    """Run a short-lived helper command and capture its output as text."""
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
            **subprocess_kwargs(),
        )
    except (OSError, subprocess.SubprocessError) as exc:  # pragma: no cover
        return 1, "", str(exc)
    decode = lambda b: (b or b"").decode("utf-8", errors="replace")  # noqa: E731
    return proc.returncode, decode(proc.stdout), decode(proc.stderr)


def ffmpeg_version() -> Optional[Tuple[int, int]]:
    """Return (major, minor) of the discovered ffmpeg, or None if unknown."""
    if "ffmpeg" in _VERSION_CACHE:
        return _VERSION_CACHE["ffmpeg"]
    version: Optional[Tuple[int, int]] = None
    path = find_ffmpeg()
    if path:
        code, out, err = run_capture([path, "-hide_banner", "-version"], timeout=20)
        blob = f"{out}\n{err}"
        match = re.search(r"ffmpeg version n?(\d+)\.(\d+)", blob)
        if match:
            version = (int(match.group(1)), int(match.group(2)))
        else:
            # Git/nightly builds e.g. "ffmpeg version 2024-05-01-git-abcdef"
            if re.search(r"ffmpeg version (\d{4})-", blob):
                version = (7, 0)
    _VERSION_CACHE["ffmpeg"] = version
    return version


def ffmpeg_version_string() -> str:
    version = ffmpeg_version()
    return f"{version[0]}.{version[1]}" if version else "unknown"


def supports_modern_flags() -> bool:
    """True when -fps_mode / p1-p7 presets / -multipass are available (ffmpeg 5+)."""
    version = ffmpeg_version()
    return bool(version and version[0] >= 5)


# ==========================================================================
#  LOGGING
# ==========================================================================
_LOG_READY = False


def setup_logging(verbose: bool = False) -> logging.Logger:
    """Console + rotating-file logger. Safe to call multiple times."""
    global _LOG_READY
    logger = logging.getLogger("nitroforge")
    if _LOG_READY:
        logger.setLevel(logging.DEBUG if verbose else logging.INFO)
        return logger

    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    fmt = logging.Formatter(
        "%(asctime)s │ %(levelname)-7s │ %(message)s", datefmt="%H:%M:%S"
    )

    console = logging.StreamHandler(stream=sys.stderr)
    console.setLevel(logging.DEBUG if verbose else logging.WARNING)
    console.setFormatter(fmt)
    logger.addHandler(console)

    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            LOG_DIR / "nitroforge.log",
            maxBytes=4 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)
    except OSError:
        pass  # logging to file is a nicety, never fatal

    _LOG_READY = True
    logger.debug("%s v%s initialised (%s)", APP_NAME, APP_VERSION, BRAND_TEXT)
    return logger


LOGGER = logging.getLogger("nitroforge")
