#include <hyprland/src/desktop/state/WindowState.hpp>
#include <hyprland/src/desktop/state/ViewHitTester.hpp>
#include <hyprland/src/desktop/view/Popup.hpp>
#include <hyprland/src/desktop/view/WLSurface.hpp>
#include <hyprland/src/desktop/view/window/Window.hpp>
#include <hyprland/src/desktop/view/window/WindowBackend.hpp>
#include <hyprland/src/event/EventBus.hpp>
#include <hyprland/src/helpers/MiscFunctions.hpp>
#include <hyprland/src/layout/algorithm/floating/default/DefaultFloatingAlgorithm.hpp>
#include <hyprland/src/layout/space/Space.hpp>
#include <hyprland/src/layout/target/Target.hpp>
#include <hyprland/src/managers/fullscreen/FullscreenController.hpp>
#include <hyprland/src/plugins/PluginAPI.hpp>
#include <hyprland/src/plugins/HookSystem.hpp>
#include <hyprland/src/protocols/XDGShell.hpp>
#include <hyprland/src/protocols/core/Compositor.hpp>
#include <hyprland/src/render/Context.hpp>
#include <hyprland/src/render/ElementRenderer.hpp>
#include <hyprland/src/render/pass/SurfacePassElement.hpp>
#include <hyprland/src/output/Monitor.hpp>

#include <stdexcept>
#include <string_view>
#include <vector>
#include <dlfcn.h>

