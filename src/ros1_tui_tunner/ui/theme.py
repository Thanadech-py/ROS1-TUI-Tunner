"""Dark theme QSS and crisp SVG icon helpers for the PyQt5 parameter tuner."""

from PyQt5.QtCore import QByteArray, Qt
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

try:
    from PyQt5.QtSvg import QSvgRenderer
except ImportError:  # pragma: no cover - optional fallback when QtSvg is absent
    QSvgRenderer = None  # type: ignore


BG_WINDOW = "#0F172A"
BG_SURFACE = "#1E293B"
BORDER_SUBTLE = "#334155"
BG_INPUT = "#0B1220"
ACCENT_PRIMARY = "#3B82F6"
ACCENT_HOVER = "#2563EB"
TEXT_PRIMARY = "#F1F5F9"
TEXT_SECONDARY = "#CBD5E1"
STATUS_LIVE = "#22C55E"
STATUS_MODIFIED = "#F59E0B"
STATUS_ERROR = "#EF4444"

UI_FONT_FAMILY = '"Fira Sans", "Ubuntu", "DejaVu Sans", sans-serif'
MONO_FONT_FAMILY = '"Fira Code", "JetBrains Mono", "DejaVu Sans Mono", monospace'

ICON_RESET_SVG = (
    '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/>'
    '<path d="M3 3v5h5"/>'
)

ICON_REFRESH_SVG = (
    '<path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/>'
    '<path d="M3 3v5h5"/>'
    '<path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/>'
    '<path d="M16 16h5v5"/>'
)

ICON_FOLDER_SVG = (
    '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9'
    'A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>'
)

ICON_SAVE_SVG = (
    '<path d="M15.2 3a2 2 0 0 1 1.4.6l3.8 3.8a2 2 0 0 1 .6 1.4V19a2 2 0 0 1-2 2H5'
    'a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/>'
    '<path d="M17 21v-7a1 1 0 0 0-1-1H8a1 1 0 0 0-1 1v7"/>'
    '<path d="M7 3v4a1 1 0 0 0 1 1h7"/>'
)


