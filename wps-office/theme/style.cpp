#include <QtWidgets/QDialog>
#include <QtWidgets/QGroupBox>
#include <QtWidgets/QLayout>
#include <QtWidgets/QListWidget>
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
    for (auto *list : dialog->findChildren<QListWidget *>()) {
        if (QByteArray(list->metaObject()->className()).endsWith("OptionsListWidget"))
            list->setProperty("wpsNavigation", true);
    }
    const Spacing spacing {dialog->fontMetrics().height()};
    dialog->setStyleSheet(rules(themes[editor], spacing));
    dialog->ensurePolished();
    for (auto *group : groups) spaceGroup(group, spacing);
}
