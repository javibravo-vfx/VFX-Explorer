"""Keep Settings within the parent window's monitor, in Qt logical coordinates."""
from PySide6.QtCore import Qt, QRect
from PySide6.QtWidgets import QFrame, QScrollArea


def clamp_frame(frame, available, center):
    """Center a frame then clamp it to the screen's available (taskbar-free) area."""
    w, h = frame.width(), frame.height()
    x = max(available.left(), min(center.x() - w // 2, available.right() - w + 1))
    y = max(available.top(), min(center.y() - h // 2, available.bottom() - h + 1))
    return QRect(x, y, w, h)


def _scroll_pages(tabs):
    """Only on constrained screens: preserve tab contents, order and selection."""
    index = tabs.currentIndex()
    for i in range(tabs.count()):
        page = tabs.widget(i)
        if isinstance(page, QScrollArea):
            continue
        title, icon, tooltip = tabs.tabText(i), tabs.tabIcon(i), tabs.tabToolTip(i)
        tabs.removeTab(i)
        area = QScrollArea()
        area.setFrameShape(QFrame.NoFrame)
        area.setWidgetResizable(True)
        area.setWidget(page)
        tabs.insertTab(i, area, icon, title)
        tabs.setTabToolTip(i, tooltip)
    tabs.setCurrentIndex(index)


def fit_dialog_to_parent_screen(dialog, tabs, available=None):
    parent = dialog.parentWidget()
    owner = parent.window() if parent else None
    screen = owner.screen() if owner else dialog.screen()
    if available is None:
        if screen is None:
            return
        available = screen.availableGeometry()
    center = owner.frameGeometry().center() if owner else available.center()
    # Leave room for native frame and title bar; use actual frame margins once realised.
    frame = dialog.frameGeometry()
    content = dialog.geometry()
    horizontal = max(16, frame.width() - content.width())
    vertical = max(48, frame.height() - content.height())
    max_w, max_h = max(1, available.width() - horizontal), max(1, available.height() - vertical)
    if dialog.layout():
        dialog.layout().activate()
    hint = dialog.sizeHint().expandedTo(dialog.size())
    if dialog.minimumWidth() > max_w:
        dialog.setMinimumWidth(max_w)
    if dialog.minimumSizeHint().width() > max_w or dialog.minimumSizeHint().height() > max_h:
        _scroll_pages(tabs)
        dialog.layout().invalidate()
        dialog.layout().activate()
    dialog.resize(min(hint.width(), max_w), min(hint.height(), max_h))
    target = clamp_frame(dialog.frameGeometry(), available, center)
    # QWidget.move() uses the top-level frame position.
    dialog.move(target.topLeft())
