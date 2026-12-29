uR"css(
/* WPS light options. The accent follows the editing component. */
KxOptionsDlg { background: #f5f5f5; color: #262626; }
QListWidget[wpsNavigation="true"] {
    background: #f5f5f5; border: none; outline: none; padding: 6px;
}
QListWidget[wpsNavigation="true"]::item {
    padding-left: 12px; border: 2px solid transparent; border-radius: 9px; color: #292929;
}
QListWidget[wpsNavigation="true"]::item:hover { background: #e8e8e8; }
QListWidget[wpsNavigation="true"]::item:selected { background: @tinted; color: @darker; }
QListWidget[wpsNavigation="true"]::item:focus { border-color: @accent; }

/* The divider spans the full width at the start of the content area. */
QScrollArea > QWidget > QWidget { background: #f4f4f4; }
QGroupBox {
    background: white; border: 1px solid #e5e5e5; border-radius: 12px;
    background-image: url(")css" ARC_ART uR"css(/divider.svg");
    background-origin: content; background-position: top left; background-repeat: repeat-x;
    margin: 0px 0px @gap; padding: @heading 0px 0px; font-weight: bold;
}
QGroupBox::title {
    subcontrol-origin: padding; subcontrol-position: top left;
    top: @inset; left: @side; padding: 0px; background: transparent; color: #262626;
}
QGroupBox > QWidget { font-weight: normal; }
QGroupBox[wpsHasCaption="false"] { background: white; background-image: none; padding-top: 0px; }
QScrollArea > QWidget > QWidget[wpsSharedPage="true"] { background: white; border-radius: 12px; }
QGroupBox[wpsHeadingOnly="true"] {
    border: none; border-radius: 0px; margin: @gap 0px @inset;
}
QPushButton {
    background: white; color: #252525; border: 1px solid #cbcbcb; border-radius: 8px;
    padding: 0.12em 0.23em;
}
QPushButton:hover { background: #f5f5f5; border-color: #adadad; }
QPushButton:focus { border-color: @accent; }
QPushButton:pressed { background: #e9e9e9; }
QPushButton:default { background: @action; color: white; border-color: @action; }
QPushButton:default:hover { background: @darker; border-color: @darker; }
QPushButton:default:pressed { background: @pushed; border-color: @pushed; }
/* Keep clear of the page frame without shrinking the button face. */
QDialogButtonBox QPushButton {
    min-width: 3em; min-height: 1em; margin: @pad 0.12em 0.3em; qproperty-icon: none;
}
QLineEdit, QComboBox, QSpinBox {
    background: white; border: 1px solid #c9c9c9; border-radius: 6px;
    padding: 3px 6px; color: #292929; selection-background-color: @action; selection-color: white;
}
QLineEdit:hover, QSpinBox:hover { border-color: #959595; }
QLineEdit:focus, QSpinBox:focus { border-color: @accent; }
QComboBox { min-width: 2em; padding: 0.1em 1.05em 0.1em 0.25em; border: 2px solid #d6d6d6; border-radius: 7px; }
QComboBox:hover { border-color: #adadad; }
QComboBox:focus, QComboBox:on { border-color: @accent; }
QComboBox::drop-down {
    subcontrol-origin: border; subcontrol-position: center right;
    width: 0.92em; border: none; margin: 0.08em; border-radius: 5px;
}
QComboBox::drop-down:hover, QComboBox::drop-down:on { background: #e9e9e9; }
QComboBox::down-arrow { image: url(")css" ARC_ART uR"css(/down.svg"); width: 0.5em; height: 0.5em; }
QComboBox::down-arrow:on { image: url(")css" ARC_ART uR"css(/up.svg"); }
QSpinBox { padding-right: 28px; }
QSpinBox::up-button, QSpinBox::down-button {
    subcontrol-origin: border; width: 28px; border: none;
}
QSpinBox::up-button { subcontrol-position: top right; }
QSpinBox::down-button { subcontrol-position: bottom right; }
QSpinBox::up-arrow { image: url(")css" ARC_ART uR"css(/up.svg"); width: 14px; height: 14px; }
QSpinBox::down-arrow { image: url(")css" ARC_ART uR"css(/down.svg"); width: 14px; height: 14px; }
QPushButton:disabled, QComboBox:disabled, QLineEdit:disabled, QSpinBox:disabled {
    background: #f5f5f5; color: #999999; border-color: #e0e0e0;
}
QComboBox QLineEdit, QAbstractSpinBox QLineEdit { border: none; padding: 0px; background: transparent; }
QComboBox QAbstractItemView {
    background: white; color: #262626; border: 1px solid #dadada; border-radius: 8px;
    padding: 5px; outline: none; selection-background-color: #e8e8e8; selection-color: #262626;
}
QComboBox QAbstractItemView::item { padding: 5px 8px; margin: 1px 2px; border-radius: 6px; }
QComboBox QAbstractItemView::item:selected, QComboBox QAbstractItemView::item:hover {
    background: #e8e8e8; color: #262626;
}
KRibbonTreeView, KRibbonListView {
    background: white; border: 1px solid #dedede; border-radius: 6px;
    selection-background-color: @tinted; selection-color: @darker;
}

QCheckBox::indicator, QRadioButton::indicator {
    width: 0.66em; height: 0.66em; background: white; border: 2px solid #a5a5a5; border-radius: 6px;
}
QRadioButton::indicator { width: 0.63em; height: 0.63em; border-radius: 0.37em; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: @accent; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked, QCheckBox::indicator:indeterminate {
    background: @accent; border-color: @accent;
}
QCheckBox::indicator:checked { image: url(")css" ARC_ART uR"css(/check.svg"); }
QCheckBox::indicator:indeterminate { image: url(")css" ARC_ART uR"css(/mixed.svg"); }
QRadioButton::indicator:checked { image: url(")css" ARC_ART uR"css(/dot.svg"); }
QCheckBox::indicator:checked:hover, QRadioButton::indicator:checked:hover { background: @darker; }
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled { background: #f4f4f4; border-color: #ddd; }
QCheckBox::indicator:disabled:checked, QRadioButton::indicator:disabled:checked,
QCheckBox::indicator:disabled:indeterminate { background: #bcbcbc; border-color: #bcbcbc; }
QCheckBox:focus, QRadioButton:focus { color: @darker; }
QCheckBox::indicator:focus, QRadioButton::indicator:focus { border-color: @pushed; }

QScrollBar { border: none; background: #fafafa; margin: 0px; }
QScrollBar:vertical { width: 18px; }
QScrollBar:horizontal { height: 18px; }
QScrollBar::handle { background: #b8b8b8; border-radius: 6px; }
QScrollBar::handle:vertical { min-height: 40px; margin: 1px 3px; }
QScrollBar::handle:horizontal { min-width: 40px; margin: 3px 1px; }
QScrollBar::handle:hover { background: #989898; }
QScrollBar::handle:pressed { background: #787878; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; border: none; background: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
)css"
