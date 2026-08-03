\# ⚡ NitroForge 4K

\### \*\*GPU-Accelerated Repair \& Delivery for Massive 4K Media \& Universal RAW Images\*\*

\*Fix unplayable high-bitrate camera masters and convert camera RAWs in minutes, not hours.\*  

\*\*◆ Powered by Yuva\*\*



\---



!\[Python Version](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge\&logo=python\&logoColor=white)

!\[GUI Framework](https://img.shields.io/badge/GUI-PyQt6-41CD52?style=for-the-badge\&logo=qt\&logoColor=white)

!\[GPU Engine](https://img.shields.io/badge/Engine-NVIDIA%20NVENC%20%2F%20CUDA-76B900?style=for-the-badge\&logo=nvidia\&logoColor=white)

!\[FFmpeg](https://img.shields.io/badge/Media-FFmpeg%208.0%2B-007808?style=for-the-badge\&logo=ffmpeg\&logoColor=white)

!\[Platform](https://img.shields.io/badge/Platform-Windows%2011%20%2F%2010-0078D4?style=for-the-badge\&logo=windows\&logoColor=white)



\---



\## 📖 Overview



\*\*NitroForge 4K\*\* is a desktop multimedia studio engineered to solve the most common playback and delivery bottlenecks in professional production workflows. High-bitrate 4K camera masters (10-bit, HDR, LPCM audio, All-Intra) often stutter or fail to play on client devices. Standard converters wash out colors, strip ICC profiles, or degrade quality.



NitroForge 4K combines an \*\*NVIDIA NVENC H.265/HEVC pipeline\*\* with a \*\*Universal Image \& RAW Studio\*\* inside a sleek, dark-themed \*\*PyQt6 animated GUI\*\*. It streams 50–100 GB files frame-by-frame with \*\*zero RAM buffering\*\* and strictly preserves Rec.709, BT.2020, HDR tags, EXIF data, and ICC color profiles.



\---



\## ✨ Key Features



\### 🎬 4K Video Studio

\* \*\*Universal Input \& 100+ Batch Queue:\*\* Drag-and-drop single files or entire folders (`.mp4`, `.mov`, `.mkv`, `.avi`, `.mxf`, `.mts`, `.m2ts`, `.ts`, and more). Recursively scans folders without loading video data into RAM.

\* \*\*Zero-Degradation Color Science:\*\* Explicitly retains color space metadata (`Rec.709`, `BT.2020`, `SMPTE ST 2084/PQ`, `HLG`) and maps pixel formats (`yuv420p` vs. `p010le` 10-bit) so exports never look washed out or color-shifted.

\* \*\*Smart Audio \& Deinterlacing:\*\* Eliminates uncompressed LPCM demuxer bottlenecks by transcoding to \*\*AAC 256k Stereo 48 kHz\*\* (or smart stream-copying compact AAC). Includes CUDA-accelerated deinterlacing (`yadif\_cuda`) for interlaced sources.

\* \*\*Constant Quality Encoding:\*\* Uses GPU-accelerated H.265 (`hevc\_nvenc`) with Auto Mode (\*\*CQ 21\*\*) for visually lossless camera masters (6–12× smaller files) or Manual Mode (\*\*CQ 18–28\*\*).



\### 🖼️ Universal Image \& Camera RAW Studio

\* \*\*Broad Format Compatibility:\*\* Standard formats (`JPG`, `PNG`, `WEBP`, `TIFF`, `BMP`, `ICO`), Apple/Next-Gen formats (`HEIC`, `HEIF`, `AVIF`), and Professional RAW formats (`DNG`, `CR2`, `CR3`, `NEF`, `ARW`, `RW2`, `ORF`).

\* \*\*Color Profile \& EXIF Retention:\*\* Automatically preserves embedded \*\*sRGB\*\*, \*\*Adobe RGB\*\*, and \*\*Display P3\*\* ICC profiles alongside full camera EXIF metadata.

\* \*\*Flexible Export Controls:\*\* Choice between Lossless PNG/WEBP or a granular quality slider (1–100) for JPG, WEBP, AVIF, and TIFF.



\### 🛡️ Smart Output Destinations

\* \*\*Option 1 — Safe In-Place Replacement:\*\* Writes to `.nfconv-temp.ext`, verifies integrity with `ffprobe`, sends the original file to the \*\*Windows Recycle Bin\*\*, and renames the output file to the original name.

\* \*\*Option 2 — Converted Folder Mode:\*\* Leaves original files untouched and exports everything to a `<original\_folder\_name>\_converted` directory while preserving your sub-folder hierarchy.



\### 🎨 Next-Generation Animated UI/GUI

\* \*\*Living Aurora Backdrop:\*\* Custom-painted gradient background orbiting at 25 FPS.

\* \*\*Interactive Glowing Cards:\*\* Tactile selection widgets for Quality Modes and Export Destinations.

\* \*\*Live Telemetry Tiles:\*\* Real-time feedback displaying Live FPS, Speed (`e.g., 4.5x`), ETA, File Counts, and Total Space Saved.

\* \*\*Rich CLI Fallback:\*\* Full terminal progress bars and tables when launched with `--cli`.



\---



\## 🏗️ Architecture \& Pipeline

"# NitroForge" 
