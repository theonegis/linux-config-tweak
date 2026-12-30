#include <QtWidgets/QDialog>
#include <QtWidgets/QGroupBox>
#include <QtWidgets/QGridLayout>
#include <QtWidgets/QBoxLayout>
#include <QtWidgets/QListWidget>
#include <QtWidgets/QLineEdit>
#include <QtWidgets/QScrollArea>
#include <QtWidgets/QStyleOption>
#include <QtWidgets/QStylePainter>
#include <QtCore/QEvent>
#include <QtCore/QVariant>
using namespace kso_qt;

struct Colors {
    const char *accent, *action, *hover, *pressed, *tint;
};
// Indexed by the editor identified in entry.cpp (Writer, Spreadsheets, Presentation).
static constexpr Colors themes[] {
    {"#1f69e0", "#1f69e0", "#1859c5", "#104aa9", "#e8f1ff"},
    {"#109968", "#098257", "#08714b", "#055c3c", "#e4f5ee"},
    {"#e1691c", "#c4500e", "#ac4309", "#913605", "#fff0e5"}
};

// The caption and the content use the same font as the original dialog.
// The rule starts at the top of the QSS content box, below the caption.
struct Spacing {
    int line;
    int inset = qRound(line * .20);
    int side = qRound(line * .56);
    int gap = qRound(line / 3.);
    int padding = qRound(line * .48);
    int stroke = qMax(1, qRound(line / 18.));
    int inner = qRound(line * .10);
    int radius = qRound(line * .22);
    int heading = line + 2 * inset + rule;
    static constexpr int rule = 2; // divider.svg
};

static QString rules(const Colors &colors, const Spacing &s) {
    static const char16_t css[] =
#include "options.inc"
    ;
    auto px = [](int value) { return QString::number(value) + "px"; };
    return QString::fromUtf16(css)
        .replace("@accent", colors.accent).replace("@action", colors.action)
        .replace("@darker", colors.hover).replace("@pushed", colors.pressed)
        .replace("@tinted", colors.tint)
        .replace("@stroke", px(s.stroke))
        .replace("@radius", px(s.radius))
        .replace("@inner", px(s.inner))
        .replace("@rail", px(qRound(s.line * .8)))
        .replace("@arrow", px(qRound(s.line * .4)))
        .replace("@heading", px(s.heading))
        .replace("@side", px(s.side))
        .replace("@inset", px(s.inset))
        .replace("@gap", px(s.gap))
        .replace("@pad", px(s.padding));
}

static void spaceGroup(QGroupBox *group, const Spacing &s) {
    // Some WPS pages place a heading and its controls in sibling widgets.
    // Reserve only the title band there, including its outer margins.
    auto *layout = group->layout();
    const bool titled = !group->title().isEmpty();
    if (!layout) {
        if (titled) group->setFixedHeight(s.gap + s.heading + s.rule + s.inset);
        return;
    }

    // Subtract the space Qt has already reserved. The bottom margin is
    // outside the white card. Never add padding to our previous result.
    const auto frame = group->contentsMargins();
    const int top = s.padding + (titled ? s.heading + s.rule : 0);
    layout->setContentsMargins(qMax(0, s.side - frame.left()), qMax(0, top - frame.top()),
                               qMax(0, s.side - frame.right()), qMax(0, s.padding + s.gap - frame.bottom()));
}

// WPS draws a square outline in the search wrapper's paintEvent. Use the
// same QSS primitive as other fields, including focus on the inner editor.
// The native line edit and search button keep all their input events.
class CommandField final : public QObject {
    QWidget *field;
public:
    explicit CommandField(QWidget *wrapper) : QObject(wrapper), field(wrapper) {
        field->installEventFilter(this);
        for (auto *child : field->findChildren<QWidget *>(QString(), Qt::FindDirectChildrenOnly))
            child->installEventFilter(this);
    }

    bool eventFilter(QObject *object, QEvent *event) override {
        if (event->type() == QEvent::FocusIn || event->type() == QEvent::FocusOut)
            field->update();
        if (object != field || event->type() != QEvent::Paint) return false;
        QStyleOption option;
        option.initFrom(field);
        const auto *focus = field->focusWidget();
        if (focus && focus->hasFocus())
            option.state |= QStyle::State_HasFocus;
        QStylePainter painter(field);
        painter.drawPrimitive(QStyle::PE_Widget, option);
        return true;
    }
};

