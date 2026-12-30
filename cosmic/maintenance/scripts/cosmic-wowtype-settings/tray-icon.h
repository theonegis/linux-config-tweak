// SPDX-License-Identifier: LGPL-2.1-or-later
#pragma once

#include <fcitx-utils/standardpaths.h>
#include <fcitx/inputmethodentry.h>
#include <librsvg/rsvg.h>
#include <memory>
#include <string>
#include <vector>

namespace fcitx {
inline std::string trayIcon(const InputMethodEntry *entry, const std::string &label) {
    if (entry && entry->uniqueName() == "keyboard-us") {
        return "us.svg";
    }
    if (entry && entry->uniqueName() == "wowtype") {
        if (label == "中") return "zh.svg";
        if (label == "英") return "en.svg";
    }
    return {};
}

// Return the same native-endian premultiplied ARGB as Classic UI. Fcitx
// performs the conversion to StatusNotifierItem network byte order afterwards.
inline std::vector<uint8_t> trayPixels(const std::string &name, int size) {
    if (name.empty()) return {};
    const auto path = StandardPaths::global().locate(StandardPathsType::PkgData,
                                                     "dam-tray/" + name);
    if (path.empty()) return {};
    std::unique_ptr<RsvgHandle, decltype(&g_object_unref)> svg(
        rsvg_handle_new_from_file(path.c_str(), nullptr), g_object_unref);
    if (!svg) return {};

    std::vector<uint8_t> data(size * size * 4);
    auto *surface = cairo_image_surface_create_for_data(
        data.data(), CAIRO_FORMAT_ARGB32, size, size, size * 4);
    auto *cr = cairo_create(surface);
    const RsvgRectangle viewport{0, 0, double(size), double(size)};
    bool ok = rsvg_handle_render_document(svg.get(), cr, &viewport, nullptr) &&
              cairo_status(cr) == CAIRO_STATUS_SUCCESS;
    cairo_destroy(cr);
    cairo_surface_flush(surface);
    cairo_surface_destroy(surface);
    if (!ok) return {};
    return data;
}
} // namespace fcitx
