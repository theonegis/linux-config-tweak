uR"css(
/* KvArc light surfaces, WPS blue primary actions. */
KxOptionsDlg { background: #f5f6f7; color: #293445; }
KxWpsOptionsListWidget,
KxEtOptionsListWidget,
KxWppOptionsListWidget { background: #f5f6f7; border: none; outline: none; padding: 5px; }
KxWpsOptionsListWidget::item,
KxEtOptionsListWidget::item,
KxWppOptionsListWidget::item { padding-left: 10px; border: 2px solid transparent; border-radius: 8px; color: #323c4d; }
KxWpsOptionsListWidget::item:hover,
KxEtOptionsListWidget::item:hover,
KxWppOptionsListWidget::item:hover { background: #e9edf3; }
KxWpsOptionsListWidget::item:selected,
KxEtOptionsListWidget::item:selected,
KxWppOptionsListWidget::item:selected { background: #deebff; color: #1659c8; border-left: 5px solid #2468e0; }
KxWpsOptionsListWidget::item:focus,
KxEtOptionsListWidget::item:focus,
KxWppOptionsListWidget::item:focus { border-color: #7caeef; }
QGroupBox { background: white; border: 1px solid #dfe4ec; border-radius: 10px; margin-top: 12px; padding: 5px 4px 6px; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 10px; padding: 0px 5px; background: white; color: #253550; font-weight: bold; }

QPushButton { background: #fbfbfc; color: #273345; border: 1px solid #c9d0dc; border-radius: 7px; padding: 4px 8px; }
QPushButton:hover { background: #edf4ff; border-color: #80a8f7; }
QPushButton:focus { border: 1px solid #2468e0; }
QPushButton:pressed { background: #dbe8fe; }
QPushButton:default { background: #2468e0; color: white; border-color: #2468e0; }
QPushButton:default:hover { background: #1856c6; }
QPushButton:default:pressed { background: #134aac; }
QDialogButtonBox QPushButton { min-width: 98px; min-height: 32px; qproperty-icon: none; }
QPushButton:disabled, QComboBox:disabled, QLineEdit:disabled { background: #f4f5f7; color: #8993a3; border-color: #e0e4ea; }

QLineEdit, QComboBox { background: white; border: 1px solid #c9d0dc; border-radius: 6px; padding: 3px 6px; color: #273345; selection-background-color: #2468e0; selection-color: white; }
QLineEdit:hover, QComboBox:hover { border-color: #8fb4e2; }
QLineEdit:focus, QComboBox:focus, QComboBox:on { border-color: #2468e0; }
QComboBox { padding-right: 35px; }
QComboBox::drop-down { subcontrol-origin: border; subcontrol-position: center right; width: 34px; border: none; }
QComboBox::down-arrow { image: url(")css" ARC_ART uR"css(/down.svg"); width: 19px; height: 19px; }
QComboBox QLineEdit, QAbstractSpinBox QLineEdit { border: none; padding: 0px; background: transparent; }
QComboBox QAbstractItemView, KRibbonTreeView, KRibbonListView { background: white; border: 1px solid #d5dce5; border-radius: 6px; selection-background-color: #deebff; selection-color: #124faf; }
QCheckBox::indicator { width: 23px; height: 23px; background: white; border: 2px solid #a9b4c5; border-radius: 6px; }
QCheckBox::indicator:hover, QCheckBox::indicator:focus { border-color: #5294e2; }
QCheckBox::indicator:checked { background: #2468e0; border-color: #2468e0; image: url(")css" ARC_ART uR"css(/check.svg"); }
QCheckBox::indicator:checked:hover { background: #1957bf; }
QCheckBox::indicator:indeterminate { background: #5294e2; image: url(")css" ARC_ART uR"css(/mixed.svg"); }
QRadioButton::indicator { width: 22px; height: 22px; border: 2px solid #a9b4c5; border-radius: 13px; background: white; }
QRadioButton::indicator:checked { image: url(")css" ARC_ART uR"css(/dot.svg"); border-color: #2468e0; }
QRadioButton::indicator:hover, QRadioButton::indicator:focus { border-color: #5294e2; }
QRadioButton::indicator:disabled { background: #eff1f5; border-color: #d6dce5; }
QCheckBox::indicator:disabled { background: #eff1f5; border-color: #d6dce5; }
QCheckBox::indicator:disabled:checked { background: #a9bfe4; border-color: #a9bfe4; }
QCheckBox:focus, QRadioButton:focus { color: #1456c7; }

QScrollBar { border: none; background: #f5f6f7; margin: 0px; }
QScrollBar:vertical { width: 18px; }
QScrollBar:horizontal { height: 18px; }
QScrollBar::handle { background: #b9c3d0; border-radius: 6px; }
QScrollBar::handle:vertical { min-height: 40px; margin: 1px 3px; }
QScrollBar::handle:horizontal { min-width: 40px; margin: 3px 1px; }
QScrollBar::handle:hover { background: #8b9cb2; }
QScrollBar::handle:pressed { background: #5294e2; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; border: none; background: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
)css"
