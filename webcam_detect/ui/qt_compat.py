"""Qt compatibility guard - allows UI modules to import even when Qt system libs missing."""
from __future__ import annotations

QT_AVAILABLE = False
QT_ERROR = None

_ALL_SYMBOLS = [
    "Qt", "QPointF", "QRectF", "Signal", "QThread", "QMimeData", "QDrag", "QTimer", "QUrl",
    "QImage", "QPixmap", "QColor", "QPainter", "QPainterPath", "QPen", "QBrush", "QFont", "QKeySequence", "QShortcut", "QDesktopServices",
    "QApplication", "QCheckBox", "QFrame", "QHBoxLayout", "QLabel", "QMainWindow", "QPushButton", "QSizePolicy",
    "QTabWidget", "QVBoxLayout", "QWidget", "QGraphicsEllipseItem", "QGraphicsItem", "QGraphicsPathItem",
    "QGraphicsRectItem", "QGraphicsScene", "QGraphicsTextItem", "QGraphicsView", "QMenu", "QDialog", "QLineEdit",
    "QComboBox", "QDialogButtonBox", "QTextEdit", "QListWidget", "QListWidgetItem", "QFileDialog", "QMessageBox",
    "QToolButton", "QFormLayout", "QInputDialog", "QSplitter", "QDoubleSpinBox", "QSpinBox",
]

try:
    from PySide6.QtCore import Qt, QPointF, QRectF, Signal, QThread, QMimeData, QTimer, QUrl
    from PySide6.QtGui import QImage, QPixmap, QColor, QPainter, QPainterPath, QPen, QBrush, QFont, QKeySequence, QShortcut, QDrag, QDesktopServices
    from PySide6.QtWidgets import (
        QApplication,
        QCheckBox,
        QFrame,
        QHBoxLayout,
        QLabel,
        QMainWindow,
        QPushButton,
        QSizePolicy,
        QTabWidget,
        QVBoxLayout,
        QWidget,
        QGraphicsEllipseItem,
        QGraphicsItem,
        QGraphicsPathItem,
        QGraphicsRectItem,
        QGraphicsScene,
        QGraphicsTextItem,
        QGraphicsView,
        QMenu,
        QDialog,
        QLineEdit,
        QComboBox,
        QDialogButtonBox,
        QTextEdit,
        QListWidget,
        QListWidgetItem,
        QFileDialog,
        QMessageBox,
        QToolButton,
        QFormLayout,
        QInputDialog,
        QSplitter,
        QDoubleSpinBox,
        QSpinBox,
    )
    QT_AVAILABLE = True
except Exception as e:
    QT_ERROR = e

    class _Dummy:
        """No-op dummy that allows module-level constants but raises only when actually trying to use GUI."""
        def __init__(self, *a, **kw):
            # Do not raise on init - allow COL dict etc
            self._args = a
            self._kw = kw

        def __getattr__(self, name):
            # Return self for chained calls, or dummy function
            def _dummy_func(*a, **kw):
                return _Dummy()
            # For attributes that are used as values, return dummy
            return _dummy_func

        def __call__(self, *a, **kw):
            return _Dummy()

        def __iter__(self):
            return iter([])

        def __bool__(self):
            return False

        def __str__(self):
            return f"<QtDummy unavailable: {QT_ERROR}>"

        def __repr__(self):
            return str(self)

    # Special handling for Signal and QThread which need to work for import
    class _DummySignal:
        def __init__(self, *a, **kw):
            pass
        def connect(self, *a, **kw):
            pass
        def emit(self, *a, **kw):
            pass

    class _DummyThread:
        def __init__(self, *a, **kw):
            pass
        def start(self, *a, **kw):
            pass
        def wait(self, *a, **kw):
            pass

    # Assign dummies
    # For Qt flags, we need some constants, so we create a dummy Qt with attributes
    class _DummyQt:
        AlignCenter = 0
        AlignLeft = 0
        AlignTop = 0
        AlignRight = 0
        KeepAspectRatio = 0
        SmoothTransformation = 0
        CopyAction = 0
        CrossCursor = 0
        MiddleButton = 0
        LeftButton = 0
        AltModifier = 0
        Horizontal = 0
        UserRole = 0
        TextSelectableByMouse = 0

        def __getattr__(self, name):
            return 0

    Qt = _DummyQt()
    Signal = _DummySignal
    QThread = _DummyThread

    for _sym in _ALL_SYMBOLS:
        if _sym in ("Qt", "Signal", "QThread"):
            continue
        globals()[_sym] = _Dummy

    # Try to salvage some core that might work without xcb
    try:
        from PySide6.QtCore import Signal as _RealSignal, QThread as _RealQThread, QTimer as _RealQTimer
        Signal = _RealSignal
        QThread = _RealQThread
        QTimer = _RealQTimer
    except Exception:
        pass
