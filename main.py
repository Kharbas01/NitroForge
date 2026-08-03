# -*- coding: utf-8 -*-
"""
main.py
=======
Application entry point for

        NitroForge 4K  —  Powered by Yuva

Launches the next-generation animated PyQt6 desktop application by default,
or falls back to a Rich CLI workflow when invoked with --cli / --no-gui.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional

import config
from media_probe import MediaProbe, check_environment


def run_cli(paths: List[str]) -> int:
    """Fallback interactive CLI mode using rich."""
    try:
        from rich.console import Console
        from rich.panel import Panel
        from rich.table import Table
    except ImportError:
        print(f"[{config.APP_NAME}] Error: Please install rich ('pip install rich').")
        return 1

    console = Console()
    console.print(
        Panel(
            f"[bold cyan]{config.APP_NAME}[/bold cyan] [dim]v{config.APP_VERSION}[/dim]\n"
            f"[italic]{config.APP_SUBTITLE}[/italic]\n\n"
            f"[bold magenta]{config.BRAND_TEXT}[/bold magenta]",
            expand=False,
        )
    )

    env = check_environment()
    if not env.ffmpeg_ok:
        console.print(f"[bold red]FFmpeg Error:[/bold red] {config.INSTALL_HINT}")
        return 1
    if not env.nvenc_ok:
        console.print("[yellow]Warning: No NVENC encoders detected in FFmpeg.[/yellow]")

    files, root, is_folder = MediaProbe.collect_inputs(paths)
    if not files:
        console.print("[red]No supported video files found in the specified path(s).[/red]")
        return 1

    console.print(f"[green]Found {len(files)} video file(s) to convert.[/green]")
    table = Table(title="Queue Summary")
    table.add_column("File", style="cyan")
    table.add_column("Resolution / Codec", style="yellow")
    for idx, fp in enumerate(files[:10], start=1):
        info = MediaProbe.probe(fp)
        table.add_row(fp.name, info.summary_line())
    if len(files) > 10:
        table.add_row("...", f"+ {len(files) - 10} more files")

    console.print(table)
    console.print(f"\n[dim]{config.BRAND_MARK} {config.BRAND_TEXT}[/dim]")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(argv if argv is not None else sys.argv)
    config.setup_logging()

    if "--cli" in argv or "--no-gui" in argv:
        clean_args = [a for a in argv[1:] if a not in ("--cli", "--no-gui")]
        return run_cli(clean_args)

    from ui_app import run_gui
    return run_gui(argv)


if __name__ == "__main__":
    raise SystemExit(main())