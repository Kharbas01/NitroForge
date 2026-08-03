# -*- coding: utf-8 -*-
"""
ui_app.py
=========
The next-generation animated desktop interface of

        NitroForge 4K  —  Powered by Yuva

Built on PyQt6 with fully custom-painted widgets:
  • Aurora animated gradient background (live, 25 fps)
  • Cinematic staggered fade/slide landing screen with pulsing core
  • Interactive glowing selection cards (Auto/Manual, Replace/New-Folder)
  • Neon progress bars with animated value interpolation + moving shine
  • Live telemetry tiles: FPS, Speed (x), ETA, File n/N, Data written
  • Persistent "Powered by Yuva" footer on every single screen
"""

from __future__ import annotations

import math
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

from PyQt6.QtCore import (
    QEasingCurve, QObject, QPointF, QRectF, QSize, Qt, QThread, QTimer, QUrl,
    QPropertyAnimation, QParallelAnimationGroup, pyqtProperty, pyqtSignal, pyqtSlot,
)
from PyQt6.QtGui import (
    QBrush, QColor, QDesktopServices, QFont, QFontMetrics, QLinearGradient,
    QPainter, QPainterPath, QPen, QRadialGradient,
)
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QScrollArea, QSizePolicy, QSlider, QSpacerItem, QStackedWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView,
)

import config
from config import THEME
from converter_engine import (
    BatchConverter, ConversionSettings, ExportMode, FileResult, OutputPlanner,
    ProgressSnapshot, QualityMode, Status,
)
from media_probe import (
    EnvironmentReport, MediaInfo, MediaProbe, check_environment, human_size, human_time,
)


# ==========================================================================
#  STYLESHEET
# ==========================================================================
def build_stylesheet() -> str:
    t = THEME
    return f"""
    QWidget {{
        color: {t['text']};
        font-family: 'Segoe UI Variable', 'Segoe UI', 'Inter', sans-serif;
        font-size: 14px;
    }}
    QLabel {{ background: transparent; }}
    QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}

    QPushButton#primary {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 {t['accent']}, stop:1 {t['accent_3']});
        color: #FFFFFF; border: none; border-radius: 12px;
        padding: 13px 30px; font-size: 15px; font-weight: 600;
    }}
    QPushButton#primary:hover {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #8E72FF, stop:1 #FF57A8);
    }}
    QPushButton#primary:disabled {{ background: #2A2E44; color: {t['text_faint']}; }}

    QPushButton#ghost {{
        background: rgba(255,255,255,0.03); color: {t['text']};
        border: 1px solid {t['border']}; border-radius: 11px;
        padding: 11px 22px; font-size: 14px;
    }}
    QPushButton#ghost:hover {{ background: rgba(124,92,255,0.16); border-color: {t['accent']}; }}
    QPushButton#ghost:disabled {{ color: {t['text_faint']}; border-color: {t['border_soft']}; }}

    QPushButton#danger {{
        background: rgba(255,92,92,0.12); color: {t['danger']};
        border: 1px solid rgba(255,92,92,0.45); border-radius: 11px; padding: 11px 22px;
    }}
    QPushButton#danger:hover {{ background: rgba(255,92,92,0.24); }}

    QComboBox {{
        background: {t['card']}; border: 1px solid {t['border']};
        border-radius: 10px; padding: 9px 14px; min-width: 150px;
    }}
    QComboBox:hover {{ border-color: {t['accent']}; }}
    QComboBox::drop-down {{ border: none; width: 26px; }}
    QComboBox QAbstractItemView {{
        background: {t['panel_solid']}; border: 1px solid {t['border']};
        selection-background-color: {t['accent']}; outline: none; padding: 4px;
    }}

    QSlider::groove:horizontal {{
        height: 6px; border-radius: 3px; background: {t['border']};
    }}
    QSlider::sub-page:horizontal {{
        height: 6px; border-radius: 3px;
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 {t['accent_2']}, stop:1 {t['accent']});
    }}
    QSlider::handle:horizontal {{
        background: #FFFFFF; width: 18px; height: 18px;
        margin: -7px 0; border-radius: 9px; border: 2px solid {t['accent']};
    }}

    QCheckBox {{ spacing: 9px; color: {t['text_dim']}; }}
    QCheckBox::indicator {{
        width: 18px; height: 18px; border-radius: 5px;
        border: 1px solid {t['border']}; background: {t['card']};
    }}
    QCheckBox::indicator:checked {{
        background: {t['accent']}; border-color: {t['accent']};
    }}

    QPlainTextEdit {{
        background: rgba(6,7,14,0.72); border: 1px solid {t['border_soft']};
        border-radius: 12px; padding: 10px;
        font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: 12px;
        color: {t['text_dim']};
    }}

    QListWidget {{
        background: rgba(6,7,14,0.55); border: 1px solid {t['border_soft']};
        border-radius: 12px; padding: 6px; outline: none;
    }}
    QListWidget::item {{ padding: 8px 10px; border-radius: 8px; color: {t['text_dim']}; }}
    QListWidget::item:selected {{ background: rgba(124,92,255,0.20); color: {t['text']}; }}

    QTableWidget {{
        background: rgba(6,7,14,0.55); border: 1px solid {t['border_soft']};
        border-radius: 12px; gridline-color: {t['border_soft']}; outline: none;
    }}
    QHeaderView::section {{
        background: {t['panel_light']}; color: {t['text_dim']};
        padding: 8px; border: none; font-weight: 600;
    }}
    QTableWidget::item {{ padding: 6px; }}

    QScrollBar:vertical {{
        background: transparent; width: 10px; margin: 4px;
    }}
    QScrollBar::handle:vertical {{
        background: {t['border']}; border-radius: 5px; min-height: 30px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {t['accent']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0px; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 4px; }}
    QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 5px; }}
    """


def fade_in(widget: QWidget, duration: int = 480, delay: int = 0) -> None:
    """Reusable staggered fade-in that cleans up after itself."""
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)
    animation = QPropertyAnimation(effect, b"opacity", widget)
    animation.setDuration(duration)
    animation.setStartValue(0.0)
    animation.setEndValue(1.0)
    animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    animation.finished.connect(lambda: widget.setGraphicsEffect(None))
    widget._fade_anim = animation  # keep a reference alive
    if delay > 0:
        QTimer.singleShot(delay, animation.start)
    else:
        animation.start()