namespace {

struct TrackedWindow {
    PHLWINDOWREF window;
    CHyprSignalListener stateRequest;
};

std::vector<TrackedWindow> trackedWindows;
CHyprSignalListener windowOpened;
CHyprSignalListener windowClosed;
CHyprSignalListener fullscreenChanged;
CFunctionHook* geometryUVHook = nullptr;
CFunctionHook* geometryHitHook = nullptr;
CFunctionHook* floatingBoundsHook = nullptr;
CFunctionHook* flClashSurfaceHook = nullptr;

using FitFloatingBox = CBox (*)(Layout::Floating::CDefaultFloatingAlgorithm*,
    const CBox&, SP<Layout::ITarget>, bool);

CBox fitFloatingBox(Layout::Floating::CDefaultFloatingAlgorithm* algorithm, const CBox& box,
    SP<Layout::ITarget> target, bool fully) {
    const auto original = reinterpret_cast<FitFloatingBox>(floatingBoundsHook->m_original);
    const auto space = target->space();
    const auto window = target->window();
    if (!fully || !space || !window)
        return original(algorithm, box, target, fully);

    // Hyprland's fit operation moves oversized windows without shrinking them.
    const auto workArea = space->workArea(true);
    const auto extents = window->getWindowExtentsUnified(Desktop::View::RESERVED_EXTENTS | Desktop::View::INPUT_EXTENTS);
    auto resized = box;
    resized.w = std::min(box.w, std::max(1.0, workArea.w - extents.topLeft.x - extents.bottomRight.x));
    resized.h = std::min(box.h, std::max(1.0, workArea.h - extents.topLeft.y - extents.bottomRight.y));
    return original(algorithm, resized, target, fully);
}

bool hasInsetGeometry(const PHLWINDOW& window, const SP<CWLSurfaceResource>& surface, const CBox& box) {
    return surface && window && !window->backend().isX11() &&
        box.x >= 0 && box.y >= 0 && (box.x > 0 || box.y > 0) &&
        box.w > 0 && box.h > 0 &&
        box.x + box.w <= surface->m_current.size.x &&
        box.y + box.h <= surface->m_current.size.y &&
        surface->m_current.transform == WL_OUTPUT_TRANSFORM_NORMAL;
}

using SurfaceTexBox = CBox (*)(CSurfacePassElement*);

CBox flClashSurfaceBox(CSurfacePassElement* element) {
    const auto original = reinterpret_cast<SurfaceTexBox>(flClashSurfaceHook->m_original);
    auto& data = element->m_data;
    const auto& window = data.pWindow;
    if (!window || data.mainSurface || data.popup || window->metadata().initialAppID() != "com.follow.clash")
        return original(element);

    const auto geometry = window->backend().geometry().box;
    if (data.localPos == geometry.pos() && hasInsetGeometry(window, window->backend().surface(), geometry)) {
        // Flutter puts the entire view in a child surface at the GTK decoration inset.
        // Remove the inset before Hyprland computes and clips the texture box.
        data.localPos = {};
    }
    return original(element);
}

using CalculateUV = void (*)(Render::IElementRenderer*, Render::CRenderContext&, PHLWINDOW,
    SP<CWLSurfaceResource>, PHLMONITOR, bool, const Vector2D&, const Vector2D&, bool);

void croppedWindowUV(Render::IElementRenderer* renderer, Render::CRenderContext& ctx,
    PHLWINDOW window, SP<CWLSurfaceResource> surface, PHLMONITOR monitor, bool main,
    const Vector2D& projected, const Vector2D& unscaled, bool fractionalFix) {
    const auto original = reinterpret_cast<CalculateUV>(geometryUVHook->m_original);
    const auto box = window ? window->backend().geometry().box : CBox{};
    if (!main || !hasInsetGeometry(window, surface, box)) {
        original(renderer, ctx, window, surface, monitor, main, projected, unscaled, fractionalFix);
        return;
    }

    // First obtain the texture coordinates of the whole Wayland surface.
    // Then select its window geometry, excluding the toolkit's outer shadow.
    const auto size = surface->m_current.size;
    original(renderer, ctx, window, surface, monitor, main, (size * monitor->m_scale).round(), size, false);
    auto& data = ctx.m_data;
    const auto start = data.primarySurfaceUVTopLeft == Vector2D{-1, -1} ?
        Vector2D{} : data.primarySurfaceUVTopLeft;
    const auto end = data.primarySurfaceUVBottomRight == Vector2D{-1, -1} ?
        Vector2D{1, 1} : data.primarySurfaceUVBottomRight;
    const auto range = end - start;
    data.primarySurfaceUVTopLeft = start + (box.pos() / size) * range;
    data.primarySurfaceUVBottomRight = start + ((box.pos() + box.size()) / size) * range;
}

using WindowSurfaceAt = SP<CWLSurfaceResource> (*)(const Desktop::CViewHitTester*,
    const Vector2D&, PHLWINDOW, Vector2D&);

SP<CWLSurfaceResource> insetWindowSurfaceAt(const Desktop::CViewHitTester* tester,
    const Vector2D& position, PHLWINDOW window, Vector2D& local) {
    const auto original = reinterpret_cast<WindowSurfaceAt>(geometryHitHook->m_original);
    if (!validMapped(window) || window->backend().isX11())
        return original(tester, position, window, local);

    const auto box = window->backend().geometry().box;
    const auto surface = window->backend().surface();
    if (!hasInsetGeometry(window, surface, box) || window->popupHead()->at(position))
        return original(tester, position, window, local);

    const auto origin = window->position(Desktop::View::IGeometric::GEOMETRIC_GOAL);
    auto [hit, coordinates] = surface->at(position - origin + box.pos(), true);
    if (hit)
        local = coordinates;
    return hit;
}

CFunctionHook* installHook(HANDLE handle, const char* name, const void* replacement) {
    auto* address = dlsym(RTLD_DEFAULT, name);
    if (!address)
        throw std::runtime_error("Native Window Controls: compositor symbol unavailable");
    auto* hook = HyprlandAPI::createFunctionHook(handle, address, replacement);
    if (!hook || !hook->hook())
        throw std::runtime_error("Native Window Controls: could not install geometry hook");
    return hook;
}

void reportWaylandMaximized(const PHLWINDOW& window, bool maximized) {
    if (!validMapped(window) || window->backend().isX11())
        return;

    const auto surface = window->backend().surface();
    if (!surface || !surface->client())
        return;

    struct MaximizeUpdate {
        const PHLWINDOW& window;
        bool maximized;
    } update{window, maximized};

    wl_client_for_each_resource(surface->client(), [](wl_resource* resource, void* data) {
        if (std::string_view(wl_resource_get_class(resource)) != "xdg_toplevel")
            return WL_ITERATOR_CONTINUE;
        const auto toplevel = CXDGToplevelResource::fromResource(resource);
        const auto& update = *static_cast<MaximizeUpdate*>(data);
        if (!toplevel || toplevel->m_window != update.window)
            return WL_ITERATOR_CONTINUE;
        toplevel->setMaximized(update.maximized);
        return WL_ITERATOR_STOP;
    }, &update);
}

void syncWaylandMaximized(const PHLWINDOW& window) {
    // Hyprland marks every native Wayland toplevel as maximized at map time.
    reportWaylandMaximized(window, Fullscreen::controller()->isFullscreen(window, Fullscreen::FSMODE_MAXIMIZED));
}

void trackWindow(const PHLWINDOW& window) {
    if (!validMapped(window))
        return;

    const PHLWINDOWREF weakWindow = window;
    auto stateRequest = window->backend().m_events.stateRequest.listen(
        [weakWindow](const Desktop::View::SBackendStateRequest& request) {
            // Hyprland 0.57.2 drops this field before emitting its public event.
            if (!request.minimized.has_value())
                return;
            if (const auto target = weakWindow.lock(); validMapped(target))
                Event::bus()->m_events.window.minimize.emit(target, *request.minimized);
        });
    trackedWindows.push_back({weakWindow, std::move(stateRequest)});
    syncWaylandMaximized(window);
}

}