// Only adjust form rows, leaving the layout inside compound controls alone.
// WPS uses zero-gap path/button pairs and several dense grids of input fields.
static void spaceForm(QLayout *layout, const Spacing &s) {
    QList<QLineEdit *> fields;
    bool button = false;
    auto *host = layout->parentWidget();
    if (!host || (!layout->inherits("QGridLayout") && !layout->inherits("QBoxLayout"))) return;
    for (auto *w : host->findChildren<QWidget *>(QString(), Qt::FindDirectChildrenOnly)) {
        if (auto *edit = qobject_cast<QLineEdit *>(w)) {
            if (layout->QLayout::indexOf(edit) >= 0) fields.append(edit);
        } else if (w->inherits("QPushButton") && layout->QLayout::indexOf(w) >= 0) {
            button = true;
        }
    }
    if (fields.isEmpty() || (fields.size() == 1 && !button)) return;
    // A browse row needs room for a path. Tiny fixed-width fields in a
    // form grid must fit decimal values including their leading zero.
    if (button && fields.size() == 1 && layout->inherits("QHBoxLayout")) {
        auto *edit = fields.first();
        edit->setMinimumWidth(qMax(edit->minimumWidth(), 14 * s.line));
    }
    for (auto *edit : fields) {
        if (edit->minimumWidth() == edit->maximumWidth() && edit->maximumWidth() < 4 * s.line)
            edit->setFixedWidth(4 * s.line);
    }
    if (auto *grid = qobject_cast<QGridLayout *>(layout)) {
        grid->setHorizontalSpacing(qMax(s.gap, grid->horizontalSpacing()));
        grid->setVerticalSpacing(qMax(s.gap, grid->verticalSpacing()));
    } else if (auto *box = qobject_cast<QBoxLayout *>(layout)) {
        box->setSpacing(qMax(s.gap, box->spacing()));
    }
}

extern "C" void applyOptionsTheme(QDialog *dialog, int editor) {
    if (editor < 0 || editor >= int(sizeof(themes) / sizeof(themes[0]))) return;
    const auto &p = dialog->palette();
    if (p.color(QPalette::Active, QPalette::Window).lightness() <= 155 ||
        p.color(QPalette::Active, QPalette::WindowText).lightness() >= 130) return;
    const auto groups = dialog->findChildren<QGroupBox *>();
    for (auto *group : groups) {
        const bool titled = !group->title().isEmpty();
        const bool headingOnly = titled && !group->layout();
        group->setProperty("wpsHasCaption", titled);
        group->setProperty("wpsHeadingOnly", headingOnly);
        if (headingOnly) group->parentWidget()->setProperty("wpsSharedPage", true);
    }
    const Spacing spacing {dialog->fontMetrics().height()};
    // Standalone palettes and custom lists have no group to supply page insets.
    for (auto *area : dialog->findChildren<QScrollArea *>()) {
        auto *page = area->widget();
        if (!page || !page->layout() || page->findChild<QGroupBox *>()) continue;
        if (page->findChildren<QWidget *>(QString(), Qt::FindDirectChildrenOnly).size() < 2) continue;
        page->setProperty("wpsSharedPage", true);
        page->layout()->setContentsMargins(spacing.side, spacing.padding, spacing.side, spacing.padding);
        page->layout()->setSpacing(spacing.gap);
    }
    for (auto *list : dialog->findChildren<QListWidget *>()) {
        if (QByteArray(list->metaObject()->className()).endsWith("OptionsListWidget")) {
            list->setProperty("wpsNavigation", true);
            // At small font sizes WPS reserves more space than the item needs.
            list->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
            list->setFixedWidth(qMax(list->minimumWidth(), spacing.line * 7 + spacing.inset));
        }
    }
    for (auto *edit : dialog->findChildren<QLineEdit *>()) {
        auto *wrapper = edit->parentWidget();
        if (!wrapper || !wrapper->inherits("KRibbonFindCmdWidget") || !wrapper->layout()) continue;
        wrapper->layout()->setContentsMargins(spacing.inner, spacing.inner, spacing.inner, spacing.inner);
        edit->setTextMargins(spacing.inset, 0, spacing.inner, 0);
        if (!wrapper->property("wpsCommandField").toBool()) {
            wrapper->setProperty("wpsCommandField", true);
            new CommandField(wrapper);
        }
    }
    dialog->setStyleSheet(rules(themes[editor], spacing));
    dialog->ensurePolished();
    for (auto *group : groups) spaceGroup(group, spacing);
    for (auto *layout : dialog->findChildren<QLayout *>()) spaceForm(layout, spacing);
}
