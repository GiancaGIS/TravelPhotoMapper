from PySide6.QtGui import QIcon, QPainter, QColor


def control_icon(widget, standard, dark):
    """Use the native icon silhouette with explicit enabled and disabled colors."""
    native = widget.style().standardIcon(standard)
    if not dark:
        return native
    icon = QIcon()
    for mode, color in ((QIcon.Mode.Normal, "#f5fbff"), (QIcon.Mode.Disabled, "#9aadb8")):
        pixmap = native.pixmap(32, 32)
        if pixmap.isNull():
            return native
        painter = QPainter(pixmap)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(pixmap.rect(), QColor(color))
        painter.end()
        icon.addPixmap(pixmap, mode)
    return icon


STYLE = """
QMainWindow, QWidget {
    background:#f3f6f6; color:#20282a; font-family:"Segoe UI"; font-size:13px;
}
QFrame#topBar, QFrame#panel {
    background:#ffffff; border:1px solid #dce2e3; border-radius:6px;
}
QPushButton, QComboBox, QToolButton {
    min-height:30px; background:#ffffff; border:1px solid #cfd7d9;
    border-radius:5px; padding:3px 9px;
}
QPushButton:hover, QComboBox:hover, QToolButton:hover { border-color:#0b8790; background:#f7fbfb; }
QPushButton:pressed { background:#e8f4f4; }
QPushButton:disabled, QComboBox:disabled, QToolButton:disabled { color:#9aa4a6; background:#f3f5f5; }
QPushButton#openButton {
    background:#ffc928; border-color:#e3ac00; color:#202124; font-weight:700;
}
QPushButton#openButton:hover { background:#ffd555; border-color:#c99400; }
QPushButton[compact="true"] { min-width:30px; max-width:34px; padding:2px; }
QLineEdit {
    min-height:30px; background:#ffffff; border:1px solid #cfd7d9;
    border-radius:5px; padding:3px 9px; selection-background-color:#0b8790;
}
QLineEdit:focus, QComboBox:focus { border:1px solid #0b8790; }
QLabel, QCheckBox { background:transparent; }
QLabel#brandTitle { font-size:16px; font-weight:700; color:#172326; }
QLabel#sectionTitle { font-size:14px; font-weight:700; color:#263235; }
QLabel#subtle, QLabel#metadataLabel { color:#6b7679; }
QLabel#metadataLabel { font-size:12px; font-weight:600; }
QLabel#metadataValue { color:#20282a; }
QLabel#photoPreview { background:#edf1f1; border:1px solid #e0e5e6; border-radius:5px; }
QListWidget#photoGallery { background:#ffffff; border:none; outline:none; }
QListWidget#photoGallery::item {
    background:#ffffff; border:2px solid transparent; border-radius:5px;
    padding:4px; color:#30383a; font-size:12px;
}
QListWidget#photoGallery::item:hover { background:#f5f8f8; border-color:#c7d7d9; }
QListWidget#photoGallery::item:selected {
    background:#fff8df; color:#202124; border:2px solid #f0ad00;
}
QScrollArea { background:#ffffff; border:none; }
QScrollBar:vertical { background:#f0f3f3; width:9px; margin:0; }
QScrollBar::handle:vertical { background:#b7c2c4; min-height:28px; border-radius:4px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QSplitter::handle { background:#dfe5e6; }
QSplitter::handle:hover { background:#8abfc3; }
QCheckBox { spacing:6px; }
QCheckBox::indicator { width:16px; height:16px; }
QCheckBox::indicator:unchecked { border:1px solid #aeb9bb; border-radius:3px; background:#fff; }
QCheckBox::indicator:checked { border:1px solid #b88a00; border-radius:3px; background:#ffc928; }
QProgressBar { border:1px solid #d3dcdd; border-radius:3px; background:#eef2f2; height:7px; text-align:center; }
QProgressBar::chunk { background:#0b8790; border-radius:2px; }
"""



