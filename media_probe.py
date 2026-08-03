# -*- coding: utf-8 -*-
"""
media_probe.py
==============
Deep, non-destructive inspection of media files for

        NitroForge 4K  —  Powered by Yuva

Responsibilities
----------------
* Run `ffprobe` and turn its JSON into strongly-typed dataclasses.
* Detect the exact color pipeline (space / primaries / transfer / range),
  bit depth and chroma subsampling so the encoder can mirror it 1:1.
* Detect the classic playback killers: LPCM/uncompressed audio, 190 Mbps
  intra-only video, 4K @ 50/60 fps, MXF/MTS transport containers.
* Recursively scan folders and build a 100+ file queue without loading a
  single video byte into RAM.
* Report the host environment (ffmpeg, NVENC encoders, CUDA, GPU names).
"""

from __future__ import annotations

import concurrent.futures
import json
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import config
from config import LOGGER


# ==========================================================================
#  HELPERS
# ==========================================================================
class ProbeError(RuntimeError):
    """ffprobe failed or returned unusable data."""


def human_size(num_bytes: float) -> str:
    """1234567 -> '1.18 MB'"""
    if num_bytes is None:
        return "—"
    value = float(num_bytes)
    if value < 0:
        return "—"
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if value < 1024.0 or unit == "PB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.2f} {unit}"
        value /= 1024.0
    return f"{value:.2f} PB"