APICALL EXPORT std::string PLUGIN_API_VERSION() {
    return HYPRLAND_API_VERSION;
}

APICALL EXPORT PLUGIN_DESCRIPTION_INFO PLUGIN_INIT(HANDLE handle) {
    if (std::string_view(__hyprland_api_get_hash()) != __hyprland_api_get_client_hash())
        throw std::runtime_error("Native Window Controls: Hyprland ABI mismatch");

    // Exact symbols from the compositor build checked above.
    geometryUVHook = installHook(handle,
        "_ZN6Render16IElementRenderer21calculateUVForSurfaceERNS_14CRenderContextEN9Hyprutils6Memory14CSharedPointerIN7Desktop4View7CWindowEEENS5_I18CWLSurfaceResourceEENS5_IN7Monitor8CMonitorEEEbRKNS3_4Math8Vector2DESI_b",
        reinterpret_cast<const void*>(croppedWindowUV));
    geometryHitHook = installHook(handle,
        "_ZNK7Desktop14CViewHitTester15windowSurfaceAtERKN9Hyprutils4Math8Vector2DENS1_6Memory14CSharedPointerINS_4View7CWindowEEERS3_",
        reinterpret_cast<const void*>(insetWindowSurfaceAt));
    floatingBoundsHook = installHook(handle,
        "_ZN6Layout8Floating25CDefaultFloatingAlgorithm16fitBoxInWorkAreaERKN9Hyprutils4Math4CBoxENS2_6Memory14CSharedPointerINS_7ITargetEEEb",
        reinterpret_cast<const void*>(fitFloatingBox));
    flClashSurfaceHook = installHook(handle,
        "_ZN19CSurfacePassElement9getTexBoxEv", reinterpret_cast<const void*>(flClashSurfaceBox));
    windowOpened = Event::bus()->m_events.window.open.listen(trackWindow);
    fullscreenChanged = Event::bus()->m_events.window.fullscreen.listen(syncWaylandMaximized);
    windowClosed = Event::bus()->m_events.window.close.listen([](const PHLWINDOW& window) {
        std::erase_if(trackedWindows, [&window](const TrackedWindow& tracked) {
            return !tracked.window || tracked.window == window;
        });
    });
    for (const auto& window : Desktop::windowState()->windows())
        trackWindow(window);

    return {"native-window-controls", "Native Wayland window controls and geometry.", "Local configuration", "1.4"};
}

APICALL EXPORT void PLUGIN_EXIT() {
    windowOpened.reset();
    windowClosed.reset();
    fullscreenChanged.reset();
    flClashSurfaceHook->unhook();
    floatingBoundsHook->unhook();
    geometryHitHook->unhook();
    geometryUVHook->unhook();
    for (const auto& tracked : trackedWindows)
        reportWaylandMaximized(tracked.window.lock(), true);
    trackedWindows.clear();
}
