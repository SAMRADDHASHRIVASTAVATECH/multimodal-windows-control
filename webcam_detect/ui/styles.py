QSS = """
QWidget {
    background: #101218;
    color: #e8eaed;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}
QMainWindow { background: #101218; }
QLabel#title {
    font-size: 18px;
    font-weight: 600;
    color: #ffffff;
    letter-spacing: 0.4px;
}
QLabel#subtitle {
    color: #8b93a7;
    font-size: 12px;
}
QLabel#section {
    font-size: 11px;
    font-weight: 700;
    color: #7dd3c0;
    letter-spacing: 1.4px;
    padding-top: 10px;
    padding-bottom: 4px;
}
QLabel#preview {
    background: #07080c;
    border: 1px solid #1e2430;
    border-radius: 12px;
}
QFrame#panel {
    background: #161a22;
    border: 1px solid #232a38;
    border-radius: 14px;
}
QFrame#row {
    background: transparent;
    border: none;
}
QCheckBox {
    spacing: 10px;
    color: #e8eaed;
    font-size: 13px;
}
QCheckBox::indicator {
    width: 42px;
    height: 22px;
    border-radius: 11px;
    background: #2a3140;
    border: 1px solid #3a4254;
}
QCheckBox::indicator:checked {
    background: #2dd4bf;
    border: 1px solid #2dd4bf;
}
QLabel#liveOn { color: #4ade80; font-weight: 600; }
QLabel#liveOff { color: #64748b; }
QLabel#liveMiss { color: #fbbf24; }
QLabel#gpu {
    color: #94a3b8;
    font-size: 11px;
}
QPushButton#ghost {
    background: #1c2230;
    border: 1px solid #2a3344;
    border-radius: 8px;
    padding: 7px 12px;
    color: #dbe2ea;
}
QPushButton#ghost:hover { background: #243044; }
QPushButton#accent {
    background: #2dd4bf;
    color: #06201b;
    border: none;
    border-radius: 8px;
    padding: 7px 12px;
    font-weight: 600;
}
QPushButton#accent:hover { background: #5eead4; }
QDialog { background: #101218; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QListWidget {
    background: #161a22;
    color: #e8eaed;
    border: 1px solid #2a3344;
    border-radius: 8px;
    padding: 6px 8px;
}
QTabWidget::pane { border: 1px solid #232a38; border-radius: 8px; }
QTabBar::tab {
    background: #1c2230;
    color: #dbe2ea;
    padding: 7px 14px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
}
QTabBar::tab:selected { background: #2dd4bf; color: #06201b; }
QRadioButton { spacing: 8px; }
QListWidget::item:selected { background: #1d4e4a; color: #f8fafc; }
QListWidget::item { padding: 4px 6px; }
QListWidget::item:hover { background: #1c2736; }
QComboBox:focus, QLineEdit:focus, QTextEdit:focus {
    border: 1px solid #2dd4bf;
}
QPushButton:focus { outline: 1px solid #2dd4bf; }
QTabBar::tab:hover { background: #243044; }
QScrollBar:vertical { background: #101218; width: 10px; }
QScrollBar::handle:vertical { background: #2a3344; border-radius: 4px; min-height: 24px; }
"""