# ==========================================================================
#  CUSTOM PAINTED WIDGETS
# ==========================================================================
class AuroraBackground(QWidget):
    """Living gradient backdrop — three slow orbiting light sources."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(int(1000 / config.UI_FPS))
        self.setAutoFillBackground(False)

    def _tick(self) -> None:
        self._phase += 0.006
        if self._phase > math.tau:
            self._phase -= math.tau
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())

        base = QLinearGradient(rect.topLeft(), rect.bottomRight())
        base.setColorAt(0.0, QColor(config.THEME["bg_deep"]))
        base.setColorAt(1.0, QColor(config.THEME["bg"]))
        painter.fillRect(rect, base)

        width, height = rect.width(), rect.height()
        blobs = (
            (QColor(124, 92, 255, 62), 0.28, 0.20, 1.00, 0.75),
            (QColor(0, 229, 255, 44), 0.78, 0.30, 0.70, 1.20),
            (QColor(255, 61, 154, 40), 0.55, 0.86, 1.30, 0.60),
        )
        for color, cx, cy, sx, sy in blobs:
            x = width * (cx + 0.09 * math.sin(self._phase * sx))
            y = height * (cy + 0.09 * math.cos(self._phase * sy))
            radius = max(width, height) * 0.55
            gradient = QRadialGradient(QPointF(x, y), radius)
            gradient.setColorAt(0.0, color)
            transparent = QColor(color)
            transparent.setAlpha(0)
            gradient.setColorAt(1.0, transparent)
            painter.fillRect(rect, QBrush(gradient))

        painter.setPen(QPen(QColor(255, 255, 255, 10), 1))
        step = 46
        y = 0
        while y < height:
            painter.drawLine(0, int(y), int(width), int(y))
            y += step
        painter.end()


class GradientTitle(QWidget):
    """Big headline text painted with a horizontal accent gradient."""

    def __init__(self, text: str, size: int = 46, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._text = text
        self._font = QFont("Segoe UI", size, QFont.Weight.Bold)
        self._font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
        metrics = QFontMetrics(self._font)
        self.setMinimumHeight(metrics.height() + 12)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def setText(self, text: str) -> None:  # noqa: N802
        self._text = text
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setFont(self._font)
        gradient = QLinearGradient(0, 0, self.width(), 0)
        gradient.setColorAt(0.0, QColor("#FFFFFF"))
        gradient.setColorAt(0.45, QColor(config.THEME["accent_2"]))
        gradient.setColorAt(1.0, QColor(config.THEME["accent"]))
        painter.setPen(QPen(QBrush(gradient), 1))
        painter.drawText(
            self.rect(),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            self._text,
        )
        painter.end()


class PulseCore(QWidget):
    """Animated hero emblem: concentric pulsing rings around a glowing core."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(190, 190)
        self._t = 0.0
        timer = QTimer(self)
        timer.timeout.connect(self._tick)
        timer.start(int(1000 / config.UI_FPS))

    def _tick(self) -> None:
        self._t += 0.035
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        center = QPointF(self.width() / 2, self.height() / 2)
        max_radius = min(self.width(), self.height()) / 2 - 6

        for index in range(3):
            phase = (self._t + index * 0.8) % 3.0
            fraction = phase / 3.0
            radius = max_radius * (0.35 + 0.65 * fraction)
            alpha = int(150 * (1.0 - fraction))
            color = QColor(config.THEME["accent_2"])
            color.setAlpha(max(0, alpha))
            painter.setPen(QPen(color, 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(center, radius, radius)

        core_radius = max_radius * (0.30 + 0.02 * math.sin(self._t * 2))
        gradient = QRadialGradient(center, core_radius * 2.2)
        gradient.setColorAt(0.0, QColor(255, 255, 255, 235))
        gradient.setColorAt(0.35, QColor(124, 92, 255, 210))
        gradient.setColorAt(1.0, QColor(124, 92, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(gradient))
        painter.drawEllipse(center, core_radius * 2.2, core_radius * 2.2)

        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(center, core_radius * 0.42, core_radius * 0.42)

        painter.setPen(QPen(QColor(255, 255, 255, 90), 1.4))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for index in range(3):
            angle = self._t * (0.7 + index * 0.25) + index * 2.1
            rx = max_radius * (0.62 + 0.1 * index)
            ry = rx * 0.42
            painter.save()
            painter.translate(center)
            painter.rotate(math.degrees(angle) * 0.35 + index * 60)
            painter.drawEllipse(QPointF(0, 0), rx, ry)
            painter.restore()
        painter.end()


class GlassPanel(QFrame):
    """Frosted translucent container used for every content block."""

    def __init__(self, parent: Optional[QWidget] = None, radius: int = 18) -> None:
        super().__init__(parent)
        self._radius = radius
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)

        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(28, 32, 52, 190))
        gradient.setColorAt(1.0, QColor(15, 17, 28, 205))
        painter.fillPath(path, QBrush(gradient))
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1))
        painter.drawPath(path)
        painter.end()


class OptionCard(QFrame):
    """Interactive, glowing, selectable card (Auto/Manual, Replace/New folder)."""

    clicked = pyqtSignal()

    def __init__(
        self,
        icon: str,
        title: str,
        description: str,
        accent: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._glow = 0.0
        self._selected = False
        self._accent = QColor(accent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(122)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(14)

        icon_label = QLabel(icon)
        icon_label.setFont(QFont("Segoe UI Emoji", 26))
        icon_label.setFixedWidth(48)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_label)

        text_box = QVBoxLayout()
        text_box.setSpacing(4)
        self.title_label = QLabel(title)
        self.title_label.setFont(QFont("Segoe UI", 13, QFont.Weight.DemiBold))
        self.desc_label = QLabel(description)
        self.desc_label.setWordWrap(True)
        self.desc_label.setStyleSheet(f"color:{THEME['text_dim']}; font-size:12px;")
        text_box.addWidget(self.title_label)
        text_box.addWidget(self.desc_label)
        layout.addLayout(text_box, 1)

        self.check_label = QLabel("")
        self.check_label.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        self.check_label.setFixedWidth(26)
        self.check_label.setStyleSheet(f"color:{accent};")
        layout.addWidget(self.check_label)

        self._animation = QPropertyAnimation(self, b"glow", self)
        self._animation.setDuration(240)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)

    # ---- animated property ----
    def get_glow(self) -> float:
        return self._glow

    def set_glow(self, value: float) -> None:
        self._glow = float(value)
        self.update()

    glow = pyqtProperty(float, fget=get_glow, fset=set_glow)

    # ---- selection ----
    def is_selected(self) -> bool:
        return self._selected

    def set_selected(self, selected: bool) -> None:
        self._selected = bool(selected)
        self.check_label.setText("✔" if selected else "")
        self._animate_to(1.0 if selected else 0.0)

    def _animate_to(self, target: float) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._glow)
        self._animation.setEndValue(target)
        self._animation.start()

    # ---- events ----
    def enterEvent(self, event) -> None:  # noqa: N802
        if not self._selected:
            self._animate_to(0.55)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if not self._selected:
            self._animate_to(0.0)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 16, 16)

        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        blend = self._glow
        gradient.setColorAt(0.0, QColor(
            int(21 + 26 * blend), int(24 + 20 * blend), int(40 + 34 * blend), 235))
        gradient.setColorAt(1.0, QColor(
            int(15 + 18 * blend), int(17 + 14 * blend), int(28 + 26 * blend), 235))
        painter.fillPath(path, QBrush(gradient))

        border = QColor(config.THEME["border"])
        accent = QColor(self._accent)
        mix = lambda a, b, f: int(a + (b - a) * f)  # noqa: E731
        pen_color = QColor(
            mix(border.red(), accent.red(), blend),
            mix(border.green(), accent.green(), blend),
            mix(border.blue(), accent.blue(), blend),
            255,
        )
        painter.setPen(QPen(pen_color, 1.6 if self._selected else 1.1))
        painter.drawPath(path)

        if blend > 0.05:
            glow_color = QColor(accent)
            glow_color.setAlpha(int(46 * blend))
            painter.setPen(QPen(glow_color, 5))
            painter.drawPath(path)
        painter.end()


class NeonProgressBar(QWidget):
    """Smoothly interpolated gradient bar with a travelling shine highlight."""

    def __init__(self, height: int = 26, show_text: bool = True,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._value = 0.0
        self._shine = 0.0
        self._show_text = show_text
        self._label = ""
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self._animation = QPropertyAnimation(self, b"value", self)
        self._animation.setDuration(320)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        timer = QTimer(self)
        timer.timeout.connect(self._tick)
        timer.start(int(1000 / config.UI_FPS))

    def _tick(self) -> None:
        self._shine = (self._shine + 0.012) % 1.4
        if self._value > 0:
            self.update()

    def get_value(self) -> float:
        return self._value

    def set_value(self, value: float) -> None:
        self._value = max(0.0, min(100.0, float(value)))
        self.update()

    value = pyqtProperty(float, fget=get_value, fset=set_value)

    def animate_to(self, target: float, label: str = "") -> None:
        self._label = label
        self._animation.stop()
        self._animation.setStartValue(self._value)
        self._animation.setEndValue(max(0.0, min(100.0, float(target))))
        self._animation.start()

    def reset(self) -> None:
        self._animation.stop()
        self._value = 0.0
        self._label = ""
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        radius = rect.height() / 2

        track = QPainterPath()
        track.addRoundedRect(rect, radius, radius)
        painter.fillPath(track, QColor(255, 255, 255, 16))

        fraction = self._value / 100.0
        if fraction > 0.001:
            fill_rect = QRectF(rect)
            fill_rect.setWidth(max(rect.height(), rect.width() * fraction))
            fill_path = QPainterPath()
            fill_path.addRoundedRect(fill_rect, radius, radius)

            gradient = QLinearGradient(fill_rect.topLeft(), fill_rect.topRight())
            gradient.setColorAt(0.0, QColor(config.THEME["accent_2"]))
            gradient.setColorAt(0.55, QColor(config.THEME["accent"]))
            gradient.setColorAt(1.0, QColor(config.THEME["accent_3"]))
            painter.fillPath(fill_path, QBrush(gradient))

            painter.save()
            painter.setClipPath(fill_path)
            shine_x = fill_rect.width() * (self._shine - 0.2)
            shine = QLinearGradient(shine_x, 0, shine_x + fill_rect.width() * 0.22, 0)
            shine.setColorAt(0.0, QColor(255, 255, 255, 0))
            shine.setColorAt(0.5, QColor(255, 255, 255, 70))
            shine.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.fillRect(fill_rect, QBrush(shine))
            painter.restore()

        painter.setPen(QPen(QColor(255, 255, 255, 26), 1))
        painter.drawPath(track)

        if self._show_text:
            painter.setPen(QColor("#FFFFFF"))
            font = QFont("Segoe UI", 10, QFont.Weight.DemiBold)
            painter.setFont(font)
            text = self._label or f"{self._value:.1f}%"
            painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), text)
        painter.end()