def make_svg_icon(svg_body: str, color: str = TEXT_PRIMARY, size: int = 16) -> QIcon:
    """Render an inline Lucide-style SVG icon into a QIcon with QPainter fallback."""
    if svg_body.lstrip().startswith("<svg"):
        svg_doc = svg_body.replace("currentColor", color)
    else:
        svg_doc = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
            'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
            'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
        ).format(color=color, body=svg_body)

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)

    if QSvgRenderer is not None:
        renderer = QSvgRenderer(QByteArray(svg_doc.encode("utf-8")))
        if renderer.isValid():
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.Antialiasing, True)
            renderer.render(painter)
            painter.end()
            return QIcon(pixmap)

    # Geometric vector fallback when PyQt5.QtSvg is unavailable.
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color))
    pen.setWidthF(max(1.5, size / 10.0))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    margin = max(2, int(round(size * 0.2)))
    span = size - 2 * margin
    painter.drawArc(margin, margin, span, span, 45 * 16, 270 * 16)
    painter.drawLine(margin, margin + span // 3, margin, margin)
    painter.drawLine(margin, margin, margin + span // 3, margin)
    painter.end()
    return QIcon(pixmap)


DARK_THEME_QSS = """
QMainWindow, QDialog, QWidget {{
    background-color: {bg_window};
    color: {text_primary};
    font-family: {ui_font};
    font-size: 13px;
}}

QScrollArea, QSplitter::handle {{
    background-color: {bg_window};
    border: none;
}}

QListWidget, QFrame#SidebarPanel, QFrame#ToolbarPanel {{
    background-color: {bg_surface};
    color: {text_primary};
    border: 1px solid {border_subtle};
    border-radius: 6px;
}}

QListWidget {{
    background-color: {bg_input};
    padding: 4px;
}}

QListWidget::item {{
    padding: 6px 8px;
    border-radius: 4px;
    color: {text_primary};
}}

QListWidget::item:selected {{
    background-color: {accent_primary};
    color: {text_primary};
}}

QListWidget::item:hover:!selected {{
    background-color: {bg_surface};
}}

QFrame#ParamCard {{
    background-color: {bg_surface};
    border: 1px solid {border_subtle};
    border-radius: 8px;
}}

QFrame#ParamCard[dirty="true"] {{
    border: 1px solid {status_modified};
}}

QLabel {{
    background-color: transparent;
    color: {text_primary};
}}

QLabel#ParamName {{
    font-family: {mono_font};
    font-size: 13px;
    font-weight: bold;
    color: {text_primary};
}}

QLabel#DescriptionLabel {{
    color: {text_secondary};
    font-size: 12px;
}}

QLabel#BoundsCaption {{
    color: {text_secondary};
    font-size: 11px;
    font-weight: bold;
}}

QLabel#TypeTag {{
    background-color: {bg_input};
    color: {text_secondary};
    border: 1px solid {border_subtle};
    border-radius: 4px;
    padding: 2px 6px;
    font-family: {mono_font};
    font-size: 11px;
}}

QLabel#ModifiedBadge {{
    background-color: rgba(245, 158, 11, 0.16);
    color: {status_modified};
    border: 1px solid {status_modified};
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: bold;
}}

QLabel#ReadonlyLabel {{
    background-color: {bg_input};
    color: {text_secondary};
    border: 1px solid {border_subtle};
    border-radius: 4px;
    padding: 4px 8px;
    min-height: 28px;
    font-family: {mono_font};
}}

QLabel#StatusPill[state="live"] {{
    background-color: rgba(34, 197, 94, 0.16);
    color: {status_live};
    border: 1px solid {status_live};
    border-radius: 9px;
    padding: 2px 8px;
    font-weight: bold;
}}

QLabel#StatusPill[state="error"] {{
    background-color: rgba(239, 68, 68, 0.16);
    color: {status_error};
    border: 1px solid {status_error};
    border-radius: 9px;
    padding: 2px 8px;
    font-weight: bold;
}}

QLabel#StatusPill[state="idle"] {{
    background-color: rgba(148, 163, 184, 0.16);
    color: {text_secondary};
    border: 1px solid {border_subtle};
    border-radius: 9px;
    padding: 2px 8px;
    font-weight: bold;
}}

QLabel#SectionTitle {{
    color: {text_secondary};
    font-size: 11px;
    font-weight: bold;
}}

QLabel#PathLabel {{
    background-color: {bg_input};
    color: {text_secondary};
    border: 1px solid {border_subtle};
    border-radius: 4px;
    padding: 4px 8px;
    font-family: {mono_font};
    font-size: 11px;
}}

QLabel#StatusMessage {{
    color: {text_secondary};
    font-size: 12px;
}}

QLabel#EmptyState {{
    color: {text_secondary};
    font-size: 13px;
    padding: 24px;
}}

QFrame#GroupSection {{
    background-color: transparent;
    border: none;
}}

QToolButton#GroupHeader {{
    background-color: {bg_surface};
    color: {text_primary};
    border: 1px solid {border_subtle};
    border-radius: 6px;
    padding: 6px 10px;
    min-height: 28px;
    font-weight: bold;
    text-align: left;
}}

QToolButton#GroupHeader:hover {{
    border-color: {accent_primary};
}}

QLineEdit, QSpinBox, QDoubleSpinBox {{
    background-color: {bg_input};
    color: {text_primary};
    border: 1px solid {border_subtle};
    border-radius: 4px;
    padding: 4px 8px;
    min-height: 28px;
    selection-background-color: {accent_primary};
}}

QLineEdit#BoundsEdit, QSpinBox, QDoubleSpinBox {{
    font-family: {mono_font};
}}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 2px solid {accent_primary};
}}

QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
    background-color: {bg_window};
    color: {text_secondary};
}}

QPushButton {{
    background-color: {bg_surface};
    color: {text_primary};
    border: 1px solid {border_subtle};
    border-radius: 6px;
    padding: 4px 10px;
    min-height: 28px;
    font-weight: 600;
}}

QPushButton:hover {{
    background-color: {accent_hover};
    border-color: {accent_primary};
}}

QPushButton:focus {{
    border: 2px solid {accent_primary};
}}

QPushButton:disabled {{
    background-color: {bg_window};
    color: #64748B;
    border-color: {bg_surface};
}}

QPushButton#PrimaryButton {{
    background-color: {accent_primary};
    border: 1px solid {accent_primary};
    color: {text_primary};
}}

QPushButton#PrimaryButton:hover {{
    background-color: {accent_hover};
}}

QSlider {{
    min-height: 28px;
    padding: 2px 4px;
}}

QSlider:focus {{
    border: 2px solid {accent_primary};
    border-radius: 4px;
}}

QSlider::groove:horizontal {{
    height: 6px;
    background-color: {bg_input};
    border: 1px solid {border_subtle};
    border-radius: 3px;
}}

QSlider::sub-page:horizontal {{
    background-color: {accent_primary};
    border-radius: 3px;
}}

QSlider::handle:horizontal {{
    width: 16px;
    height: 16px;
    margin: -6px 0;
    background-color: {text_primary};
    border: 2px solid {accent_primary};
    border-radius: 8px;
}}

QSlider::handle:horizontal:hover {{
    background-color: #FFFFFF;
    border: 2px solid {accent_hover};
}}

QSlider::handle:horizontal:focus {{
    background-color: {accent_primary};
    border: 2px solid {text_primary};
}}

QCheckBox {{
    spacing: 8px;
    min-height: 28px;
    color: {text_primary};
    padding: 2px 4px;
}}

QCheckBox:focus {{
    border: 2px solid {accent_primary};
    border-radius: 4px;
}}

QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border-radius: 4px;
    border: 1px solid {border_subtle};
    background-color: {bg_input};
}}

QCheckBox::indicator:hover {{
    border: 1px solid {accent_primary};
}}

QCheckBox::indicator:checked {{
    background-color: {accent_primary};
    border: 2px solid {text_primary};
}}

QToolButton {{
    background-color: transparent;
    color: {text_primary};
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 4px 8px;
    min-height: 28px;
    font-weight: bold;
}}

QToolButton:hover {{
    background-color: {bg_surface};
    border-color: {border_subtle};
}}

QToolButton:focus {{
    border: 2px solid {accent_primary};
}}

QToolTip {{
    background-color: {bg_input};
    color: {text_primary};
    border: 1px solid {border_subtle};
    padding: 4px 8px;
}}
""".format(
    bg_window=BG_WINDOW,
    bg_surface=BG_SURFACE,
    border_subtle=BORDER_SUBTLE,
    bg_input=BG_INPUT,
    accent_primary=ACCENT_PRIMARY,
    accent_hover=ACCENT_HOVER,
    text_primary=TEXT_PRIMARY,
    text_secondary=TEXT_SECONDARY,
    status_live=STATUS_LIVE,
    status_modified=STATUS_MODIFIED,
    status_error=STATUS_ERROR,
    ui_font=UI_FONT_FAMILY,
    mono_font=MONO_FONT_FAMILY,
)