STYLE += """
QFrame#topBar { background:#123c3e; border:0; border-radius:12px; }
QFrame#topBar QLabel { color:white; background:transparent; }
QPushButton#nav { background:transparent; color:white; border:0; font-weight:600; padding:4px 14px; }
QPushButton#nav:hover { background:#285f61; }
QPushButton#nav:disabled { color:#aac0c1; background:transparent; }
QPushButton#nav:focus { border:1px solid #75ded6; }
QPushButton#coverAction { font-size:19px; font-weight:600; }
QPushButton#mapHome { font-size:17px; }
QPushButton#timelineTab {
    min-height:24px; padding:1px 22px; border-radius:13px;
    background:#ddefea; border:1px solid #cfd7d9; color:#145c60; font-weight:600;
}
QPushButton#timelineTab:hover, QPushButton#timelineTab:focus { border-color:#0b8790; }
QPushButton#timelineTab:checked { background:#086d6f; color:white; }
QPushButton#timelineTab:disabled { background:#f3f5f5; color:#6b7679; }
QPushButton#openButton:disabled { color:#595748; background:#ddd7bd; border-color:#b3b0a7; }
QToolTip { background:#f7fafb; color:#18323a; border:1px solid #638686; padding:5px; }
QPushButton:checked { background:#086d6f; color:white; border-color:#086d6f; }
QPushButton#nav:checked { background:#ffcb40; color:#123c3e; }
QFrame#panel { border-radius:12px; }
QFrame#panel > QLabel { background:transparent; }
QFrame#panel > QPushButton#openButton { background:#ffc928; }
QLabel#heroTitle { color:white; font-size:30px; font-weight:700; }
QLabel#heroText { color:#d5eeee; font-size:15px; }
QLabel#pageTitle, QLabel#metric { font-size:20px; font-weight:700; color:#145c60; }
QLabel#tripCount { background:#ddefea; color:#145c60; font-weight:700; padding:4px 10px; border-radius:11px; }
QLabel#emptyTrips { color:#145c60; background:#ddefea; border-radius:14px; padding:36px; font-size:15px; }
QToolButton::menu-indicator { width:0px; }
QMenu::item { padding:8px 18px; }
QMenu::item:selected { background:#086d6f; color:white; }
QPushButton:focus,QToolButton:focus { border:1px solid #0b8790; }
QSlider::groove:horizontal { height:4px; background:#c2d4d1; }
QSlider::handle:horizontal { background:#098888; width:14px; margin:-5px 0; border-radius:7px; }
"""


def stylesheet(dark):
    if not dark:
        return STYLE
    result = STYLE
    for light, dim in {
        "#f3f6f6":"#132427", "#ffffff":"#203539", "#20282a":"#ebf3f3",
        "#263235":"#eefafa", "#6b7679":"#b3c9cc", "#30383a":"#e6f4f4",
        "#dce2e3":"#335155", "#cfd7d9":"#486469", "#fff8df":"#4d4226",
        "#f5f8f8":"#2c494b", "#f7fbfb":"#315456", "#f3f5f5":"#273c40",
        "#edf1f1":"#172b2e", "#dfe5e6":"#345158", "#145c60":"#8cddd8",
        "#ddefea":"#28494a", "#e8f4f4":"#254849"
    }.items():
        result = result.replace(light, dim)
    return result + """
        QComboBox QAbstractItemView { background:#203539; color:white; }
        QMainWindow, QWidget { background:#121e25; color:#eff6f8; }
        QFrame#panel, QScrollArea, QListWidget#photoGallery { background:#1b2b35; border-color:#425863; }
        QFrame#topBar { background:#14383f; border-color:#426269; }
        QLabel,QCheckBox { background:transparent; }
        QLabel#subtle, QLabel#metadataLabel { color:#bdcfd5; }
        QLabel#photoPreview { border-color:#516773; background:#101a21; }
        QLineEdit, QComboBox, QAbstractSpinBox {
            background:#15232c; border:1px solid #647c87; color:#f5fbff;
            selection-background-color:#157473; selection-color:white;
        }
        QAbstractSpinBox { min-height:32px; border-radius:5px; padding:2px 6px; }
        QPushButton, QToolButton {
            background:#304654; color:#f5fbff; border:1px solid #728c99; font-weight:600;
        }
        QPushButton:hover, QToolButton:hover, QComboBox:hover {
            background:#405e6c; border-color:#8fdbda; color:white;
        }
        QPushButton:pressed, QToolButton:pressed, QPushButton:checked {
            background:#126560; border-color:#5bd2c8; color:white;
        }
        QPushButton:checked:hover { background:#197671; border-color:#aaf6ed; }
        QPushButton:disabled, QToolButton:disabled, QComboBox:disabled, QLineEdit:disabled,
        QAbstractSpinBox:disabled { color:#a0b2bc; background:#22313a; border-color:#465863; }
        QPushButton:focus, QToolButton:focus, QLineEdit:focus, QComboBox:focus,
        QAbstractSpinBox:focus { border:1px solid #ffcf52; }
        QPushButton#openButton:disabled { background:#35434a; color:#bbc8cc; border-color:#495a61; }
        QMenu { background:#20343e; color:white; border:1px solid #69848f; }
        QMenu::item:disabled, QCheckBox:disabled { color:#9bafb9; }
        QMenu::item:selected { background:#116664; color:white; }
        QCheckBox::indicator:unchecked { background:#13242c; border-color:#95abb7; }
        QScrollBar:vertical { background:#16262f; }
        QScrollBar::handle:vertical { background:#77929f; }
        QScrollBar::handle:vertical:hover { background:#a6c1ca; }
        QSplitter::handle { background:#425863; }
        QSplitter::handle:hover { background:#7ce6dc; }
        QSlider { background:transparent; }
        QSlider::groove:horizontal { background:#68818e; }
        QSlider::handle:horizontal { background:#81ddd5; }
        QProgressBar { background:#223b45; border-color:#536975; }
        QProgressBar::chunk { background:#57c7be; }
        QToolTip { background:#ecf7f7; color:#18323a; }
    """
