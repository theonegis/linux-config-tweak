#include <QtWidgets/QDialog>
#include <dlfcn.h>
#include <unistd.h>
#include <cstring>
#include <string_view>
using namespace kso_qt;

// LD_PRELOAD is inherited by WPS helpers. Load our Qt-dependent code only
// inside a supported editor, with the editor's own Qt already in memory.
using Apply = void (*)(QDialog *, int);
static Apply load(int &index) {
    char path[4096];
    const auto count = readlink("/proc/self/exe", path, sizeof(path));
    if (count <= 0) return nullptr;
    const std::string_view exe(path, count);
    if (exe == "/opt/kingsoft/wps-office/office6/wps") index = 0;
    else if (exe == "/opt/kingsoft/wps-office/office6/et") index = 1;
    else if (exe == "/opt/kingsoft/wps-office/office6/wpp") index = 2;
    else return nullptr;

    void *theme = dlopen("$ORIGIN/options-theme.so", RTLD_LOCAL | RTLD_NOW);
    return theme ? reinterpret_cast<Apply>(dlsym(theme, "applyOptionsTheme")) : nullptr;
}

int QDialog::exec() {
    using Exec = int (*)(QDialog *);
    static auto original = reinterpret_cast<Exec>(dlsym(RTLD_NEXT, "_ZN6kso_qt7QDialog4execEv"));
    if (!original) return Rejected;
    using ClassName = const char *(*)(const QMetaObject *);
    static auto name = reinterpret_cast<ClassName>(dlsym(RTLD_NEXT, "_ZNK6kso_qt11QMetaObject9classNameEv"));
    if (name && !std::strcmp(name(metaObject()), "KxOptionsDlg")) {
        static int editor;
        static auto apply = load(editor);
        if (apply) apply(this, editor);
    }
    return original(this);
}