def human_time(seconds: Optional[float]) -> str:
    """3725 -> '01:02:05'   (None/NaN -> '--:--:--')"""
    if seconds is None or (isinstance(seconds, float) and math.isnan(seconds)):
        return "--:--:--"
    if seconds < 0 or seconds == float("inf"):
        return "--:--:--"
    seconds = int(round(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def human_bitrate(bps: Optional[float]) -> str:
    if not bps:
        return "—"
    if bps >= 1_000_000:
        return f"{bps / 1_000_000:.1f} Mbps"
    return f"{bps / 1000:.0f} kbps"


def _to_float(value, default: float = 0.0) -> float:
    try:
        if value in (None, "", "N/A"):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_int(value, default: int = 0) -> int:
    try:
        if value in (None, "", "N/A"):
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _parse_rational(value: Optional[str]) -> float:
    """'60000/1001' -> 59.94"""
    if not value or value == "0/0":
        return 0.0
    if "/" in str(value):
        num, _, den = str(value).partition("/")
        num_f, den_f = _to_float(num), _to_float(den)
        return num_f / den_f if den_f else 0.0
    return _to_float(value)


def _normalise(value: Optional[str], aliases: Dict[str, str]) -> str:
    if not value:
        return ""
    key = str(value).strip().lower()
    if key in aliases:
        return aliases[key]
    if key in ("unknown", "unspecified", "reserved", "n/a", "none"):
        return ""
    return key


def _bit_depth_from_pix_fmt(pix_fmt: str) -> int:
    if not pix_fmt:
        return 8
    match = re.search(r"(\d{1,2})(le|be)?$", pix_fmt)
    if match:
        depth = int(match.group(1))
        if depth in (9, 10, 12, 14, 16):
            return depth
    if pix_fmt.startswith("p010") or pix_fmt.startswith("yuv420p10"):
        return 10
    if pix_fmt.startswith("p016") or "16" in pix_fmt:
        return 16
    return 8


def _chroma_from_pix_fmt(pix_fmt: str) -> str:
    if not pix_fmt:
        return "4:2:0"
    for token, label in (
        ("444", "4:4:4"), ("422", "4:2:2"), ("440", "4:4:0"),
        ("411", "4:1:1"), ("420", "4:2:0"), ("410", "4:1:0"),
    ):
        if token in pix_fmt:
            return label
    if pix_fmt.startswith("p0") or pix_fmt.startswith("nv12"):
        return "4:2:0"
    if pix_fmt.startswith("nv16") or pix_fmt.startswith("yuyv"):
        return "4:2:2"
    if pix_fmt.startswith(("rgb", "bgr", "gbr")):
        return "RGB"
    return "4:2:0"


# ==========================================================================
#  DATA MODELS
# ==========================================================================
@dataclass
class VideoStreamInfo:
    index: int = 0
    codec: str = ""
    codec_long: str = ""
    profile: str = ""
    width: int = 0
    height: int = 0
    pix_fmt: str = ""
    bit_depth: int = 8
    chroma: str = "4:2:0"
    fps: float = 0.0
    avg_fps: float = 0.0
    bit_rate: int = 0
    nb_frames: int = 0
    field_order: str = ""
    rotation: int = 0
    color_space: str = ""
    color_primaries: str = ""
    color_transfer: str = ""
    color_range: str = ""
    tags: Dict[str, str] = field(default_factory=dict)

    # ---------------- derived ----------------
    @property
    def resolution(self) -> str:
        return f"{self.width}x{self.height}" if self.width else "—"

    @property
    def resolution_label(self) -> str:
        if self.width >= 7000:
            return "8K"
        if self.width >= config.UHD_WIDTH_THRESHOLD:
            return "4K UHD"
        if self.width >= 1900:
            return "1080p"
        if self.width >= 1200:
            return "720p"
        return "SD"

    @property
    def is_interlaced(self) -> bool:
        return self.field_order.lower() in ("tt", "bb", "tb", "bt", "interlaced")

    @property
    def is_intra_only(self) -> bool:
        codec = (self.codec or "").lower()
        return any(token in codec for token in config.INTRA_ONLY_CODECS)

    @property
    def is_hdr(self) -> bool:
        return (
            self.color_transfer in config.HDR_TRANSFERS
            or self.color_primaries in config.HDR_PRIMARIES
        )

    @property
    def is_ten_bit_or_more(self) -> bool:
        return self.bit_depth >= 10

    # ---- effective (never-empty) color tags used for the encoder ----
    def effective_color(self) -> Dict[str, str]:
        """
        Return a complete color description. Any field the source declares is
        copied verbatim; only genuinely missing fields fall back to a sane
        default chosen from resolution / transfer characteristics.
        """
        if self.is_hdr:
            defaults = dict(config.HDR_PQ_COLOR)
            if self.color_transfer:
                defaults["color_trc"] = self.color_transfer
        elif self.height and self.height < 720:
            defaults = dict(config.SDR_SD_COLOR)
        else:
            defaults = dict(config.SDR_HD_COLOR)

        return {
            "colorspace": self.color_space or defaults["colorspace"],
            "color_primaries": self.color_primaries or defaults["color_primaries"],
            "color_trc": self.color_transfer or defaults["color_trc"],
            "color_range": self.color_range or defaults["color_range"],
        }

    def color_summary(self) -> str:
        eff = self.effective_color()
        tag = "HDR" if self.is_hdr else "SDR"
        return (
            f"{tag} • {eff['colorspace']}/{eff['color_primaries']}/"
            f"{eff['color_trc']} • {eff['color_range']} • "
            f"{self.bit_depth}-bit {self.chroma}"
        )


@dataclass
class AudioStreamInfo:
    index: int = 0
    codec: str = ""
    codec_long: str = ""
    profile: str = ""
    channels: int = 0
    channel_layout: str = ""
    sample_rate: int = 0
    bit_rate: int = 0
    bits_per_sample: int = 0
    language: str = ""
    tags: Dict[str, str] = field(default_factory=dict)

    @property
    def is_lpcm(self) -> bool:
        codec = (self.codec or "").lower()
        return codec.startswith(config.LPCM_PREFIXES) or codec in (
            "s302m", "pcm", "lpcm",
        )

    @property
    def effective_bitrate(self) -> int:
        """Compute LPCM bitrate when ffprobe leaves bit_rate empty."""
        if self.bit_rate:
            return self.bit_rate
        if self.is_lpcm and self.sample_rate and self.channels:
            bits = self.bits_per_sample or 16
            return self.sample_rate * self.channels * bits
        return 0

    @property
    def is_bottleneck(self) -> bool:
        return self.is_lpcm or self.effective_bitrate >= config.AUDIO_BOTTLENECK_BPS

    def summary(self) -> str:
        parts = [self.codec or "?"]
        if self.channels:
            parts.append(self.channel_layout or f"{self.channels}ch")
        if self.sample_rate:
            parts.append(f"{self.sample_rate / 1000:.1f} kHz")
        if self.effective_bitrate:
            parts.append(human_bitrate(self.effective_bitrate))
        return " • ".join(parts)


@dataclass
class MediaInfo:
    path: Path
    size_bytes: int = 0
    duration: float = 0.0
    container: str = ""
    container_long: str = ""
    bit_rate: int = 0
    video: Optional[VideoStreamInfo] = None
    audio_streams: List[AudioStreamInfo] = field(default_factory=list)
    subtitle_count: int = 0
    data_count: int = 0
    attachment_count: int = 0
    chapters: int = 0
    timecode: str = ""
    tags: Dict[str, str] = field(default_factory=dict)
    probe_error: str = ""

    # ------------------------------------------------------------------
    @property
    def name(self) -> str:
        return self.path.name

    @property
    def ok(self) -> bool:
        return self.video is not None and not self.probe_error

    @property
    def is_hdr(self) -> bool:
        return bool(self.video and self.video.is_hdr)

    @property
    def bit_depth(self) -> int:
        return self.video.bit_depth if self.video else 8

    @property
    def primary_audio(self) -> Optional[AudioStreamInfo]:
        return self.audio_streams[0] if self.audio_streams else None

    @property
    def has_lpcm_audio(self) -> bool:
        return any(stream.is_lpcm for stream in self.audio_streams)

    @property
    def estimated_frames(self) -> int:
        if self.video and self.video.nb_frames:
            return self.video.nb_frames
        if self.video and self.video.fps and self.duration:
            return int(self.duration * self.video.fps)
        return 0

    # ------------------------------------------------------------------
    def bottlenecks(self) -> List[str]:
        """Human-readable diagnosis of why this file stutters on playback."""
        issues: List[str] = []
        video = self.video

        for stream in self.audio_streams:
            if stream.is_lpcm:
                issues.append(
                    f"Uncompressed LPCM audio ({human_bitrate(stream.effective_bitrate)}) "
                    "— heavy demuxer load"
                )
                break
            if stream.effective_bitrate >= config.AUDIO_BOTTLENECK_BPS:
                issues.append(
                    f"Very high audio bitrate ({human_bitrate(stream.effective_bitrate)})"
                )
                break

        if video:
            v_rate = video.bit_rate or self.bit_rate
            if v_rate >= config.VIDEO_BOTTLENECK_BPS:
                issues.append(f"Extreme video bitrate ({human_bitrate(v_rate)})")
            if video.is_intra_only:
                issues.append(f"Intra-only codec ({video.codec}) — huge I/O per frame")
            if (
                video.width >= config.UHD_WIDTH_THRESHOLD
                and video.fps >= config.HIGH_FPS_THRESHOLD
            ):
                issues.append(f"{video.resolution_label} @ {video.fps:.2f} fps")
            if video.is_interlaced:
                issues.append("Interlaced source (field order " + video.field_order + ")")
            if video.chroma in ("4:2:2", "4:4:4"):
                issues.append(f"{video.chroma} chroma — unsupported by most players")

        if self.container and any(
            token in self.container.lower() for token in config.HEAVY_CONTAINERS
        ):
            issues.append(f"Heavy container ({self.container})")

        if len(self.audio_streams) > 1:
            issues.append(f"{len(self.audio_streams)} audio tracks to demux")

        return issues

    def severity(self) -> str:
        count = len(self.bottlenecks())
        if count >= 3:
            return "critical"
        if count >= 1:
            return "warn"
        return "ok"

    def summary_line(self) -> str:
        video = self.video
        if not video:
            return f"{self.name} — unreadable ({self.probe_error or 'no video stream'})"
        audio = self.primary_audio
        return (
            f"{video.resolution_label} {video.resolution} • {video.codec} • "
            f"{video.fps:.2f} fps • {video.bit_depth}-bit • "
            f"{human_bitrate(video.bit_rate or self.bit_rate)} • "
            f"{human_size(self.size_bytes)} • {human_time(self.duration)}"
            + (f" • audio: {audio.summary()}" if audio else " • no audio")
        )


@dataclass
class EnvironmentReport:
    ffmpeg_path: Optional[str] = None
    ffprobe_path: Optional[str] = None
    ffmpeg_version: str = "unknown"
    hevc_nvenc: bool = False
    h264_nvenc: bool = False
    cuda_hwaccel: bool = False
    gpus: List[str] = field(default_factory=list)
    driver: str = ""
    problems: List[str] = field(default_factory=list)

    @property
    def ffmpeg_ok(self) -> bool:
        return bool(self.ffmpeg_path and self.ffprobe_path)

    @property
    def nvenc_ok(self) -> bool:
        return self.hevc_nvenc or self.h264_nvenc

    @property
    def ready(self) -> bool:
        return self.ffmpeg_ok and self.nvenc_ok

    def status_line(self) -> str:
        if not self.ffmpeg_ok:
            return "FFmpeg / FFprobe not found — see install hint"
        gpu = self.gpus[0] if self.gpus else "No NVIDIA GPU detected"
        enc = "hevc_nvenc" if self.hevc_nvenc else (
            "h264_nvenc" if self.h264_nvenc else "NVENC unavailable"
        )
        return f"FFmpeg {self.ffmpeg_version}  •  {enc}  •  {gpu}"


# ==========================================================================
#  PROBE ENGINE
# ==========================================================================
class MediaProbe:
    """Static façade around ffprobe + folder scanning."""

    # ------------------------------------------------------------------ #
    #  Single file
    # ------------------------------------------------------------------ #
    @staticmethod
    def probe(path: os.PathLike | str, timeout: int = 120) -> MediaInfo:
        target = Path(path)
        info = MediaInfo(path=target)

        try:
            info.size_bytes = target.stat().st_size
        except OSError as exc:
            info.probe_error = f"cannot stat file: {exc}"
            return info

        ffprobe = config.find_ffprobe()
        if not ffprobe:
            info.probe_error = "ffprobe not found"
            return info

        cmd = [
            ffprobe,
            "-hide_banner",
            "-v", "error",
            "-analyzeduration", config.ANALYZE_DURATION,
            "-probesize", config.PROBE_SIZE,
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            "-show_chapters",
            str(target),
        ]
        code, out, err = config.run_capture(cmd, timeout=timeout)
        if code != 0 and not out.strip():
            info.probe_error = (err.strip().splitlines() or ["ffprobe failed"])[-1]
            LOGGER.warning("ffprobe failed for %s: %s", target, info.probe_error)
            return info

        try:
            payload = json.loads(out or "{}")
        except json.JSONDecodeError as exc:
            info.probe_error = f"invalid ffprobe JSON: {exc}"
            return info

        MediaProbe._fill_format(info, payload.get("format") or {})
        MediaProbe._fill_streams(info, payload.get("streams") or [])
        info.chapters = len(payload.get("chapters") or [])

        if info.video is None:
            info.probe_error = info.probe_error or "no decodable video stream"
        return info

    # ------------------------------------------------------------------ #
    @staticmethod
    def _fill_format(info: MediaInfo, fmt: dict) -> None:
        info.container = (fmt.get("format_name") or "").split(",")[0]
        info.container_long = fmt.get("format_long_name") or ""
        info.duration = _to_float(fmt.get("duration"))
        info.bit_rate = _to_int(fmt.get("bit_rate"))
        tags = {str(k).lower(): str(v) for k, v in (fmt.get("tags") or {}).items()}
        info.tags = tags
        info.timecode = tags.get("timecode", "")
        if not info.size_bytes:
            info.size_bytes = _to_int(fmt.get("size"))

    # ------------------------------------------------------------------ #
    @staticmethod
    def _fill_streams(info: MediaInfo, streams: Sequence[dict]) -> None:
        for stream in streams:
            kind = stream.get("codec_type")
            tags = {str(k).lower(): str(v) for k, v in (stream.get("tags") or {}).items()}

            if kind == "video":
                # Skip cover-art / thumbnail "video" streams.
                disposition = stream.get("disposition") or {}
                if disposition.get("attached_pic"):
                    continue
                if info.video is not None:
                    continue

                pix_fmt = stream.get("pix_fmt") or ""
                depth = _to_int(stream.get("bits_per_raw_sample")) or \
                    _bit_depth_from_pix_fmt(pix_fmt)

                rotation = 0
                for side in stream.get("side_data_list") or []:
                    if "rotation" in side:
                        rotation = _to_int(side.get("rotation"))
                if not rotation and "rotate" in tags:
                    rotation = _to_int(tags.get("rotate"))

                video = VideoStreamInfo(
                    index=_to_int(stream.get("index")),
                    codec=stream.get("codec_name") or "",
                    codec_long=stream.get("codec_long_name") or "",
                    profile=str(stream.get("profile") or ""),
                    width=_to_int(stream.get("width")),
                    height=_to_int(stream.get("height")),
                    pix_fmt=pix_fmt,
                    bit_depth=depth if depth in (8, 9, 10, 12, 14, 16) else 8,
                    chroma=_chroma_from_pix_fmt(pix_fmt),
                    fps=_parse_rational(stream.get("r_frame_rate")),
                    avg_fps=_parse_rational(stream.get("avg_frame_rate")),
                    bit_rate=_to_int(stream.get("bit_rate")) or
                    _to_int(tags.get("variant_bitrate")),
                    nb_frames=_to_int(stream.get("nb_frames")),
                    field_order=str(stream.get("field_order") or ""),
                    rotation=rotation,
                    color_space=_normalise(
                        stream.get("color_space"), config.COLORSPACE_ALIASES),
                    color_primaries=_normalise(stream.get("color_primaries"), {}),
                    color_transfer=_normalise(
                        stream.get("color_transfer"), config.TRANSFER_ALIASES),
                    color_range=_normalise(
                        stream.get("color_range"), config.RANGE_ALIASES),
                    tags=tags,
                )
                if not video.fps:
                    video.fps = video.avg_fps
                info.video = video
                if not info.timecode and "timecode" in tags:
                    info.timecode = tags["timecode"]

            elif kind == "audio":
                info.audio_streams.append(
                    AudioStreamInfo(
                        index=_to_int(stream.get("index")),
                        codec=stream.get("codec_name") or "",
                        codec_long=stream.get("codec_long_name") or "",
                        profile=str(stream.get("profile") or ""),
                        channels=_to_int(stream.get("channels")),
                        channel_layout=str(stream.get("channel_layout") or ""),
                        sample_rate=_to_int(stream.get("sample_rate")),
                        bit_rate=_to_int(stream.get("bit_rate")),
                        bits_per_sample=_to_int(stream.get("bits_per_raw_sample"))
                        or _to_int(stream.get("bits_per_sample")),
                        language=tags.get("language", ""),
                        tags=tags,
                    )
                )
            elif kind == "subtitle":
                info.subtitle_count += 1
            elif kind == "data":
                info.data_count += 1
                if not info.timecode and "timecode" in tags:
                    info.timecode = tags["timecode"]
            elif kind == "attachment":
                info.attachment_count += 1

    # ------------------------------------------------------------------ #
    #  Batch / folder discovery
    # ------------------------------------------------------------------ #
    @staticmethod
    def is_video_file(path: Path) -> bool:
        if path.suffix.lower() not in config.VIDEO_EXTENSIONS:
            return False
        if config.TEMP_TAG in path.name:
            return False
        if path.name.startswith(("._", ".")):
            return False
        try:
            if path.stat().st_size < config.MIN_INPUT_SIZE:
                return False
        except OSError:
            return False
        return True

    @staticmethod
    def scan_folder(folder: os.PathLike | str, recursive: bool = True) -> List[Path]:
        """Recursively collect every convertible video file (sorted, de-duped)."""
        root = Path(folder)
        results: List[Path] = []
        if not root.is_dir():
            return results

        for dirpath, dirnames, filenames in os.walk(root):
            # Never descend into our own output folders or hidden/system dirs.
            dirnames[:] = [
                d for d in dirnames
                if not d.endswith(config.CONVERTED_SUFFIX)
                and not d.startswith(".")
                and d.lower() not in ("$recycle.bin", "system volume information")
            ]
            for filename in filenames:
                candidate = Path(dirpath) / filename
                if MediaProbe.is_video_file(candidate):
                    results.append(candidate)
            if not recursive:
                break

        unique = sorted({p.resolve() for p in results}, key=lambda p: str(p).lower())
        return list(unique)

    @staticmethod
    def collect_inputs(paths: Iterable[os.PathLike | str]) -> Tuple[List[Path], Optional[Path], bool]:
        """
        Turn a mixed list of dropped files/folders into a flat queue.

        Returns (files, root, root_is_folder) where `root` is used later to
        compute `<original_folder_name>_converted`.
        """
        files: List[Path] = []
        roots: List[Path] = []
        folder_selected = False

        for raw in paths:
            target = Path(raw)
            if target.is_dir():
                folder_selected = True
                roots.append(target.resolve())
                files.extend(MediaProbe.scan_folder(target))
            elif target.is_file() and MediaProbe.is_video_file(target):
                roots.append(target.resolve().parent)
                files.append(target.resolve())

        unique_files = sorted({p.resolve() for p in files}, key=lambda p: str(p).lower())

        root: Optional[Path] = None
        if roots:
            unique_roots = {str(r) for r in roots}
            if len(unique_roots) == 1:
                root = roots[0]
            else:
                try:
                    root = Path(os.path.commonpath([str(r) for r in roots]))
                except ValueError:
                    root = roots[0]
        return list(unique_files), root, folder_selected

    # ------------------------------------------------------------------ #
    @staticmethod
    def probe_many(
        paths: Sequence[os.PathLike | str],
        on_progress: Optional[Callable[[int, int, str], None]] = None,
        max_workers: int = 6,
        should_cancel: Optional[Callable[[], bool]] = None,
    ) -> List[MediaInfo]:
        """Probe a whole queue in parallel while preserving input order."""
        ordered = [Path(p) for p in paths]
        total = len(ordered)
        results: Dict[int, MediaInfo] = {}
        if total == 0:
            return []

        workers = max(1, min(max_workers, (os.cpu_count() or 4), total))
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(MediaProbe.probe, path): idx
                for idx, path in enumerate(ordered)
            }
            for future in concurrent.futures.as_completed(futures):
                idx = futures[future]
                try:
                    results[idx] = future.result()
                except Exception as exc:  # noqa: BLE001 - never kill a scan
                    broken = MediaInfo(path=ordered[idx])
                    broken.probe_error = str(exc)
                    results[idx] = broken
                done += 1
                if on_progress:
                    on_progress(done, total, ordered[idx].name)
                if should_cancel and should_cancel():
                    break

        return [results[i] for i in sorted(results)]


# ==========================================================================
#  ENVIRONMENT CHECK
# ==========================================================================
def check_environment() -> EnvironmentReport:
    """Detect FFmpeg, NVENC encoders, CUDA hwaccel and installed NVIDIA GPUs."""
    report = EnvironmentReport(
        ffmpeg_path=config.find_ffmpeg(),
        ffprobe_path=config.find_ffprobe(),
    )

    if not report.ffmpeg_path or not report.ffprobe_path:
        report.problems.append("FFmpeg and/or FFprobe were not found on this system.")
        return report

    report.ffmpeg_version = config.ffmpeg_version_string()

    code, out, err = config.run_capture(
        [report.ffmpeg_path, "-hide_banner", "-encoders"], timeout=30
    )
    blob = out + err
    report.hevc_nvenc = "hevc_nvenc" in blob
    report.h264_nvenc = "h264_nvenc" in blob
    if not report.hevc_nvenc and not report.h264_nvenc:
        report.problems.append(
            "This FFmpeg build has no NVENC encoders (needs --enable-nvenc)."
        )

    code, out, err = config.run_capture(
        [report.ffmpeg_path, "-hide_banner", "-hwaccels"], timeout=30
    )
    report.cuda_hwaccel = "cuda" in (out + err)

    nvidia_smi = config.find_binary("nvidia-smi") or "nvidia-smi"
    code, out, _ = config.run_capture(
        [nvidia_smi, "--query-gpu=name,driver_version",
         "--format=csv,noheader,nounits"], timeout=20
    )
    if code == 0 and out.strip():
        for line in out.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if parts and parts[0]:
                report.gpus.append(parts[0])
                if len(parts) > 1 and not report.driver:
                    report.driver = parts[1]
    elif report.nvenc_ok:
        report.problems.append(
            "nvidia-smi did not respond — NVENC may still work, but check drivers."
        )

    return report