class StatTile(GlassPanel):
    """Compact telemetry tile (FPS / Speed / ETA / Files / Data)."""

    def __init__(self, caption: str, value: str = "—", accent: Optional[str] = None,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent, radius=14)
        self.setMinimumHeight(76)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(2)

        self.caption_label = QLabel(caption.upper())
        caption_font = QFont("Segoe UI", 8, QFont.Weight.Bold)
        caption_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.4)
        self.caption_label.setFont(caption_font)
        self.caption_label.setStyleSheet(f"color:{THEME['text_faint']};")

        self.value_label = QLabel(value)
        self.value_label.setFont(QFont("Segoe UI", 19, QFont.Weight.Bold))
        self.value_label.setStyleSheet(f"color:{accent or THEME['text']};")

        layout.addWidget(self.caption_label)
        layout.addWidget(self.value_label)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)


class DropZone(QFrame):
    """Dashed animated drop target that accepts files *and* folders."""

    pathsDropped = pyqtSignal(list)
    browseFileRequested = pyqtSignal()
    browseFolderRequested = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setMinimumHeight(168)
        self._hover = False
        self._dash_offset = 0.0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("Drop a video file or an entire folder here")
        title.setFont(QFont("Segoe UI", 15, QFont.Weight.DemiBold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        hint = QLabel(
            "MP4 · MOV · MKV · AVI · MXF · MTS · M2TS · TS   —   folders are scanned recursively"
        )
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet(f"color:{THEME['text_faint']}; font-size:12px;")

        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        buttons.setAlignment(Qt.AlignmentFlag.AlignCenter)
        file_button = QPushButton("  Select File  ")
        file_button.setObjectName("ghost")
        file_button.setCursor(Qt.CursorShape.PointingHandCursor)
        file_button.clicked.connect(self.browseFileRequested.emit)
        folder_button = QPushButton("  Select Folder  ")
        folder_button.setObjectName("ghost")
        folder_button.setCursor(Qt.CursorShape.PointingHandCursor)
        folder_button.clicked.connect(self.browseFolderRequested.emit)
        buttons.addWidget(file_button)
        buttons.addWidget(folder_button)

        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addLayout(buttons)

        timer = QTimer(self)
        timer.timeout.connect(self._tick)
        timer.start(60)

    def _tick(self) -> None:
        self._dash_offset = (self._dash_offset + 0.6) % 24
        self.update()

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            self._hover = True
            self.update()
            event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()

    def dropEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        paths = [
            url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()
        ]
        if paths:
            self.pathsDropped.emit(paths)
            event.acceptProposedAction()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        path = QPainterPath()
        path.addRoundedRect(rect, 18, 18)
        painter.fillPath(
            path, QColor(124, 92, 255, 34) if self._hover else QColor(255, 255, 255, 10)
        )
        pen = QPen(
            QColor(config.THEME["accent"]) if self._hover else QColor(config.THEME["border"]),
            1.8,
        )
        pen.setStyle(Qt.PenStyle.CustomDashLine)
        pen.setDashPattern([7, 6])
        pen.setDashOffset(self._dash_offset)
        painter.setPen(pen)
        painter.drawPath(path)
        painter.end()


class BrandFooter(QWidget):
    """The persistent 'Powered by Yuva' signature (visible on every screen)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(46)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(28, 0, 28, 0)
        layout.setSpacing(10)

        left = QLabel(f"{config.APP_NAME}  v{config.APP_VERSION}")
        left.setStyleSheet(f"color:{THEME['text_faint']}; font-size:11px;")

        self.mark = QLabel(config.BRAND_MARK)
        self.mark.setStyleSheet(f"color:{THEME['accent_2']}; font-size:13px;")

        brand = QLabel(config.BRAND_TEXT)
        brand_font = QFont("Segoe UI", 11, QFont.Weight.DemiBold)
        brand_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.6)
        brand.setFont(brand_font)
        brand.setStyleSheet(f"color:{THEME['text_dim']};")

        layout.addWidget(left)
        layout.addStretch(1)
        layout.addWidget(self.mark)
        layout.addWidget(brand)

        # gentle breathing glow on the diamond mark
        self._effect = QGraphicsOpacityEffect(self.mark)
        self.mark.setGraphicsEffect(self._effect)
        self._pulse = QPropertyAnimation(self._effect, b"opacity", self)
        self._pulse.setDuration(2100)
        self._pulse.setStartValue(0.35)
        self._pulse.setKeyValueAt(0.5, 1.0)
        self._pulse.setEndValue(0.35)
        self._pulse.setLoopCount(-1)
        self._pulse.start()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
        painter.drawLine(20, 0, self.width() - 20, 0)
        painter.end()


# ==========================================================================
#  BACKGROUND WORKERS
# ==========================================================================
class ScanWorker(QObject):
    progress = pyqtSignal(int, int, str)
    finished = pyqtSignal(list, object, bool)   # infos, root, root_is_folder
    failed = pyqtSignal(str)

    def __init__(self, paths: List[str]) -> None:
        super().__init__()
        self.paths = paths
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    @pyqtSlot()
    def run(self) -> None:
        try:
            files, root, is_folder = MediaProbe.collect_inputs(self.paths)
            if not files:
                self.failed.emit("No supported video files were found in that selection.")
                return
            infos = MediaProbe.probe_many(
                files,
                on_progress=lambda done, total, name: self.progress.emit(done, total, name),
                should_cancel=lambda: self._cancel,
            )
            self.finished.emit(infos, root, is_folder)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class ConvertWorker(QObject):
    fileStarted = pyqtSignal(int, object)
    progressed = pyqtSignal(object)
    fileFinished = pyqtSignal(int, object)
    logged = pyqtSignal(str)
    finished = pyqtSignal(list, dict)

    def __init__(self, queue: List[MediaInfo], settings: ConversionSettings,
                 planner: OutputPlanner) -> None:
        super().__init__()
        self.queue = queue
        self.batch = BatchConverter(
            settings=settings,
            planner=planner,
            on_file_start=lambda index, info: self.fileStarted.emit(index, info),
            on_progress=lambda snapshot: self.progressed.emit(snapshot),
            on_file_done=lambda index, result: self.fileFinished.emit(index, result),
            on_log=lambda message: self.logged.emit(message),
        )

    def cancel(self) -> None:
        self.batch.cancel()

    @pyqtSlot()
    def run(self) -> None:
        try:
            results = self.batch.run(self.queue)
        except Exception as exc:  # noqa: BLE001
            self.logged.emit(f"❌ Fatal batch error: {exc}")
            results = self.batch.results
        self.finished.emit(results, self.batch.totals())


# ==========================================================================
#  SCREEN 1 — ANIMATED LANDING
# ==========================================================================
class LandingScreen(QWidget):
    launchRequested = pyqtSignal()

    def __init__(self, environment: EnvironmentReport, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.environment = environment

        outer = QVBoxLayout(self)
        outer.setContentsMargins(60, 40, 60, 20)
        outer.setSpacing(0)
        outer.addStretch(1)

        hero = QHBoxLayout()
        hero.setSpacing(46)

        self.core = PulseCore()
        hero.addWidget(self.core, 0, Qt.AlignmentFlag.AlignVCenter)

        text_column = QVBoxLayout()
        text_column.setSpacing(12)

        self.kicker = QLabel("NVENC · H.265 · ZERO-DEGRADATION PIPELINE")
        kicker_font = QFont("Segoe UI", 9, QFont.Weight.Bold)
        kicker_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3.0)
        self.kicker.setFont(kicker_font)
        self.kicker.setStyleSheet(f"color:{THEME['accent_2']};")

        self.title = GradientTitle(config.APP_NAME, size=46)
        self.subtitle = QLabel(config.APP_SUBTITLE)
        self.subtitle.setFont(QFont("Segoe UI", 15))
        self.subtitle.setStyleSheet(f"color:{THEME['text_dim']};")
        self.subtitle.setWordWrap(True)

        chips = QHBoxLayout()
        chips.setSpacing(10)
        for text in (
            "50–100 GB safe", "Batch 100+ files", "Rec.709 / BT.2020 preserved",
            "LPCM → AAC 256k", "In-place or _converted",
        ):
            chip = QLabel(f"  {text}  ")
            chip.setStyleSheet(
                f"color:{THEME['text_dim']}; background: rgba(255,255,255,0.05);"
                f"border:1px solid {THEME['border']}; border-radius:12px;"
                f"padding:6px 10px; font-size:11px;"
            )
            chips.addWidget(chip)
        chips.addStretch(1)

        self.launch_button = QPushButton("Launch Console  →")
        self.launch_button.setObjectName("primary")
        self.launch_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.launch_button.setFixedWidth(230)
        self.launch_button.clicked.connect(self.launchRequested.emit)
        shadow = QGraphicsDropShadowEffect(self.launch_button)
        shadow.setBlurRadius(38)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(124, 92, 255, 150))
        self.launch_button.setGraphicsEffect(shadow)

        self.status = QLabel(environment.status_line())
        self.status.setStyleSheet(
            f"color:{THEME['success'] if environment.ready else THEME['warning']};"
            f"font-size:12px;"
        )
        self.status.setWordWrap(True)

        button_row = QHBoxLayout()
        button_row.setSpacing(18)
        button_row.addWidget(self.launch_button)
        button_row.addWidget(self.status, 1)

        text_column.addWidget(self.kicker)
        text_column.addWidget(self.title)
        text_column.addWidget(self.subtitle)
        text_column.addSpacing(6)
        text_column.addLayout(chips)
        text_column.addSpacing(20)
        text_column.addLayout(button_row)

        hero.addLayout(text_column, 1)
        outer.addLayout(hero)
        outer.addSpacing(26)

        if environment.problems or not environment.ready:
            warning = GlassPanel(radius=14)
            warning_layout = QVBoxLayout(warning)
            warning_layout.setContentsMargins(18, 14, 18, 14)
            warning_layout.setSpacing(6)
            header = QLabel("⚠  Environment warnings")
            header.setStyleSheet(f"color:{THEME['warning']}; font-weight:600;")
            warning_layout.addWidget(header)
            problems = list(environment.problems)
            if not environment.ffmpeg_ok:
                problems.append(config.INSTALL_HINT.strip())
            for problem in problems:
                item = QLabel("•  " + problem.replace("\n", "\n    "))
                item.setWordWrap(True)
                item.setStyleSheet(f"color:{THEME['text_dim']}; font-size:12px;")
                warning_layout.addWidget(item)
            outer.addWidget(warning)
            self.launch_button.setEnabled(environment.ffmpeg_ok)

        outer.addStretch(1)
        self._played = False

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._played:
            return
        self._played = True
        for delay, widget in (
            (0, self.core), (120, self.kicker), (220, self.title),
            (330, self.subtitle), (440, self.launch_button), (540, self.status),
        ):
            fade_in(widget, 520, delay)


# ==========================================================================
#  SCREEN 2 — SETUP / CONFIGURATION
# ==========================================================================
def section_title(text: str, step: str) -> QWidget:
    holder = QWidget()
    layout = QHBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(10)

    badge = QLabel(step)
    badge.setFixedSize(24, 24)
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    badge.setStyleSheet(
        f"background:{THEME['accent']}; color:white; border-radius:12px;"
        f"font-size:11px; font-weight:700;"
    )
    label = QLabel(text)
    label.setFont(QFont("Segoe UI", 13, QFont.Weight.DemiBold))
    layout.addWidget(badge)
    layout.addWidget(label)
    layout.addStretch(1)
    return holder


class SetupScreen(QWidget):
    startRequested = pyqtSignal(list, object, object)   # infos, settings, planner
    backRequested = pyqtSignal()

    def __init__(self, environment: EnvironmentReport, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.environment = environment
        self.infos: List[MediaInfo] = []
        self.input_root: Optional[Path] = None
        self.root_is_folder = False
        self._scan_thread: Optional[QThread] = None
        self._scan_worker: Optional[ScanWorker] = None

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        scroll.setWidget(container)
        root_layout.addWidget(scroll, 1)

        layout = QVBoxLayout(container)
        layout.setContentsMargins(46, 28, 46, 28)
        layout.setSpacing(18)

        # ---------------- header ----------------
        header = QHBoxLayout()
        heading = GradientTitle("Configure Batch", size=27)
        heading.setMaximumHeight(48)
        back = QPushButton("←  Home")
        back.setObjectName("ghost")
        back.setCursor(Qt.CursorShape.PointingHandCursor)
        back.clicked.connect(self.backRequested.emit)
        header.addWidget(heading, 1)
        header.addWidget(back, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        # ---------------- STEP 1: source ----------------
        layout.addWidget(section_title("Source — single file or an entire folder", "1"))
        self.drop_zone = DropZone()
        self.drop_zone.pathsDropped.connect(self.handle_paths)
        self.drop_zone.browseFileRequested.connect(self.browse_files)
        self.drop_zone.browseFolderRequested.connect(self.browse_folder)
        layout.addWidget(self.drop_zone)

        self.scan_bar = NeonProgressBar(height=20)
        self.scan_bar.setVisible(False)
        layout.addWidget(self.scan_bar)

        self.queue_panel = GlassPanel(radius=14)
        queue_layout = QVBoxLayout(self.queue_panel)
        queue_layout.setContentsMargins(18, 14, 18, 14)
        queue_layout.setSpacing(8)
        self.queue_headline = QLabel("No source selected yet.")
        self.queue_headline.setFont(QFont("Segoe UI", 12, QFont.Weight.DemiBold))
        self.queue_detail = QLabel("")
        self.queue_detail.setWordWrap(True)
        self.queue_detail.setStyleSheet(f"color:{THEME['text_dim']}; font-size:12px;")
        self.queue_preview = QListWidget()
        self.queue_preview.setMaximumHeight(158)
        self.queue_preview.setVisible(False)
        queue_layout.addWidget(self.queue_headline)
        queue_layout.addWidget(self.queue_detail)
        queue_layout.addWidget(self.queue_preview)
        layout.addWidget(self.queue_panel)

        # ---------------- STEP 2: quality ----------------
        layout.addWidget(section_title("Quality mode — NVENC constant quality", "2"))
        quality_row = QHBoxLayout()
        quality_row.setSpacing(16)
        self.auto_card = OptionCard(
            "⚡", "Auto Mode  ·  CQ 21",
            "Recommended. Visually lossless for camera masters, roughly 6–12× smaller "
            "files, fastest decision-free path.",
            THEME["accent_2"],
        )
        self.manual_card = OptionCard(
            "🎚", "Manual Mode  ·  CQ 18–28",
            "Take control of the rate factor. Lower = bigger and closer to the master, "
            "higher = smaller and lighter.",
            THEME["accent_3"],
        )
        self.auto_card.clicked.connect(lambda: self.select_quality(QualityMode.AUTO))
        self.manual_card.clicked.connect(lambda: self.select_quality(QualityMode.MANUAL))
        quality_row.addWidget(self.auto_card)
        quality_row.addWidget(self.manual_card)
        layout.addLayout(quality_row)

        self.cq_panel = GlassPanel(radius=14)
        cq_layout = QHBoxLayout(self.cq_panel)
        cq_layout.setContentsMargins(18, 12, 18, 12)
        cq_layout.setSpacing(14)
        cq_caption = QLabel("Constant Quality (CQ)")
        cq_caption.setStyleSheet(f"color:{THEME['text_dim']};")
        self.cq_slider = QSlider(Qt.Orientation.Horizontal)
        self.cq_slider.setRange(config.MIN_CQ, config.MAX_CQ)
        self.cq_slider.setValue(config.DEFAULT_CQ)
        self.cq_slider.setEnabled(False)
        self.cq_value = QLabel(str(config.DEFAULT_CQ))
        self.cq_value.setFixedWidth(38)
        self.cq_value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cq_value.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
        self.cq_value.setStyleSheet(f"color:{THEME['accent_2']};")
        self.cq_hint = QLabel("18 = near-master   •   21 = balanced   •   28 = tiny")
        self.cq_hint.setStyleSheet(f"color:{THEME['text_faint']}; font-size:11px;")
        self.cq_slider.valueChanged.connect(
            lambda value: self.cq_value.setText(str(value))
        )
        cq_layout.addWidget(cq_caption)
        cq_layout.addWidget(self.cq_slider, 1)
        cq_layout.addWidget(self.cq_value)
        cq_layout.addWidget(self.cq_hint)
        layout.addWidget(self.cq_panel)

        # ---------------- STEP 3: destination ----------------
        layout.addWidget(section_title("Output destination", "3"))
        export_row = QHBoxLayout()
        export_row.setSpacing(16)
        self.replace_card = OptionCard(
            "♻", "Option 1  ·  Safe In-Place Replace",
            "Encode to <name>.nfconv-temp.ext, verify it with ffprobe, then retire the "
            "original to the Recycle Bin and rename the temp file.",
            THEME["warning"],
        )
        self.folder_card = OptionCard(
            "📁", "Option 2  ·  Converted Folder",
            "Originals are never touched. Everything is written to "
            "<folder_name>_converted next to the source, keeping the sub-folder tree.",
            THEME["success"],
        )
        self.replace_card.clicked.connect(lambda: self.select_export(ExportMode.REPLACE))
        self.folder_card.clicked.connect(lambda: self.select_export(ExportMode.NEW_FOLDER))
        export_row.addWidget(self.replace_card)
        export_row.addWidget(self.folder_card)
        layout.addLayout(export_row)

        self.destination_label = QLabel("")
        self.destination_label.setWordWrap(True)
        self.destination_label.setStyleSheet(f"color:{THEME['text_faint']}; font-size:12px;")
        layout.addWidget(self.destination_label)

        # ---------------- STEP 4: container + toggles ----------------
        layout.addWidget(section_title("Export format & engine options", "4"))
        options_panel = GlassPanel(radius=14)
        options_layout = QGridLayout(options_panel)
        options_layout.setContentsMargins(18, 16, 18, 16)
        options_layout.setHorizontalSpacing(20)
        options_layout.setVerticalSpacing(12)

        container_label = QLabel("Target container")
        container_label.setStyleSheet(f"color:{THEME['text_dim']};")
        self.container_combo = QComboBox()
        self.container_combo.addItems(["MP4", "MOV", "MKV"])
        self.container_combo.currentTextChanged.connect(lambda _: self.refresh_destination())

        preset_label = QLabel("NVENC preset")
        preset_label.setStyleSheet(f"color:{THEME['text_dim']};")
        self.preset_combo = QComboBox()
        for name in config.PRESET_CHOICES:
            self.preset_combo.addItem(name)
        self.preset_combo.setCurrentText("Balanced")

        self.gpu_check = QCheckBox("Use CUDA hardware decoding (auto-falls back if unsupported)")
        self.gpu_check.setChecked(True)
        self.audio_check = QCheckBox("Smart audio: stream-copy AAC that is already compact")
        self.audio_check.setChecked(False)
        self.deint_check = QCheckBox("Auto-deinterlace interlaced sources (framerate preserved)")
        self.deint_check.setChecked(True)
        self.verify_check = QCheckBox("Verify every output with ffprobe before finalising")
        self.verify_check.setChecked(True)
        self.trash_check = QCheckBox("Send replaced originals to the Recycle Bin (Option 1)")
        self.trash_check.setChecked(True)

        options_layout.addWidget(container_label, 0, 0)
        options_layout.addWidget(self.container_combo, 0, 1)
        options_layout.addWidget(preset_label, 0, 2)
        options_layout.addWidget(self.preset_combo, 0, 3)
        options_layout.addWidget(self.gpu_check, 1, 0, 1, 4)
        options_layout.addWidget(self.audio_check, 2, 0, 1, 4)
        options_layout.addWidget(self.deint_check, 3, 0, 1, 4)
        options_layout.addWidget(self.verify_check, 4, 0, 1, 4)
        options_layout.addWidget(self.trash_check, 5, 0, 1, 4)
        options_layout.setColumnStretch(4, 1)
        layout.addWidget(options_panel)

        # ---------------- launch ----------------
        launch_row = QHBoxLayout()
        launch_row.setSpacing(16)
        self.recipe_label = QLabel("")
        self.recipe_label.setWordWrap(True)
        self.recipe_label.setStyleSheet(f"color:{THEME['text_dim']}; font-size:12px;")
        self.start_button = QPushButton("Start Conversion  ▶")
        self.start_button.setObjectName("primary")
        self.start_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_button.setFixedWidth(240)
        self.start_button.setEnabled(False)
        self.start_button.clicked.connect(self.emit_start)
        launch_row.addWidget(self.recipe_label, 1)
        launch_row.addWidget(self.start_button)
        layout.addLayout(launch_row)
        layout.addStretch(1)

        # defaults
        self.quality_mode = QualityMode.AUTO
        self.export_mode = ExportMode.NEW_FOLDER
        self.select_quality(QualityMode.AUTO)
        self.select_export(ExportMode.NEW_FOLDER)

    # ------------------------------------------------------------------
    #  selection handlers
    # ------------------------------------------------------------------
    def select_quality(self, mode: QualityMode) -> None:
        self.quality_mode = mode
        self.auto_card.set_selected(mode is QualityMode.AUTO)
        self.manual_card.set_selected(mode is QualityMode.MANUAL)
        manual = mode is QualityMode.MANUAL
        self.cq_slider.setEnabled(manual)
        if not manual:
            self.cq_slider.setValue(config.DEFAULT_CQ)
        self.refresh_destination()

    def select_export(self, mode: ExportMode) -> None:
        self.export_mode = mode
        self.replace_card.set_selected(mode is ExportMode.REPLACE)
        self.folder_card.set_selected(mode is ExportMode.NEW_FOLDER)
        self.trash_check.setEnabled(mode is ExportMode.REPLACE)
        self.refresh_destination()

    # ------------------------------------------------------------------
    def current_settings(self) -> ConversionSettings:
        encoder = (
            config.VIDEO_ENCODER if self.environment.hevc_nvenc
            else config.VIDEO_ENCODER_FALLBACK
        )
        return ConversionSettings(
            quality_mode=self.quality_mode,
            cq=self.cq_slider.value(),
            preset=config.PRESET_CHOICES.get(self.preset_combo.currentText(),
                                             config.DEFAULT_PRESET),
            container=self.container_combo.currentText().lower(),
            export_mode=self.export_mode,
            gpu_decode=self.gpu_check.isChecked(),
            smart_audio_copy=self.audio_check.isChecked(),
            auto_deinterlace=self.deint_check.isChecked(),
            verify_output=self.verify_check.isChecked(),
            use_recycle_bin=self.trash_check.isChecked(),
            encoder=encoder,
        )

    def current_planner(self) -> OutputPlanner:
        return OutputPlanner(self.current_settings(), self.input_root, self.root_is_folder)

    def refresh_destination(self) -> None:
        settings = self.current_settings()
        self.recipe_label.setText("Recipe:  " + settings.describe())
        if not self.input_root:
            self.destination_label.setText("Select a source to preview the destination.")
            return
        planner = OutputPlanner(settings, self.input_root, self.root_is_folder)
        if self.export_mode is ExportMode.REPLACE:
            self.destination_label.setText(
                "⚠  Originals will be permanently replaced after a successful ffprobe "
                "verification. " + ("They go to the Recycle Bin first."
                                    if self.trash_check.isChecked() else
                                    "They will be deleted directly.")
            )
        else:
            self.destination_label.setText("Destination folder:  " + planner.describe_destination())

    # ------------------------------------------------------------------
    #  source selection & scanning
    # ------------------------------------------------------------------
    def browse_files(self) -> None:
        patterns = " ".join(f"*{ext}" for ext in config.VIDEO_EXTENSIONS)
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select video file(s)", "", f"Video files ({patterns});;All files (*.*)"
        )
        if paths:
            self.handle_paths(paths)

    def browse_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select a folder to scan recursively")
        if folder:
            self.handle_paths([folder])

    def handle_paths(self, paths: List[str]) -> None:
        if self._scan_thread is not None:
            return
        self.start_button.setEnabled(False)
        self.queue_preview.clear()
        self.queue_preview.setVisible(False)
        self.queue_headline.setText("Scanning source…")
        self.queue_detail.setText("Probing streams with ffprobe (no video data is loaded).")
        self.scan_bar.setVisible(True)
        self.scan_bar.reset()

        self._scan_thread = QThread(self)
        self._scan_worker = ScanWorker([str(p) for p in paths])
        self._scan_worker.moveToThread(self._scan_thread)
        self._scan_thread.started.connect(self._scan_worker.run)
        self._scan_worker.progress.connect(self.on_scan_progress)
        self._scan_worker.finished.connect(self.on_scan_finished)
        self._scan_worker.failed.connect(self.on_scan_failed)
        self._scan_thread.start()

    def _stop_scan_thread(self) -> None:
        if self._scan_thread:
            self._scan_thread.quit()
            self._scan_thread.wait(4000)
            self._scan_thread.deleteLater()
        self._scan_thread = None
        self._scan_worker = None

    @pyqtSlot(int, int, str)
    def on_scan_progress(self, done: int, total: int, name: str) -> None:
        self.scan_bar.animate_to(done / max(1, total) * 100.0, f"Probing {done}/{total} — {name}")

    @pyqtSlot(list, object, bool)
    def on_scan_finished(self, infos: list, root: object, is_folder: bool) -> None:
        self._stop_scan_thread()
        self.scan_bar.setVisible(False)
        self.infos = [info for info in infos if isinstance(info, MediaInfo)]
        self.input_root = Path(root) if root else None
        self.root_is_folder = bool(is_folder)

        usable = [info for info in self.infos if info.ok]
        broken = [info for info in self.infos if not info.ok]
        total_bytes = sum(info.size_bytes for info in usable)
        total_seconds = sum(info.duration for info in usable)
        flagged = sum(1 for info in usable if info.bottlenecks())
        hdr = sum(1 for info in usable if info.is_hdr)
        ten_bit = sum(1 for info in usable if info.bit_depth >= 10)

        self.queue_headline.setText(
            f"{len(usable)} file(s) queued  •  {human_size(total_bytes)}  •  "
            f"{human_time(total_seconds)} of footage"
        )
        details = [
            f"{flagged} file(s) show playback bottlenecks",
            f"{hdr} HDR", f"{ten_bit} ten-bit or deeper",
        ]
        if broken:
            details.append(f"{len(broken)} unreadable (will be skipped)")
        if self.input_root:
            details.append(f"root: {self.input_root}")
        self.queue_detail.setText("   ·   ".join(details))

        self.queue_preview.setVisible(True)
        for index, info in enumerate(self.infos, start=1):
            icon = {"critical": "🔴", "warn": "🟠", "ok": "🟢"}.get(info.severity(), "•")
            if not info.ok:
                icon = "⛔"
            issues = "; ".join(info.bottlenecks()) or "clean"
            item = QListWidgetItem(f"{icon}  {index:>3}. {info.name}   —   {info.summary_line()}")
            item.setToolTip(f"{info.path}\n\nDiagnosis: {issues}")
            self.queue_preview.addItem(item)

        self.start_button.setEnabled(bool(usable) and self.environment.ready)
        if not self.environment.ready:
            self.destination_label.setText(
                "Conversion is disabled: " + self.environment.status_line()
            )
        self.refresh_destination()
        fade_in(self.queue_panel, 420)

    @pyqtSlot(str)
    def on_scan_failed(self, message: str) -> None:
        self._stop_scan_thread()
        self.scan_bar.setVisible(False)
        self.queue_headline.setText("Nothing to convert")
        self.queue_detail.setText(message)
        self.start_button.setEnabled(False)

    # ------------------------------------------------------------------
    def emit_start(self) -> None:
        usable = [info for info in self.infos if info.ok]
        if not usable:
            return
        settings = self.current_settings()
        if settings.export_mode is ExportMode.REPLACE:
            answer = QMessageBox.warning(
                self,
                "Confirm in-place replacement",
                f"{len(usable)} original file(s) will be REPLACED after each encode is "
                f"verified with ffprobe.\n\n"
                + ("Originals are sent to the Recycle Bin first.\n\n"
                   if settings.use_recycle_bin else
                   "Originals will be deleted permanently.\n\n")
                + "Do you want to continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.startRequested.emit(usable, settings, self.current_planner())
# ==========================================================================
#  SCREEN 3 — LIVE ANIMATED BATCH PROGRESS
# ==========================================================================
class ProgressScreen(QWidget):
    cancelRequested = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.queue: List[MediaInfo] = []
        self.total_files = 0
        self.completed = 0
        self.started_at = 0.0
        self.bytes_in = 0
        self.bytes_out = 0
        self._items: Dict[int, QListWidgetItem] = {}
        self._finished = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(46, 26, 46, 22)
        layout.setSpacing(16)

        # ---------------- header ----------------
        header = QHBoxLayout()
        self.heading = GradientTitle("Encoding…", size=26)
        self.heading.setMaximumHeight(46)
        self.cancel_button = QPushButton("Stop Batch")
        self.cancel_button.setObjectName("danger")
        self.cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_button.clicked.connect(self._request_cancel)
        header.addWidget(self.heading, 1)
        header.addWidget(self.cancel_button, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self.recipe_label = QLabel("")
        self.recipe_label.setWordWrap(True)
        self.recipe_label.setStyleSheet(f"color:{THEME['text_faint']}; font-size:12px;")
        layout.addWidget(self.recipe_label)

        # ---------------- overall progress ----------------
        overall_panel = GlassPanel(radius=16)
        overall_layout = QVBoxLayout(overall_panel)
        overall_layout.setContentsMargins(20, 16, 20, 18)
        overall_layout.setSpacing(10)

        overall_head = QHBoxLayout()
        overall_caption = QLabel("BATCH PROGRESS")
        caption_font = QFont("Segoe UI", 8, QFont.Weight.Bold)
        caption_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.8)
        overall_caption.setFont(caption_font)
        overall_caption.setStyleSheet(f"color:{THEME['text_faint']};")
        self.counter_label = QLabel("File 0 / 0")
        self.counter_label.setStyleSheet(f"color:{THEME['text_dim']}; font-size:12px;")
        overall_head.addWidget(overall_caption)
        overall_head.addStretch(1)
        overall_head.addWidget(self.counter_label)
        overall_layout.addLayout(overall_head)

        self.overall_bar = NeonProgressBar(height=28)
        overall_layout.addWidget(self.overall_bar)

        self.current_file_label = QLabel("Preparing queue…")
        self.current_file_label.setFont(QFont("Segoe UI", 12, QFont.Weight.DemiBold))
        self.current_file_label.setWordWrap(True)
        overall_layout.addWidget(self.current_file_label)

        self.file_bar = NeonProgressBar(height=18)
        overall_layout.addWidget(self.file_bar)
        layout.addWidget(overall_panel)

        # ---------------- telemetry tiles ----------------
        tiles = QHBoxLayout()
        tiles.setSpacing(12)
        self.tile_fps = StatTile("Live FPS", "—", THEME["accent_2"])
        self.tile_speed = StatTile("Speed", "—", THEME["accent"])
        self.tile_file_eta = StatTile("File ETA", "--:--:--", THEME["accent_3"])
        self.tile_batch_eta = StatTile("Batch ETA", "--:--:--", THEME["warning"])
        self.tile_elapsed = StatTile("Elapsed", "00:00:00")
        self.tile_saved = StatTile("Space Saved", "0 B", THEME["success"])
        for tile in (
            self.tile_fps, self.tile_speed, self.tile_file_eta,
            self.tile_batch_eta, self.tile_elapsed, self.tile_saved,
        ):
            tiles.addWidget(tile)
        layout.addLayout(tiles)

        # ---------------- queue + log ----------------
        lower = QHBoxLayout()
        lower.setSpacing(16)

        queue_panel = GlassPanel(radius=16)
        queue_layout = QVBoxLayout(queue_panel)
        queue_layout.setContentsMargins(16, 14, 16, 14)
        queue_layout.setSpacing(8)
        queue_caption = QLabel("QUEUE")
        queue_caption.setFont(caption_font)
        queue_caption.setStyleSheet(f"color:{THEME['text_faint']};")
        self.queue_list = QListWidget()
        queue_layout.addWidget(queue_caption)
        queue_layout.addWidget(self.queue_list, 1)
        lower.addWidget(queue_panel, 3)

        log_panel = GlassPanel(radius=16)
        log_layout = QVBoxLayout(log_panel)
        log_layout.setContentsMargins(16, 14, 16, 14)
        log_layout.setSpacing(8)
        log_caption = QLabel("ENGINE LOG")
        log_caption.setFont(caption_font)
        log_caption.setStyleSheet(f"color:{THEME['text_faint']};")
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(800)
        log_layout.addWidget(log_caption)
        log_layout.addWidget(self.log_view, 1)
        lower.addWidget(log_panel, 2)

        layout.addLayout(lower, 1)

        self._clock = QTimer(self)
        self._clock.timeout.connect(self._tick_clock)

    # ------------------------------------------------------------------
    def prepare(self, queue: List[MediaInfo], settings: ConversionSettings,
                planner: OutputPlanner) -> None:
        self.queue = list(queue)
        self.total_files = len(queue)
        self.completed = 0
        self.bytes_in = 0
        self.bytes_out = 0
        self._finished = False
        self._items.clear()

        self.heading.setText("Encoding…")
        self.recipe_label.setText(
            settings.describe() + "     |     " + planner.describe_destination()
        )
        self.cancel_button.setEnabled(True)
        self.cancel_button.setText("Stop Batch")
        self.overall_bar.reset()
        self.file_bar.reset()
        self.counter_label.setText(f"File 0 / {self.total_files}")
        self.current_file_label.setText("Starting engine…")
        self.log_view.clear()
        self.queue_list.clear()

        for index, info in enumerate(self.queue):
            item = QListWidgetItem(f"⏳  {index + 1:>3}. {info.name}   —   queued")
            item.setToolTip(str(info.path))
            self.queue_list.addItem(item)
            self._items[index] = item

        for tile, value in (
            (self.tile_fps, "—"), (self.tile_speed, "—"),
            (self.tile_file_eta, "--:--:--"), (self.tile_batch_eta, "--:--:--"),
            (self.tile_elapsed, "00:00:00"), (self.tile_saved, "0 B"),
        ):
            tile.set_value(value)

        self.started_at = time.time()
        self._clock.start(1000)
        fade_in(self, 380)

    # ------------------------------------------------------------------
    def _tick_clock(self) -> None:
        if self._finished:
            return
        self.tile_elapsed.set_value(human_time(time.time() - self.started_at))

    def _request_cancel(self) -> None:
        if self._finished:
            return
        answer = QMessageBox.question(
            self, "Stop batch?",
            "Stop after the current frame?\n\nThe file being encoded right now will be "
            "discarded (its temp file is deleted) and no original is ever removed unless "
            "its replacement was already verified.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.cancel_button.setEnabled(False)
            self.cancel_button.setText("Stopping…")
            self.cancelRequested.emit()

    # ------------------------------------------------------------------
    @pyqtSlot(int, object)
    def on_file_started(self, index: int, info: object) -> None:
        media = info if isinstance(info, MediaInfo) else None
        name = media.name if media else str(info)
        self.counter_label.setText(f"File {index + 1} / {self.total_files}")
        self.current_file_label.setText(f"▶  {name}")
        self.file_bar.reset()
        item = self._items.get(index)
        if item:
            item.setText(f"🎬  {index + 1:>3}. {name}   —   encoding…")
            self.queue_list.scrollToItem(item)
            self.queue_list.setCurrentItem(item)

    @pyqtSlot(object)
    def on_progress(self, snapshot: object) -> None:
        if not isinstance(snapshot, ProgressSnapshot):
            return
        self.overall_bar.animate_to(
            snapshot.overall_percent, f"{snapshot.overall_percent:.1f}%  overall"
        )
        self.file_bar.animate_to(
            snapshot.file_percent,
            f"{snapshot.file_percent:.1f}%   "
            f"{human_time(snapshot.out_time)} / {human_time(snapshot.duration)}",
        )
        self.tile_fps.set_value(snapshot.fps_text)
        self.tile_speed.set_value(snapshot.speed_text)
        self.tile_file_eta.set_value(snapshot.file_eta_text)
        self.tile_batch_eta.set_value(snapshot.overall_eta_text)
        self.counter_label.setText(
            f"File {snapshot.file_index + 1} / {snapshot.total_files}"
        )

    @pyqtSlot(int, object)
    def on_file_finished(self, index: int, result: object) -> None:
        if not isinstance(result, FileResult):
            return
        self.completed += 1
        icon = {
            Status.SUCCESS: "✅", Status.FAILED: "❌",
            Status.SKIPPED: "⏭", Status.CANCELLED: "⏹",
        }.get(result.status, "•")
        item = self._items.get(index)
        if item:
            item.setText(
                f"{icon}  {index + 1:>3}. {result.source.name}   —   {result.summary()}"
            )
        if result.status is Status.SUCCESS:
            self.bytes_in += result.source_size
            self.bytes_out += result.output_size
            self.tile_saved.set_value(human_size(max(0, self.bytes_in - self.bytes_out)))

    @pyqtSlot(str)
    def append_log(self, message: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"[{stamp}] {message}")

    def mark_finished(self) -> None:
        self._finished = True
        self._clock.stop()
        self.heading.setText("Batch complete")
        self.cancel_button.setEnabled(False)
        self.cancel_button.setText("Finished")
        self.overall_bar.animate_to(100.0, "100%  overall")


# ==========================================================================
#  SCREEN 4 — SUMMARY
# ==========================================================================
class SummaryScreen(QWidget):
    newBatchRequested = pyqtSignal()
    homeRequested = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._output_path: Optional[Path] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(46, 26, 46, 22)
        layout.setSpacing(16)

        self.heading = GradientTitle("Batch Report", size=28)
        self.heading.setMaximumHeight(50)
        layout.addWidget(self.heading)

        self.subheading = QLabel("")
        self.subheading.setStyleSheet(f"color:{THEME['text_dim']}; font-size:13px;")
        self.subheading.setWordWrap(True)
        layout.addWidget(self.subheading)

        tiles = QHBoxLayout()
        tiles.setSpacing(12)
        self.tile_done = StatTile("Converted", "0", THEME["success"])
        self.tile_failed = StatTile("Failed", "0", THEME["danger"])
        self.tile_skipped = StatTile("Skipped", "0", THEME["warning"])
        self.tile_before = StatTile("Original Size", "0 B")
        self.tile_after = StatTile("New Size", "0 B", THEME["accent_2"])
        self.tile_saved = StatTile("Space Saved", "0 B", THEME["success"])
        self.tile_time = StatTile("Total Time", "00:00:00", THEME["accent"])
        for tile in (
            self.tile_done, self.tile_failed, self.tile_skipped, self.tile_before,
            self.tile_after, self.tile_saved, self.tile_time,
        ):
            tiles.addWidget(tile)
        layout.addLayout(tiles)

        table_panel = GlassPanel(radius=16)
        table_layout = QVBoxLayout(table_panel)
        table_layout.setContentsMargins(16, 14, 16, 14)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["File", "Status", "Original", "Converted", "Saved", "Time"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, 6):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        table_layout.addWidget(self.table)
        layout.addWidget(table_panel, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(14)
        self.open_button = QPushButton("Open Output Folder")
        self.open_button.setObjectName("ghost")
        self.open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_button.clicked.connect(self._open_output)
        self.log_button = QPushButton("Open Log Folder")
        self.log_button.setObjectName("ghost")
        self.log_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.log_button.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(config.LOG_DIR)))
        )
        self.home_button = QPushButton("Home")
        self.home_button.setObjectName("ghost")
        self.home_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.home_button.clicked.connect(self.homeRequested.emit)
        self.again_button = QPushButton("New Batch  ▶")
        self.again_button.setObjectName("primary")
        self.again_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.again_button.clicked.connect(self.newBatchRequested.emit)

        buttons.addWidget(self.open_button)
        buttons.addWidget(self.log_button)
        buttons.addStretch(1)
        buttons.addWidget(self.home_button)
        buttons.addWidget(self.again_button)
        layout.addLayout(buttons)

    # ------------------------------------------------------------------
    def show_results(self, results: List[FileResult], totals: dict,
                     planner: OutputPlanner) -> None:
        successes = int(totals.get("success", 0))
        failures = int(totals.get("failed", 0))
        skipped = int(totals.get("skipped", 0))
        cancelled = int(totals.get("cancelled", 0))

        self.heading.setText(
            "Batch Complete" if failures == 0 and cancelled == 0 else "Batch Finished"
        )
        self.subheading.setText(
            f"{successes} converted · {failures} failed · {skipped} skipped · "
            f"{cancelled} cancelled     |     Destination: "
            f"{planner.describe_destination()}"
        )

        self.tile_done.set_value(str(successes))
        self.tile_failed.set_value(str(failures))
        self.tile_skipped.set_value(str(skipped + cancelled))
        self.tile_before.set_value(human_size(totals.get("source_bytes", 0)))
        self.tile_after.set_value(human_size(totals.get("output_bytes", 0)))
        self.tile_saved.set_value(human_size(totals.get("saved_bytes", 0)))
        self.tile_time.set_value(human_time(totals.get("elapsed", 0)))

        colors = {
            Status.SUCCESS: THEME["success"], Status.FAILED: THEME["danger"],
            Status.SKIPPED: THEME["warning"], Status.CANCELLED: THEME["text_faint"],
        }
        self.table.setRowCount(0)
        for result in results:
            row = self.table.rowCount()
            self.table.insertRow(row)
            name_item = QTableWidgetItem(result.source.name)
            name_item.setToolTip(
                f"{result.source}\n→ {result.output}\n\n{result.message}"
            )
            status_item = QTableWidgetItem(result.status.value)
            status_item.setForeground(QColor(colors.get(result.status, THEME["text"])))
            cells = [
                name_item,
                status_item,
                QTableWidgetItem(human_size(result.source_size)),
                QTableWidgetItem(human_size(result.output_size) if result.output_size else "—"),
                QTableWidgetItem(human_size(result.saved_bytes) if result.saved_bytes else "—"),
                QTableWidgetItem(human_time(result.elapsed)),
            ]
            for column, cell in enumerate(cells):
                self.table.setItem(row, column, cell)

        if planner.settings.export_mode is ExportMode.NEW_FOLDER and planner.output_root:
            self._output_path = planner.output_root
            self.open_button.setEnabled(True)
        else:
            first_ok = next((r for r in results if r.status is Status.SUCCESS and r.output), None)
            self._output_path = first_ok.output.parent if first_ok and first_ok.output else None
            self.open_button.setEnabled(self._output_path is not None)

        fade_in(self, 420)

    def _open_output(self) -> None:
        if self._output_path and Path(self._output_path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._output_path)))


# ==========================================================================
#  MAIN WINDOW
# ==========================================================================
class MainWindow(QWidget):
    def __init__(self, environment: EnvironmentReport) -> None:
        super().__init__()
        self.environment = environment
        self.setWindowTitle(f"{config.APP_NAME} — {config.BRAND_TEXT}")
        self.setMinimumSize(config.WINDOW_MIN_WIDTH, config.WINDOW_MIN_HEIGHT)
        self.resize(config.WINDOW_DEFAULT_WIDTH, config.WINDOW_DEFAULT_HEIGHT)

        self._thread: Optional[QThread] = None
        self._worker: Optional[ConvertWorker] = None
        self._planner: Optional[OutputPlanner] = None
        self._running = False

        shell = QVBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        self.background = AuroraBackground(self)
        shell.addWidget(self.background, 1)

        background_layout = QVBoxLayout(self.background)
        background_layout.setContentsMargins(0, 0, 0, 0)
        background_layout.setSpacing(0)

        self.stack = QStackedWidget()
        background_layout.addWidget(self.stack, 1)

        # The requested branding, permanently pinned under every screen.
        self.footer = BrandFooter()
        background_layout.addWidget(self.footer, 0)

        self.landing = LandingScreen(environment)
        self.setup = SetupScreen(environment)
        self.progress = ProgressScreen()
        self.summary = SummaryScreen()
        for screen in (self.landing, self.setup, self.progress, self.summary):
            self.stack.addWidget(screen)

        self.landing.launchRequested.connect(lambda: self.goto(self.setup))
        self.setup.backRequested.connect(lambda: self.goto(self.landing))
        self.setup.startRequested.connect(self.start_conversion)
        self.progress.cancelRequested.connect(self.cancel_conversion)
        self.summary.newBatchRequested.connect(lambda: self.goto(self.setup))
        self.summary.homeRequested.connect(lambda: self.goto(self.landing))

        self.stack.setCurrentWidget(self.landing)

    # ------------------------------------------------------------------
    def goto(self, screen: QWidget) -> None:
        self.stack.setCurrentWidget(screen)
        fade_in(screen, 360)

    # ------------------------------------------------------------------
    @pyqtSlot(list, object, object)
    def start_conversion(self, infos: list, settings: object, planner: object) -> None:
        if self._running:
            return
        queue = [info for info in infos if isinstance(info, MediaInfo)]
        if not queue or not isinstance(settings, ConversionSettings) \
                or not isinstance(planner, OutputPlanner):
            return

        self._planner = planner
        self.progress.prepare(queue, settings, planner)
        self.goto(self.progress)

        self._thread = QThread(self)
        self._worker = ConvertWorker(queue, settings, planner)
        self._worker.moveToThread(self._thread)

        self._thread.started.connect(self._worker.run)
        self._worker.fileStarted.connect(self.progress.on_file_started)
        self._worker.progressed.connect(self.progress.on_progress)
        self._worker.fileFinished.connect(self.progress.on_file_finished)
        self._worker.logged.connect(self.progress.append_log)
        self._worker.finished.connect(self.on_batch_finished)

        self._running = True
        self._thread.start()

    # ------------------------------------------------------------------
    def cancel_conversion(self) -> None:
        if self._worker:
            self._worker.cancel()

    # ------------------------------------------------------------------
    @pyqtSlot(list, dict)
    def on_batch_finished(self, results: list, totals: dict) -> None:
        self._running = False
        self.progress.mark_finished()

        if self._thread:
            self._thread.quit()
            self._thread.wait(8000)
            self._thread.deleteLater()
        self._thread = None
        self._worker = None

        clean = [r for r in results if isinstance(r, FileResult)]
        if self._planner:
            self.summary.show_results(clean, totals, self._planner)
            self.goto(self.summary)

    # ------------------------------------------------------------------
    def closeEvent(self, event) -> None:  # noqa: N802
        if self._running:
            answer = QMessageBox.question(
                self, "Conversion in progress",
                "A batch is still encoding. Stop it and quit?\n\n"
                "The in-flight temp file will be deleted; no original is lost.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.cancel_conversion()
            if self._thread:
                self._thread.quit()
                self._thread.wait(10000)
        event.accept()


# ==========================================================================
#  ENTRY POINT FOR THE GUI
# ==========================================================================
def run_gui(argv: Optional[List[str]] = None) -> int:
    argv = list(argv if argv is not None else sys.argv)
    app = QApplication(argv)
    app.setApplicationName(config.APP_NAME)
    app.setApplicationVersion(config.APP_VERSION)
    app.setOrganizationName("Yuva")
    app.setStyleSheet(build_stylesheet())

    base_font = QFont("Segoe UI", 10)
    app.setFont(base_font)

    environment = check_environment()
    window = MainWindow(environment)
    window.show()

    if not environment.ffmpeg_ok:
        QMessageBox.critical(
            window, "FFmpeg not found",
            config.INSTALL_HINT,
        )
    elif not environment.nvenc_ok:
        QMessageBox.warning(
            window, "NVENC unavailable",
            "No NVENC encoder was detected in this FFmpeg build.\n\n"
            + "\n".join(environment.problems or ["Install an NVENC-enabled FFmpeg build."]),
        )

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run_gui())
