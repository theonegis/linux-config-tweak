uR"css(
/* WPS light options. The accent follows the editing component. */
KxOptionsDlg { background: #f5f5f5; color: #262626; }
KxEtOptionsTabWidget::pane, KTabWidgetWithBar::pane { border: none; }
QListWidget[wpsNavigation="true"] {
    background: #f5f5f5; border: 1px solid transparent; outline: none; padding: @inset;
}
QListWidget[wpsNavigation="true"]::item {
    padding-left: @gap; border: @stroke solid transparent; border-radius: @radius; color: #292929;
}
QListWidget[wpsNavigation="true"]::item:hover { background: #e8e8e8; }
QListWidget[wpsNavigation="true"]::item:selected { background: @tinted; color: @darker; }
QListWidget[wpsNavigation="true"]::item:focus { border-color: @accent; }

/* The divider spans the full width at the start of the content area. */
QScrollArea > QWidget > QWidget { background: #f4f4f4; }
QGroupBox {
    background: white; border: 1px solid #e5e5e5; border-radius: @gap;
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
QScrollArea > QWidget > QWidget[wpsSharedPage="true"] { background: white; border-radius: @gap; }
QGroupBox[wpsHeadingOnly="true"] {
    border: none; border-radius: 0px; margin: @gap 0px @inset;
}
QPushButton {
    background: white; color: #252525; border: 1px solid #cdd0d5; border-radius: @radius;
    padding: 0.12em 0.28em;
}
QPushButton[text="..."], QPushButton[text="…"] {
    min-width: 1.35em; padding: 0px;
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
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QAbstractSpinBox, KRibbonFindCmdWidget {
    background: white; border: @stroke solid #d2d5d9; border-radius: @radius;
    padding: @inner @inset; color: #292929; selection-background-color: @action; selection-color: white;
}
QLineEdit:hover, QTextEdit:hover, QPlainTextEdit:hover, QAbstractSpinBox:hover,
QComboBox:hover, KRibbonFindCmdWidget:hover { border-color: #959ba3; }
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QAbstractSpinBox:focus,
QComboBox:focus, QComboBox:on, KRibbonFindCmdWidget:focus { border-color: @accent; }
QComboBox { min-width: 2em; padding: 0.1em 1.05em 0.1em 0.25em; }
QComboBox::drop-down {
    subcontrol-origin: border; subcontrol-position: center right;
    width: 0.92em; border: none; margin: 0.08em; border-radius: @inner;
}
QComboBox::drop-down:hover, QComboBox::drop-down:on { background: #e9e9e9; }
QComboBox::down-arrow { image: url(")css" ARC_ART uR"css(/down.svg"); width: 0.5em; height: 0.5em; }
QComboBox::down-arrow:on { image: url(")css" ARC_ART uR"css(/up.svg"); }
QAbstractSpinBox { padding-right: @rail; }
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {
    background: #e9e9e9; border-radius: @inner; margin: @stroke;
}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {
    subcontrol-origin: border; width: @rail; border: none;
}
QAbstractSpinBox::up-button { subcontrol-position: top right; }
QAbstractSpinBox::down-button { subcontrol-position: bottom right; }
QAbstractSpinBox::up-arrow { image: url(")css" ARC_ART uR"css(/up.svg"); width: @arrow; height: @arrow; }
QAbstractSpinBox::down-arrow { image: url(")css" ARC_ART uR"css(/down.svg"); width: @arrow; height: @arrow; }
QPushButton:disabled, QComboBox:disabled, QLineEdit:disabled, QAbstractSpinBox:disabled, KRibbonFindCmdWidget:disabled {
    background: #f5f5f5; color: #868b91; border-color: #e0e0e0;
}
/* Field chrome belongs to the wrapper, also while hovering and editing. */
KRibbonFindCmdWidget { padding: 0px; }
QComboBox QLineEdit, QAbstractSpinBox QLineEdit, KRibbonFindCmdWidget > QLineEdit {
    border: none; padding: 0px; background: transparent;
}
QComboBox QAbstractItemView {
    background: white; color: #262626; border: 1px solid #dadada; border-radius: @radius;
    padding: @inner; outline: none; selection-background-color: #e8e8e8; selection-color: #262626;
}
QComboBox QAbstractItemView::item { padding: @inner @radius; margin: 1px @stroke; border-radius: @inset; }
QComboBox QAbstractItemView::item:selected, QComboBox QAbstractItemView::item:hover {
    background: #e8e8e8; color: #262626;
}
KRibbonTreeView, KRibbonListView, QListWidget, QTableWidget {
    background: white; border: @stroke solid #e2e4e7; border-radius: @radius; padding: @inner;
    selection-background-color: @tinted; selection-color: @darker;
}

KRibbonTreeView:focus, KRibbonListView:focus, QGroupBox QListWidget:focus, KListWidget:focus, QTableWidget:focus { border-color: @accent; }
QTableWidget QHeaderView::section {
    background: #f5f6f8; color: #42464d; border: none;
    padding: @inner; border-bottom: 1px solid #e2e4e7;
}
QTableWidget::item:selected { background: @tinted; color: @darker; }
QCheckBox:disabled, QRadioButton:disabled, QLabel:disabled { color: #91969d; }

QCheckBox::indicator, QRadioButton::indicator {
    width: 0.66em; height: 0.66em; background: white; border: @stroke solid #a5a5a5; border-radius: @inset;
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
QScrollBar:vertical { width: @pad; }
QScrollBar:horizontal { height: @pad; }
QScrollBar::handle { background: #b8b8b8; border-radius: @inner; }
QScrollBar::handle:vertical { min-height: 1.1em; margin: 1px @inner; }
QScrollBar::handle:horizontal { min-width: 1.1em; margin: @inner 1px; }
QScrollBar::handle:hover { background: #989898; }
QScrollBar::handle:pressed { background: #787878; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; border: none; background: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
)css"
