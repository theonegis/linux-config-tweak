#include <QtWidgets/QDialog>
#include <dlfcn.h>
#include <cstring>
#include <new>
#include <unistd.h>
#include <string_view>
using namespace kso_qt;

static const QString &rules() {
    static constexpr char16_t css[] =
#include "options.inc"
    ;
    constexpr int n = sizeof(css) / sizeof(char16_t) - 1;
    static const QStaticStringData<n> data = {
        Q_STATIC_STRING_DATA_HEADER_INITIALIZER(n),
#include "options.inc"
    };
    // QStringLiteral backing store, retained for the lifetime of Qt.
    alignas(QString) static unsigned char storage[sizeof(QString)];
    static const auto text = new (storage) QString(QStringDataPtr{data.data_ptr()});
    return *text;
}

// All three editors use the same dialog class. Exclude the shell and PDF.
static bool supported(QDialog *dialog) {
    char path[4096];
    const auto count = readlink("/proc/self/exe", path, sizeof(path));
    if (count <= 0) return false;
    const std::string_view exe(path, count);
    if (exe != "/opt/kingsoft/wps-office/office6/wps" &&
        exe != "/opt/kingsoft/wps-office/office6/et" &&
        exe != "/opt/kingsoft/wps-office/office6/wpp") return false;

    using Palette = const QPalette &(*)(const QWidget *);
    using Brush = const QBrush &(*)(const QPalette *, QPalette::ColorGroup, QPalette::ColorRole);
    using Lightness = int (*)(const QColor *);
    auto palette = reinterpret_cast<Palette>(dlsym(RTLD_NEXT,"_ZNK6kso_qt7QWidget7paletteEv"));
    auto brush = reinterpret_cast<Brush>(dlsym(RTLD_NEXT,"_ZNK6kso_qt8QPalette5brushENS0_10ColorGroupENS0_9ColorRoleE"));
    auto light = reinterpret_cast<Lightness>(dlsym(RTLD_NEXT,"_ZNK6kso_qt6QColor9lightnessEv"));
    if (!palette || !brush || !light) return false;
    const auto &p = palette(dialog);
    return light(&brush(&p, QPalette::Active, QPalette::Window).color()) > 155
        && light(&brush(&p, QPalette::Active, QPalette::WindowText).color()) < 130;
}

int QDialog::exec() {
    using Exec = int (*)(QDialog *);
    static auto original = reinterpret_cast<Exec>(dlsym(RTLD_NEXT, "_ZN6kso_qt7QDialog4execEv"));
    if (!original) return Rejected;
    using Name = const char *(*)(const QMetaObject *);
    using Style = void (*)(QWidget *, const QString &);
    static auto name = reinterpret_cast<Name>(dlsym(RTLD_NEXT, "_ZNK6kso_qt11QMetaObject9classNameEv"));
    static auto set = reinterpret_cast<Style>(dlsym(RTLD_NEXT, "_ZN6kso_qt7QWidget13setStyleSheetERKNS_7QStringE"));
    if (name && set && !std::strcmp(name(metaObject()), "KxOptionsDlg") && supported(this))
        set(this, rules());
    return original(this);
}
