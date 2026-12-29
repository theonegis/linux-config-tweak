// WPS 12.1.2.30327, Qt5Kso. Only override the UI family query.
// Keep QFont, document fonts, symbol fonts and font previews untouched.
#include <QtCore/QString>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>

using kso_qt::QString;
class KFontHelper {
public:
    static QString uiFontFamily();
};

QString KFontHelper::uiFontFamily() {
    using Decode = QString (*)(const char *, int);
    static auto decode = reinterpret_cast<Decode>(
        dlsym(RTLD_NEXT, "_ZN6kso_qt7QString15fromUtf8_helperEPKci"));
    const char *family = std::getenv("WPS_COSMIC_UI_FAMILY");
    if (family && *family && decode)
        return decode(family, std::strlen(family));

    using Original = QString (*)();
    static auto original = reinterpret_cast<Original>(
        dlsym(RTLD_NEXT, "_ZN11KFontHelper12uiFontFamilyEv"));
    if (!original) return QStringLiteral("");
    return original();
}
