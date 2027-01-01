// WPS uses a separate Qt splash window. Let X11 show it unmanaged from
// its first map so the window manager never adds a title bar or outline.
#include <xcb/xcb.h>
#include <dlfcn.h>
#include <unistd.h>
#include <cstdlib>
#include <string_view>

static bool is_office() {
    char path[4096];
    const auto n = readlink("/proc/self/exe", path, sizeof(path));
    if (n <= 0) return false;
    return std::string_view(path, n) == "/opt/kingsoft/wps-office/office6/wpsoffice";
}

static xcb_atom_t atom(xcb_connection_t *c, std::string_view name) {
    auto cookie = xcb_intern_atom(c, 0, name.size(), name.data());
    auto *reply = xcb_intern_atom_reply(c, cookie, nullptr);
    xcb_atom_t result = reply ? reply->atom : 0;
    std::free(reply);
    return result;
}

extern "C" xcb_void_cookie_t xcb_map_window(xcb_connection_t *c, xcb_window_t win) {
    static auto map = reinterpret_cast<decltype(&xcb_map_window)>(dlsym(RTLD_NEXT, "xcb_map_window"));
    static const bool office = is_office();
    if (office) {
        // Qt uses one X server per process. Inspect only the preferred EWMH
        // type, never the caption, size, transient owner or document name.
        static const auto type = atom(c, "_NET_WM_WINDOW_TYPE");
        static const auto splash = atom(c, "_NET_WM_WINDOW_TYPE_SPLASH");
        if (type && splash) {
            auto cookie = xcb_get_property(c, 0, win, type, XCB_ATOM_ATOM, 0, 1);
            auto *reply = xcb_get_property_reply(c, cookie, nullptr);
            if (reply && reply->type == XCB_ATOM_ATOM && reply->format == 32 &&
                reply->value_len == 1 &&
                *static_cast<xcb_atom_t *>(xcb_get_property_value(reply)) == splash) {
                const uint32_t unmanaged = 1;
                xcb_change_window_attributes(c, win, XCB_CW_OVERRIDE_REDIRECT, &unmanaged);
            }
            std::free(reply);
        }
    }
    return map(c, win);
}
