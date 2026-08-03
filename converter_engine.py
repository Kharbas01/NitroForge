# -*- coding: utf-8 -*-
"""
converter_engine.py
===================
GPU-accelerated NVENC conversion engine for

        NitroForge 4K  —  Powered by Yuva

Responsibilities
----------------
* Stream-based FFmpeg execution (-progress pipe:1) with zero RAM buffering.
* Explicit Rec.709 / BT.2020 / HDR color space tag retention and pixel
  format mapping so exported videos never suffer color-shifting.
* Audio transcoding to AAC 256k Stereo 48kHz (or smart copy).
* Option 1: Safe In-Place Replacement (write to .temp.ext, verify with
  ffprobe, move original to recycle bin, rename output).
* Option 2: Converted Folder Mode (<original_folder_name>_converted).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable, Dict, List, Optional

import config
from config import LOGGER
from media_probe import MediaInfo, MediaProbe, human_size, human_time


try:
    from send2trash import send2trash
    _HAS_SEND2TRASH = True
except ImportError:
    _HAS_SEND2TRASH = False


class QualityMode(Enum):
    AUTO = "Auto Mode (CQ 21)"
    MANUAL = "Manual Mode (CQ 18–28)"


class ExportMode(Enum):
    REPLACE = "Option 1 (Safe In-Place Replacement)"
    NEW_FOLDER = "Option 2 (Converted Folder)"


class Status(Enum):
    SUCCESS = "Success"
    FAILED = "Failed"
    SKIPPED = "Skipped"
    CANCELLED = "Cancelled"


@dataclass
class ConversionSettings:
    quality_mode: QualityMode = QualityMode.AUTO
    cq: int = config.DEFAULT_CQ
    preset: str = config.DEFAULT_PRESET
    container: str = config.DEFAULT_CONTAINER
    export_mode: ExportMode = ExportMode.NEW_FOLDER
    gpu_decode: bool = True
    smart_audio_copy: bool = False
    auto_deinterlace: bool = True
    verify_output: bool = True
    use_recycle_bin: bool = True
    encoder: str = config.VIDEO_ENCODER

    def describe(self) -> str:
        mode_str = f"CQ {self.cq}" if self.quality_mode == QualityMode.MANUAL else "Auto (CQ 21)"
        return f"{self.encoder.upper()} · {mode_str} · Preset {self.preset} · {self.container.upper()}"


class OutputPlanner:
    """Calculates destination paths for Option 1 and Option 2 export modes."""

    def __init__(self, settings: ConversionSettings, input_root: Optional[Path], root_is_folder: bool):
        self.settings = settings
        self.input_root = input_root.resolve() if input_root else None
        self.root_is_folder = root_is_folder

    @property
    def output_root(self) -> Optional[Path]:
        if self.settings.export_mode == ExportMode.REPLACE or not self.input_root:
            return None
        folder_name = self.input_root.name
        return self.input_root.parent / f"{folder_name}{config.CONVERTED_SUFFIX}"

    def describe_destination(self) -> str:
        if self.settings.export_mode == ExportMode.REPLACE:
            return "In-Place Replacement (.temp -> Verify -> Recycle Original -> Rename)"
        root = self.output_root
        return f"Converted Folder: {root.name}" if root else "Converted Folder"

    def plan_output(self, source: Path) -> Path:
        ext = f".{self.settings.container.lower()}"
        source = source.resolve()
        if self.settings.export_mode == ExportMode.REPLACE:
            return source.with_name(f"{source.stem}{config.TEMP_TAG}{ext}")

        if self.output_root and self.input_root and str(source).startswith(str(self.input_root)):
            try:
                rel = source.relative_to(self.input_root)
                dest_dir = self.output_root / rel.parent
            except ValueError:
                dest_dir = self.output_root
        else:
            dest_dir = source.parent / f"{source.parent.name}{config.CONVERTED_SUFFIX}"

        dest_dir.mkdir(parents=True, exist_ok=True)
        return dest_dir / f"{source.stem}{ext}"


@dataclass
class ProgressSnapshot:
    file_index: int
    total_files: int
    file_percent: float
    overall_percent: float
    out_time: float
    duration: float
    fps_text: str
    speed_text: str
    file_eta_text: str
    overall_eta_text: str


@dataclass
class FileResult:
    source: Path
    output: Optional[Path]
    status: Status
    message: str = ""
    source_size: int = 0
    output_size: int = 0
    saved_bytes: int = 0
    elapsed: float = 0.0

    def summary(self) -> str:
        if self.status == Status.SUCCESS:
            ratio = (self.saved_bytes / self.source_size * 100.0) if self.source_size else 0.0
            return (f"Done ({human_size(self.output_size)} · "
                    f"Saved {human_size(self.saved_bytes)} / {ratio:.1f}%) in {human_time(self.elapsed)}")
        return f"{self.status.value}: {self.message}"


class BatchConverter:
    """Executes GPU-accelerated conversions across a queue of media files."""

    def __init__(
        self,
        settings: ConversionSettings,
        planner: OutputPlanner,
        on_file_start: Optional[Callable[[int, MediaInfo], None]] = None,
        on_progress: Optional[Callable[[ProgressSnapshot], None]] = None,
        on_file_done: Optional[Callable[[int, FileResult], None]] = None,
        on_log: Optional[Callable[[str], None]] = None,
    ):
        self.settings = settings
        self.planner = planner
        self.on_file_start = on_file_start
        self.on_progress = on_progress
        self.on_file_done = on_file_done
        self.on_log = on_log
        self.results: List[FileResult] = []
        self._cancelled = False
        self._current_proc: Optional[subprocess.Popen] = None

    def log(self, msg: str) -> None:
        LOGGER.info(msg)
        if self.on_log:
            self.on_log(msg)

    def cancel(self) -> None:
        self._cancelled = True
        if self._current_proc and self._current_proc.poll() is None:
            self.log("⏹ Cancelling current conversion subprocess...")
            self._current_proc.terminate()

    def run(self, queue: List[MediaInfo]) -> List[FileResult]:
        self.results = []
        total_files = len(queue)
        overall_duration = sum(info.duration for info in queue if info.duration > 0)
        accumulated_duration = 0.0
        start_time = time.time()

        for idx, info in enumerate(queue):
            if self._cancelled:
                res = FileResult(info.path, None, Status.CANCELLED, "Batch cancelled by user")
                self.results.append(res)
                if self.on_file_done:
                    self.on_file_done(idx, res)
                continue

            if self.on_file_start:
                self.on_file_start(idx, info)

            res = self._convert_single(idx, total_files, info, accumulated_duration, overall_duration)
            self.results.append(res)
            accumulated_duration += max(0.0, info.duration)

            if self.on_file_done:
                self.on_file_done(idx, res)

        return self.results

    def _convert_single(
        self,
        idx: int,
        total_files: int,
        info: MediaInfo,
        accumulated_duration: float,
        overall_duration: float,
    ) -> FileResult:
        file_start = time.time()
        source = info.path
        target_path = self.planner.plan_output(source)

        if not info.ok or not info.video:
            return FileResult(source, None, Status.FAILED, "No decodable video stream found in probe")

        cmd = self._build_command(info, target_path)
        self.log(f"🎬 [File {idx+1}/{total_files}] Encoding {source.name} -> {target_path.name}")
        self.log(f"   Command: {' '.join(cmd)}")

        try:
            self._current_proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                **config.subprocess_kwargs(),
            )
        except OSError as exc:
            return FileResult(source, None, Status.FAILED, f"Failed to spawn ffmpeg: {exc}")

        # Stream progress loop
        duration = max(1.0, info.duration)
        fps_val = "0.0"
        speed_val = "1.0x"
        out_time_sec = 0.0

        if self._current_proc.stdout:
            for line_bytes in self._current_proc.stdout:
                line = line_bytes.decode("utf-8", errors="replace").strip()
                if line.startswith("fps="):
                    fps_val = line.split("=")[1].strip()
                elif line.startswith("speed="):
                    speed_val = line.split("=")[1].strip()
                elif line.startswith("out_time_ms="):
                    try:
                        ms = float(line.split("=")[1].strip())
                        out_time_sec = ms / 1_000_000.0
                    except ValueError:
                        pass
                elif line.startswith("progress="):
                    pct = min(100.0, (out_time_sec / duration) * 100.0)
                    overall_pct = min(
                        100.0,
                        ((accumulated_duration + out_time_sec) / max(1.0, overall_duration)) * 100.0,
                    )
                    elapsed = time.time() - file_start
                    file_eta = max(0.0, (duration - out_time_sec) / max(0.01, out_time_sec / max(0.1, elapsed)))
                    if self.on_progress:
                        self.on_progress(
                            ProgressSnapshot(
                                file_index=idx,
                                total_files=total_files,
                                file_percent=pct,
                                overall_percent=overall_pct,
                                out_time=out_time_sec,
                                duration=duration,
                                fps_text=f"{fps_val} fps",
                                speed_text=speed_val,
                                file_eta_text=human_time(file_eta),
                                overall_eta_text=human_time(file_eta * (total_files - idx)),
                            )
                        )

        returncode = self._current_proc.wait()
        self._current_proc = None
        elapsed = time.time() - file_start

        if self._cancelled:
            if target_path.exists():
                target_path.unlink(missing_ok=True)
            return FileResult(source, None, Status.CANCELLED, "Cancelled", info.size_bytes, 0, 0, elapsed)

        if returncode != 0 or not target_path.exists() or target_path.stat().st_size == 0:
            if target_path.exists():
                target_path.unlink(missing_ok=True)
            return FileResult(source, None, Status.FAILED, f"FFmpeg exited with code {returncode}", info.size_bytes, 0, 0, elapsed)

        # Verification step for Option 1 or general safety
        if self.settings.verify_output:
            self.log("🔍 Verifying output stream integrity with ffprobe...")
            probe_res = MediaProbe.probe(target_path)
            if not probe_res.ok:
                target_path.unlink(missing_ok=True)
                return FileResult(source, None, Status.FAILED, "Output verification failed: unreadable video", info.size_bytes, 0, 0, elapsed)

        final_path = target_path
        if self.settings.export_mode == ExportMode.REPLACE:
            final_path = self._finalize_in_place_replace(source, target_path)
            if not final_path:
                return FileResult(source, None, Status.FAILED, "Failed to replace original file", info.size_bytes, 0, 0, elapsed)

        out_size = final_path.stat().st_size
        saved = max(0, info.size_bytes - out_size)
        return FileResult(source, final_path, Status.SUCCESS, "Completed", info.size_bytes, out_size, saved, elapsed)

    def _finalize_in_place_replace(self, original: Path, temp_file: Path) -> Optional[Path]:
        """Send original to Recycle Bin and rename temp file to original name."""
        ext = f".{self.settings.container.lower()}"
        final_target = original.with_suffix(ext)

        try:
            if original.exists():
                if self.settings.use_recycle_bin and _HAS_SEND2TRASH:
                    self.log(f"♻ Sending original {original.name} to Recycle Bin...")
                    send2trash(str(original))
                else:
                    self.log(f"🗑 Deleting original {original.name}...")
                    original.unlink()

            temp_file.rename(final_target)
            return final_target
        except OSError as exc:
            self.log(f"❌ Error finalizing in-place replacement: {exc}")
            return None

    def _build_command(self, info: MediaInfo, target_path: Path) -> List[str]:
        ffmpeg = config.get_ffmpeg()
        cmd = [ffmpeg, "-hide_banner", "-y"]

        # Hardware decoding flag
        if self.settings.gpu_decode:
            cmd.extend(["-hwaccel", "cuda", "-hwaccel_output_format", "cuda"])

        cmd.extend(["-i", str(info.path)])

        # Video Encoder & Quality
        cmd.extend(["-c:v", self.settings.encoder])
        cmd.extend(["-preset", self.settings.preset])
        cmd.extend(["-rc", config.NVENC_RC, "-cq", str(self.settings.cq), "-b:v", "0"])

        if config.supports_modern_flags():
            cmd.extend(["-multipass", config.NVENC_MULTIPASS])
            cmd.extend(["-fps_mode", "passthrough"])

        cmd.extend(["-rc-lookahead", str(config.NVENC_RC_LOOKAHEAD)])
        cmd.extend(["-spatial-aq", str(config.NVENC_SPATIAL_AQ)])
        cmd.extend(["-aq-strength", str(config.NVENC_AQ_STRENGTH)])

        # Color Space & Metadata Preservation (Zero Degradation)
        video = info.video
        if video:
            eff = video.effective_color()
            if config.PRESERVE_COLOR_METADATA:
                cmd.extend(["-colorspace", eff["colorspace"]])
                cmd.extend(["-color_primaries", eff["color_primaries"]])
                cmd.extend(["-color_trc", eff["color_trc"]])
                cmd.extend(["-color_range", eff["color_range"]])

            # Pixel format retention (8-bit vs 10-bit)
            pix_fmt = config.PIX_FMT_10BIT if video.is_ten_bit_or_more else config.PIX_FMT_8BIT
            cmd.extend(["-pix_fmt", pix_fmt])

            # Auto-deinterlace if needed
            if self.settings.auto_deinterlace and video.is_interlaced:
                cmd.extend(["-vf", "yadif_cuda=mode=0:parity=auto"])

        # Audio Transcode to AAC 256k Stereo 48kHz (or smart copy)
        audio = info.primary_audio
        if audio and self.settings.smart_audio_copy and audio.codec in config.AUDIO_COPY_OK_CODECS:
            cmd.extend(["-c:a", "copy"])
        else:
            cmd.extend([
                "-c:a", config.AUDIO_CODEC,
                "-b:a", config.AUDIO_BITRATE,
                "-ac", str(config.AUDIO_CHANNELS),
                "-ar", str(config.AUDIO_SAMPLE_RATE),
            ])

        # Subtitles and Metadata
        cmd.extend(["-c:s", "copy", "-map_metadata", "0"])

        if self.settings.container.lower() in config.MOV_LIKE_CONTAINERS and self.settings.encoder == "hevc_nvenc":
            cmd.extend(["-tag:v", "hvc1"])

        cmd.extend(["-progress", "pipe:1", str(target_path)])
        return cmd

    def totals(self) -> dict:
        success = sum(1 for r in self.results if r.status == Status.SUCCESS)
        failed = sum(1 for r in self.results if r.status == Status.FAILED)
        skipped = sum(1 for r in self.results if r.status == Status.SKIPPED)
        cancelled = sum(1 for r in self.results if r.status == Status.CANCELLED)
        source_bytes = sum(r.source_size for r in self.results if r.status == Status.SUCCESS)
        output_bytes = sum(r.output_size for r in self.results if r.status == Status.SUCCESS)
        saved_bytes = sum(r.saved_bytes for r in self.results if r.status == Status.SUCCESS)
        elapsed = sum(r.elapsed for r in self.results)
        return {
            "success": success,
            "failed": failed,
            "skipped": skipped,
            "cancelled": cancelled,
            "source_bytes": source_bytes,
            "output_bytes": output_bytes,
            "saved_bytes": saved_bytes,
            "elapsed": elapsed,
        }