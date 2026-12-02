#include <hyprland/src/config/ConfigValue.hpp>
#include <hyprland/src/desktop/state/FocusState.hpp>
#include <hyprland/src/desktop/state/WindowState.hpp>
#include <hyprland/src/desktop/state/ViewHitTester.hpp>
#include <hyprland/src/desktop/rule/windowRule/WindowRuleApplicator.hpp>
#include <hyprland/src/desktop/view/LayerSurface.hpp>
#include <hyprland/src/desktop/view/Popup.hpp>
#include <hyprland/src/desktop/view/WLSurface.hpp>
#include <hyprland/src/desktop/view/window/Window.hpp>
#include <hyprland/src/desktop/view/window/WindowBackend.hpp>
#include <hyprland/src/event/EventBus.hpp>
#include <hyprland/src/helpers/MiscFunctions.hpp>
#include <hyprland/src/layout/LayoutManager.hpp>
#include <hyprland/src/layout/algorithm/floating/default/DefaultFloatingAlgorithm.hpp>
#include <hyprland/src/layout/space/Space.hpp>
#include <hyprland/src/layout/target/Target.hpp>
#include <hyprland/src/managers/eventLoop/EventLoopManager.hpp>
#include <hyprland/src/managers/eventLoop/EventLoopTimer.hpp>
#include <hyprland/src/managers/fullscreen/FullscreenController.hpp>
#include <hyprland/src/managers/SeatManager.hpp>
#include <hyprland/src/plugins/PluginAPI.hpp>
#include <hyprland/src/plugins/HookSystem.hpp>
#include <hyprland/src/protocols/XDGShell.hpp>
#include <hyprland/src/protocols/LayerShell.hpp>
#include <hyprland/src/protocols/core/Compositor.hpp>
#include <hyprland/src/render/Context.hpp>
#include <hyprland/src/render/ElementRenderer.hpp>
#include <hyprland/src/render/Framebuffer.hpp>
#include <hyprland/src/render/OpenGL.hpp>
#include <hyprland/src/render/Renderer.hpp>
#include <hyprland/src/render/Texture.hpp>
#include <hyprland/src/render/pass/BorderPassElement.hpp>
#include <hyprland/src/render/pass/SurfacePassElement.hpp>
#include <hyprland/src/render/pass/TexPassElement.hpp>
#include <hyprland/src/output/Monitor.hpp>
#include <hyprland/src/xwayland/XWayland.hpp>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <memory>
#include <optional>
#include <stdexcept>
#include <string_view>
#include <vector>
#include <dlfcn.h>
#include <linux/input-event-codes.h>
#include <lua.hpp>

namespace {

using FrameExtents = std::array<uint32_t, 4>;

struct TrackedWindow {
    PHLWINDOWREF window;
    CHyprSignalListener stateRequest;
    CHyprSignalListener popupTraits;
    CHyprSignalListener popupMetadata;
    CHyprSignalListener popupCommit;
    std::optional<bool> qtWidgetsClient;
    xcb_window_t x11Window = XCB_WINDOW_NONE;
    FrameExtents frameExtents{};
};

const std::string appPopupTag = "app-popup";
const std::string framedPopupTag = "app-popup-framed";
const std::string opaquePopupTag = "app-popup-opaque";
using LookupX11Surface = SP<CXWaylandSurface> (*)(CXWM*, xcb_window_t);
LookupX11Surface lookupX11Surface = nullptr;
std::vector<TrackedWindow> trackedWindows;
CHyprSignalListener windowOpened;
CHyprSignalListener windowClosed;
CHyprSignalListener fullscreenChanged;
CHyprSignalListener floatingChanged;
CFunctionHook* geometryUVHook = nullptr;
CFunctionHook* geometryHitHook = nullptr;
CFunctionHook* floatingBoundsHook = nullptr;
CFunctionHook* fullscreenModeHook = nullptr;
CFunctionHook* surfaceBoxHook = nullptr;
CFunctionHook* borderHook = nullptr;
CFunctionHook* x11ClientMessageHook = nullptr;
CFunctionHook* x11PropertyHook = nullptr;
std::unique_ptr<xcb_connection_t, decltype(&xcb_disconnect)> frameConnection{nullptr, xcb_disconnect};
xcb_atom_t gtkFrameExtentsAtom = XCB_ATOM_NONE;
CHyprSignalListener wpsMouseButton;
CHyprSignalListener wpsMouseMove;
PHLWINDOWREF wpsDragWindow;

struct WpsTitlebarPress {
    PHLWINDOWREF window;
    Vector2D position;
};

std::optional<WpsTitlebarPress> wpsTitlebarPress;

constexpr auto minimizeDuration = std::chrono::milliseconds(120);

enum class DockEdge : GLint { Bottom, Top, Right, Left };

struct GenieTarget {
    CBox box;
    DockEdge edge = DockEdge::Bottom;
};

constexpr auto genieVertexShader = R"GLSL(#version 300 es
precision highp float;
uniform mat3 proj;
uniform vec4 sourceBox;
uniform vec4 targetBox;
uniform float progress;
uniform int edge;
out vec2 uv;

// Work in coordinates with the Dock below the window, regardless of its edge.
vec2 toDockAxes(vec2 point) {
    if (edge == 1) return vec2(point.x, -point.y);
    if (edge == 2) return point.yx;
    if (edge == 3) return vec2(point.y, -point.x);
    return point;
}

vec2 fromDockAxes(vec2 point) {
    if (edge == 3) return vec2(-point.y, point.x);
    return toDockAxes(point);
}

void main() {
    float side = float(gl_VertexID % 2);
    float row = float(gl_VertexID / 2) / 64.0;
    vec2 sourceA = toDockAxes(sourceBox.xy);
    vec2 sourceB = toDockAxes(sourceBox.zw);
    vec2 targetA = toDockAxes(targetBox.xy);
    vec2 targetB = toDockAxes(targetBox.zw);
    vec2 source = mix(min(sourceA, sourceB), max(sourceA, sourceB), vec2(side, row));
    vec2 target = mix(min(targetA, targetB), max(targetA, targetB), vec2(side, row));

    // Pull the rows closest to the Dock inward first, then collapse the height.
    float delay = 0.38 * (1.0 - smoothstep(0.0, 1.0, row));
    float pinch = smoothstep(delay, 0.92, progress);
    float fall = smoothstep(0.08, 1.0, progress);
    vec2 position = fromDockAxes(mix(source, target, vec2(pinch, fall)));
    uv = fromDockAxes(source);
    gl_Position = vec4((proj * vec3(position, 1.0)).xy, 0.0, 1.0);
}
)GLSL";

constexpr auto genieFragmentShader = R"GLSL(#version 300 es
precision highp float;
uniform sampler2D tex;
uniform float progress;
in vec2 uv;
out vec4 color;

void main() {
    color = texture(tex, uv) * (1.0 - smoothstep(0.83, 1.0, progress));
}
)GLSL";

struct MinimizeAnimation {
    PHLWINDOWREF window;
    PHLMONITORREF monitor;
    PHLWORKSPACEREF origin;
    std::string destination;
    SP<Render::IFramebuffer> snapshot;
    CBox source;
    GenieTarget target;
    CBox damage;
    Vector2D size;
    double scale;
    wl_output_transform transform;
    Time::steady_tp started;
};

std::optional<MinimizeAnimation> minimizeAnimation;
SP<CEventLoopTimer> minimizeTimer;
CHyprSignalListener minimizeRender;
SP<CShader> genieShader;
bool genieShaderAttempted = false;

std::optional<GenieTarget> findDockIcon(std::string_view address, const PHLMONITOR& monitor) {
    if (address.starts_with("0x"))
        address.remove_prefix(2);
    const auto* runtime = std::getenv("XDG_RUNTIME_DIR");
    const auto* instance = std::getenv("HYPRLAND_INSTANCE_SIGNATURE");
    if (!runtime || !instance)
        return std::nullopt;

    const auto path = std::filesystem::path(runtime) / "hypr" / instance / "dms-dock-icons-v1";
    std::error_code error;
    const auto modified = std::filesystem::last_write_time(path, error);
    if (error || std::filesystem::file_time_type::clock::now() - modified > std::chrono::seconds(3))
        return std::nullopt;

    std::ifstream icons(path);
    std::string windowAddress, edgeName;
    pid_t pid;
    uint32_t surfaceId;
    CBox icon;
    while (icons >> windowAddress >> pid >> surfaceId >> edgeName >> icon.x >> icon.y >> icon.w >> icon.h) {
        if (windowAddress != address || !std::isfinite(icon.x) || !std::isfinite(icon.y) ||
            !std::isfinite(icon.w) || !std::isfinite(icon.h) || icon.w <= 0 || icon.h <= 0)
            continue;
        if (edgeName != "bottom" && edgeName != "top" && edgeName != "right" && edgeName != "left")
            continue;
        const auto edge = edgeName == "top" ? DockEdge::Top : edgeName == "right" ? DockEdge::Right :
            edgeName == "left" ? DockEdge::Left : DockEdge::Bottom;
        for (const auto& layers : monitor->m_layerSurfaceLayers) {
            for (const auto& reference : layers) {
                const auto layer = reference.lock();
                if (!layer || !layer->mapped() || (layer->m_namespace != "dms:dock" && layer->m_namespace != "dms:frame") ||
                    layer->isHiddenByFullscreen(monitor) || layer->getPID() != pid)
                    continue;
                const auto shell = layer->m_layerSurface.lock();
                const auto surface = shell ? shell->m_surface.lock() : nullptr;
                const auto resource = surface ? surface->getResource() : nullptr;
                if (!resource || !resource->resource() || wl_resource_get_id(resource->resource()) != surfaceId)
                    continue;
                const auto box = layer->surfaceLogicalBox();
                if (!box || !icon.inside(CBox{{}, box->size()}))
                    continue;
                auto target = icon.copy().translate(box->pos() - monitor->m_position).scale(monitor->m_scale);
                target = target.intersection(CBox{{}, monitor->m_transformedSize});
                if (!target.empty())
                    return GenieTarget{target, edge};
            }
        }
    }
    return std::nullopt;
}

class GeniePass final : public IPassElement {
  public:
    GeniePass(const MinimizeAnimation& animation, float progress)
        : m_texture(animation.snapshot->getTexture()), m_source(animation.source), m_target(animation.target),
          m_damage(animation.damage), m_size(animation.size), m_scale(animation.scale), m_progress(progress) {}

    const char* passName() override { return "GeniePass"; }
    ePassElementType type() override { return EK_CUSTOM; }
    bool needsLiveBlur(Render::CRenderContext&) override { return false; }
    bool needsPrecomputeBlur(Render::CRenderContext&) override { return false; }
    std::optional<CBox> boundingBox(Render::CRenderContext&) override { return m_damage.copy().scale(1 / m_scale); }

    std::vector<UP<IPassElement>> draw(Render::CRenderContext& ctx) override {
        const auto gl = g_pHyprRenderer->glBackend();
        if (!gl)
            return {};
        if (!genieShaderAttempted) {
            genieShaderAttempted = true;
            auto candidate = makeShared<CShader>();
            if (candidate->createProgram(genieVertexShader, genieFragmentShader, true, true))
                genieShader = std::move(candidate);
        }
        if (!genieShader) {
            std::vector<UP<IPassElement>> fallback;
            fallback.push_back(makeUnique<CTexPassElement>(CTexPassElement::SRenderData{
                .tex = m_texture,
                .box = {0, std::min(m_size.y, m_source.h * 0.23) * m_progress, m_size.x, m_size.y},
                .a = 1.0F - m_progress,
            }));
            return fallback;
        }

        auto damage = ctx.m_data.damage.copy().intersect(m_damage);
        if (!ctx.m_data.clipBox.empty())
            damage.intersect(ctx.m_data.clipBox);
        if (damage.empty())
            return {};

        const auto shader = gl->useShader(genieShader);
        const auto projection = g_pHyprRenderer->projectBoxToTarget(ctx, CBox{{}, m_size});
        shader->setUniformMatrix3fv(SHADER_PROJ, 1, GL_TRUE, projection.getMatrix());
        shader->setUniformInt(SHADER_TEX, 0);
        const auto setBox = [&](const char* uniform, const CBox& box) {
            glUniform4f(glGetUniformLocation(shader->program(), uniform), box.x / m_size.x, box.y / m_size.y,
                        (box.x + box.w) / m_size.x, (box.y + box.h) / m_size.y);
        };
        setBox("sourceBox", m_source);
        setBox("targetBox", m_target.box);
        glUniform1f(glGetUniformLocation(shader->program(), "progress"), m_progress);
        glUniform1i(glGetUniformLocation(shader->program(), "edge"), static_cast<GLint>(m_target.edge));

        const bool wasBlending = gl->blendEnabled();
        gl->blend(true);
        gl->setActiveTexture(GL_TEXTURE0);
        m_texture->bind();
        m_texture->setTexParameter(GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        m_texture->setTexParameter(GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glBindVertexArray(shader->getUniformLocation(SHADER_SHADER_VAO));
        damage.forEachRect([&](const auto& box) {
            gl->scissor(ctx, &box, ctx.m_data.transformDamage);
            glDrawArrays(GL_TRIANGLE_STRIP, 0, 2 * 65);
        });
        gl->disableScissor();
        glBindVertexArray(0);
        m_texture->unbind();
        gl->blend(wasBlending);
        return {};
    }

  private:
    SP<Render::ITexture> m_texture;
    CBox m_source;
    GenieTarget m_target;
    CBox m_damage;
    Vector2D m_size;
    double m_scale;
    float m_progress;
};

void clearMinimizeAnimation() {
    if (!minimizeAnimation)
        return;
    if (const auto monitor = minimizeAnimation->monitor.lock())
        monitor->addDamage(minimizeAnimation->damage);
    minimizeAnimation.reset();
}

int startMinimizeAnimation(lua_State* lua) {
    const std::string_view address = luaL_checkstring(lua, 1);
    const std::string_view destination = luaL_checkstring(lua, 2);
    const CConfigValue<Config::INTEGER> animations("animations:enabled");
    if (!animations.good() || !*animations)
        return 0;

    for (const auto& window : Desktop::windowState()->windows()) {
        if (!validMapped(window) || std::format("0x{:x}", reinterpret_cast<uintptr_t>(window.get())) != address)
            continue;
        const auto monitor = window->m_monitor.lock();
        const auto origin = window->m_workspace;
        if (!monitor || !origin || (monitor->m_activeWorkspace != origin && monitor->m_activeSpecialWorkspace != origin) ||
            window->isHidden() || window->m_ruleApplicator->noAnim().valueOrDefault() ||
            window->m_ruleApplicator->noScreenShare().valueOrDefault())
            break;
        auto snapshot = g_pHyprRenderer->makeSnapshotFB(window);
        if (!snapshot || !snapshot->getTexture())
            break;

        const auto size = monitor->m_transformedSize;
        const CBox output{{}, size};
        const auto source = window->getFullWindowBoundingBox().translate(-monitor->m_position)
                                .scale(monitor->m_scale).intersection(output);
        if (source.empty())
            break;
        const double iconSize = std::min({28.0 * monitor->m_scale, size.x, size.y});
        const auto target = findDockIcon(address, monitor).value_or(GenieTarget{
            .box = {(size.x - iconSize) / 2, size.y - iconSize, iconSize, iconSize},
        });
        const Vector2D topLeft{std::min(source.x, target.box.x), std::min(source.y, target.box.y)};
        const auto bottomRight = source.extent().getComponentMax(target.box.extent())
            .getComponentMax(source.extent() + Vector2D{0.0, source.h * 0.23});
        const auto damage = CBox{topLeft, bottomRight - topLeft}.expand(1).intersection(output).round();

        clearMinimizeAnimation();
        minimizeAnimation = MinimizeAnimation{window, monitor, origin, std::string(destination), std::move(snapshot),
                                              source, target, damage, size, monitor->m_scale, monitor->m_transform, Time::steadyNow()};
        minimizeTimer->updateTimeout(minimizeDuration);
        monitor->addDamage(damage);
        break;
    }
    return 0;
}

void renderMinimizeAnimation(const Event::SRenderStageEvent& event) {
    if (!minimizeAnimation || event.stage != RENDER_POST_WINDOWS || !event.context || event.monitor != minimizeAnimation->monitor)
        return;
    auto& context = event.context->get();
    if (context.m_mode != Render::RENDER_MODE_NORMAL || context.m_renderingSnapshot || context.m_renderingCapture)
        return;

    const auto& animation = *minimizeAnimation;
    const auto window = animation.window.lock();
    const auto origin = animation.origin.lock();
    const auto& monitor = event.monitor;
    if (!validMapped(window) || window->workspaceAddress() != animation.destination || !origin ||
        (monitor->m_activeSpecialWorkspace ? monitor->m_activeSpecialWorkspace : monitor->m_activeWorkspace) != origin ||
        monitor->m_transformedSize != animation.size || monitor->m_scale != animation.scale || monitor->m_transform != animation.transform) {
        clearMinimizeAnimation();
        return;
    }

    const double progress = std::clamp(std::chrono::duration<double>(Time::steadyNow() - animation.started) /
        std::chrono::duration<double>(minimizeDuration), 0.0, 1.0);
    Render::IHyprRenderer::addPassElement(context, makeUnique<GeniePass>(animation, static_cast<float>(progress)));
    monitor->addDamage(animation.damage);
}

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

using SetFullscreenMode = void (*)(Fullscreen::CFullscreenController*, PHLWINDOW, std::optional<Fullscreen::eFullscreenMode>,
    std::optional<Fullscreen::eFullscreenMode>, std::optional<bool>, Fullscreen::eFullscreenMutationContext);

void keepFloatingMaximized(Fullscreen::CFullscreenController* controller, PHLWINDOW window,
    std::optional<Fullscreen::eFullscreenMode> internal, std::optional<Fullscreen::eFullscreenMode> client,
    std::optional<bool> layoutAware, Fullscreen::eFullscreenMutationContext context) {
    using namespace Fullscreen;
    if (context == FULLSCREEN_MUTATION_NORMAL && validMapped(window) && window->isFloating() && !controller->isFullscreen(window)) {
        const bool sync = window->m_ruleApplicator->syncFullscreen().valueOrDefault();
        const auto requested = sync && client ? client : internal;
        if (requested == FSMODE_MAXIMIZED) {
            const auto covering = controller->getFullscreenWindow(window->m_workspace);
            if (covering && covering->isFloating() && covering->layoutTarget() != window->layoutTarget() &&
                controller->getFullscreenModes(covering).internal == FSMODE_MAXIMIZED) {
                // Both routing choices use the same floating handler. Its normal transfer cleanup
                // clears the workspace's covering window, so reuse the handler and preserve its state.
                internal = FSMODE_MAXIMIZED;
                if (sync)
                    client = FSMODE_MAXIMIZED;
                layoutAware = false;
                context = FULLSCREEN_MUTATION_TRANSFER;
            }
        }
    }
    reinterpret_cast<SetFullscreenMode>(fullscreenModeHook->m_original)(controller, window, internal, client, layoutAware, context);
}

bool hasInsetGeometry(const PHLWINDOW& window, const SP<CWLSurfaceResource>& surface, const CBox& box) {
    return surface && window && !window->backend().isX11() &&
        box.x >= 0 && box.y >= 0 && (box.x > 0 || box.y > 0) &&
        box.w > 0 && box.h > 0 &&
        box.x + box.w <= surface->m_current.size.x &&
        box.y + box.h <= surface->m_current.size.y &&
        surface->m_current.transform == WL_OUTPUT_TRANSFORM_NORMAL;
}

bool isWpsWindow(const PHLWINDOW& window);

bool isWpsApp(std::string_view app) {
    return app == "wpsoffice" || app == "wps" || app == "wpp" || app == "et" || app == "wpspdf";
}

bool hasPopupTag(const PHLWINDOW& window) {
    const auto& tags = window->m_ruleApplicator->m_tagKeeper;
    return tags.isTagged(appPopupTag, true) || tags.isTagged(framedPopupTag, true);
}

void setAppPopupTag(const PHLWINDOW& window, bool popup);

bool cropWpsFrame(const PHLWINDOW& window) {
    return isWpsWindow(window) && window->isFloating() &&
        Fullscreen::controller()->getFullscreenModes(window).internal == Fullscreen::FSMODE_NONE &&
        !hasPopupTag(window);
}

Vector2D wpsFrameInset(const SP<CWLSurfaceResource>& surface, const Vector2D& size) {
    // At the WPS launcher’s 192 DPI its built-in frame is ten source pixels wide.
    constexpr double frame = 10;
    if (!surface || surface->m_current.bufferSize.x <= 2 * frame || surface->m_current.bufferSize.y <= 2 * frame ||
        size.x <= 0 || size.y <= 0)
        return {};
    return (size / surface->m_current.bufferSize) * frame;
}

void insetWpsFrame(CBox& box, const Vector2D& inset) {
    box.translate(inset);
    box.w -= 2 * inset.x;
    box.h -= 2 * inset.y;
}

FrameExtents readFrameExtents(xcb_window_t window) {
    if (!frameConnection || xcb_connection_has_error(frameConnection.get())) {
        gtkFrameExtentsAtom = XCB_ATOM_NONE;
        frameConnection.reset(xcb_connect(nullptr, nullptr));
        if (xcb_connection_has_error(frameConnection.get()))
            return {};
    }

    auto* connection = frameConnection.get();
    if (gtkFrameExtentsAtom == XCB_ATOM_NONE) {
        constexpr std::string_view name = "_GTK_FRAME_EXTENTS";
        const std::unique_ptr<xcb_intern_atom_reply_t, decltype(&std::free)> reply{
            xcb_intern_atom_reply(connection, xcb_intern_atom(connection, false, name.size(), name.data()), nullptr),
            std::free};
        if (!reply)
            return {};
        gtkFrameExtentsAtom = reply->atom;
    }

    const std::unique_ptr<xcb_get_property_reply_t, decltype(&std::free)> reply{
        xcb_get_property_reply(connection,
            xcb_get_property(connection, false, window, gtkFrameExtentsAtom, XCB_ATOM_CARDINAL, 0, 4), nullptr),
        std::free};
    if (!reply || reply->type != XCB_ATOM_CARDINAL || reply->format != 32 || reply->value_len != 4 || reply->bytes_after)
        return {};
    FrameExtents extents;
    std::copy_n(static_cast<const uint32_t*>(xcb_get_property_value(reply.get())), extents.size(), extents.begin());
    return extents;
}

std::optional<CBox> declaredFrameContents(const PHLWINDOW& window, const SP<CWLSurfaceResource>& surface) {
    if (!validMapped(window) || !window->backend().isX11() || hasPopupTag(window) ||
        Fullscreen::controller()->getFullscreenModes(window).internal != Fullscreen::FSMODE_NONE ||
        !surface || surface->m_current.transform != WL_OUTPUT_TRANSFORM_NORMAL)
        return std::nullopt;

    const auto tracked = std::ranges::find_if(trackedWindows, [&window](const TrackedWindow& item) { return item.window == window; });
    if (tracked == trackedWindows.end() || tracked->frameExtents == FrameExtents{})
        return std::nullopt;

    const auto& [left, right, top, bottom] = tracked->frameExtents;
    const auto buffer = surface->m_current.bufferSize;
    const Vector2D total{static_cast<double>(left) + right, static_cast<double>(top) + bottom};
    if (total.x >= buffer.x || total.y >= buffer.y)
        return std::nullopt;

    // Normalize the X11 pixels once for both the texture and output geometry.
    const Vector2D offset{static_cast<double>(left), static_cast<double>(top)};
    return CBox{offset / buffer, (buffer - total) / buffer};
}

void applyFrameContents(CBox& box, const CBox& contents) {
    box.translate(contents.pos() * box.size());
    box.w *= contents.w;
    box.h *= contents.h;
}

std::optional<CBox> x11SurfaceCrop(const PHLWINDOW& window, const SP<CWLSurfaceResource>& surface) {
    if (cropWpsFrame(window)) {
        const auto inset = wpsFrameInset(surface, {1, 1});
        if (inset != Vector2D{})
            return CBox{inset, Vector2D{1, 1} - inset * 2};
    } else if (window && window->isFloating() && window->metadata().initialAppID() == "ONLYOFFICE") {
        return declaredFrameContents(window, surface);
    }
    return std::nullopt;
}

using DrawBorder = void (*)(void*, Render::CRenderContext&, WP<CBorderPassElement>, const CRegion&);

void drawWindowBorder(void* renderer, Render::CRenderContext& ctx, WP<CBorderPassElement> element, const CRegion& damage) {
    const auto original = reinterpret_cast<DrawBorder>(borderHook->m_original);
    if (!element) {
        original(renderer, ctx, element, damage);
        return;
    }
    const auto window = element->m_data.window.lock();
    auto& box = element->m_data.box;
    const auto previous = box;
    if (cropWpsFrame(window))
        insetWpsFrame(box, wpsFrameInset(window->backend().surface(), box.size()));
    else if (window) {
        if (const auto contents = declaredFrameContents(window, window->backend().surface()))
            applyFrameContents(box, *contents);
    }
    original(renderer, ctx, element, damage);
    box = previous;
}

using SurfaceTexBox = CBox (*)(CSurfacePassElement*);

CBox surfaceBox(CSurfacePassElement* element) {
    const auto original = reinterpret_cast<SurfaceTexBox>(surfaceBoxHook->m_original);
    auto& data = element->m_data;
    const auto& window = data.pWindow;
    if (!window || data.popup)
        return original(element);

    if (data.mainSurface && data.squishOversized) {
        if (const auto contents = x11SurfaceCrop(window, data.surface)) {
            CBox box{data.localPos, {data.w, data.h}};
            applyFrameContents(box, *contents);
            data.localPos = box.pos();
            data.w = box.w;
            data.h = box.h;
            data.squishOversized = false;
            return original(element);
        }
    }

    const auto geometry = window->backend().geometry().box;
    const auto surface = window->backend().surface();
    if (!hasInsetGeometry(window, surface, geometry))
        return original(element);

    if (window->m_ruleApplicator->m_tagKeeper.isTagged(appPopupTag, true)) {
        if (data.squishOversized) {
            // Align the full surface (including the client's shadow) to the window geometry.
            const auto scale = Vector2D{data.w, data.h} / geometry.size();
            data.localPos -= geometry.pos() * scale;
            if (data.mainSurface) {
                const auto size = surface->m_current.size * scale;
                data.w = size.x;
                data.h = size.y;
            }
            data.squishOversized = false;
        }
    } else if (!data.mainSurface && window->metadata().initialAppID() == "com.follow.clash" && data.localPos == geometry.pos()) {
        // Flutter puts the entire view in a child surface at the GTK decoration inset.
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
    if (main) {
        if (const auto contents = x11SurfaceCrop(window, surface)) {
            original(renderer, ctx, window, surface, monitor, main, projected, unscaled, fractionalFix);
            ctx.m_data.primarySurfaceUVTopLeft = contents->pos();
            ctx.m_data.primarySurfaceUVBottomRight = contents->pos() + contents->size();
            return;
        }
    }
    const auto box = window ? window->backend().geometry().box : CBox{};
    if (!main || !hasInsetGeometry(window, surface, box)) {
        original(renderer, ctx, window, surface, monitor, main, projected, unscaled, fractionalFix);
        return;
    }

    // First obtain the texture coordinates of the whole Wayland surface.
    const auto size = surface->m_current.size;
    original(renderer, ctx, window, surface, monitor, main, (size * monitor->m_scale).round(), size, false);
    if (window->m_ruleApplicator->m_tagKeeper.isTagged(appPopupTag, true))
        return;

    // For main windows, select the geometry and exclude the toolkit's outer shadow.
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

bool isWpsWindow(const PHLWINDOW& window) {
    if (!validMapped(window) || window->isHidden() || !window->backend().isX11() ||
        window->backend().traits().overrideRedirect)
        return false;

    const auto& app = window->metadata().initialAppID();
    return isWpsApp(app);
}

bool isMaximizedWpsTitlebar(const PHLWINDOW& window, const Vector2D& position) {
    if (!isWpsWindow(window) || Fullscreen::controller()->getFullscreenModes(window).internal != Fullscreen::FSMODE_MAXIMIZED)
        return false;

    const auto box = window->geometricBox(Desktop::View::IGeometric::GEOMETRIC_CURRENT);
    const auto local = position - box.pos();
    // Leave room for WPS's tab controls on the left and account/window buttons on the right.
    return local.y >= 8 && local.y <= 38 && local.x >= std::max(360.0, box.w * 0.50) &&
        local.x <= std::min(box.w * 0.80, box.w - 230.0);
}

bool beginWpsTitlebarDrag(const PHLWINDOW& window, std::optional<Vector2D> maximizedPress = std::nullopt) {
    const auto surface = window->backend().surface();
    const auto target = window->layoutTarget();
    if (!target || !surface || g_pSeatManager->m_state.pointerFocus.lock() != surface ||
        !g_pInputManager->hasHeldButtons() || g_layoutManager->dragController()->target() || !target->workspace())
        return false;

    if (maximizedPress && target->floating()) {
        const auto maximized = target->position();
        const auto grab = *maximizedPress - maximized.pos();
        Fullscreen::controller()->setFullscreenMode(window, Fullscreen::FSMODE_NONE);
        const auto restored = target->position();
        const Vector2D hotspot{
            std::clamp(grab.x / maximized.w, 0.0, 1.0) * restored.w,
            std::clamp(grab.y, 0.0, std::max(0.0, restored.h - 1)),
        };
        // Set the restored geometry before starting the native drag so the cursor stays on the title bar.
        target->setPositionGlobal({g_pInputManager->getMouseCoordsInternal() - hotspot, restored.size()});
        target->warpPositionSize();
    }

    g_layoutManager->beginDragTarget(target, MBIND_MOVE);
    if (g_layoutManager->dragController()->target() != target)
        return false;
    wpsDragWindow = window;
    return true;
}

bool startWpsTitlebarDrag(const xcb_client_message_event_t& event) {
    constexpr uint32_t moveDirection = 8; // _NET_WM_MOVERESIZE_MOVE
    constexpr uint32_t leftButton = 1;    // X11 button number
    if (event.format != 32 || event.type != HYPRATOMS.at("_NET_WM_MOVERESIZE") ||
        event.data.data32[2] != moveDirection || event.data.data32[3] != leftButton)
        return false;

    const auto window = Desktop::focusState()->window();
    if (!isWpsWindow(window) || window->backend().clientID().id != event.window)
        return false;

    if (wpsTitlebarPress && wpsTitlebarPress->window.lock() == window)
        return true; // A maximized title-bar press already waits for the motion threshold.

    const auto position = g_pInputManager->getMouseCoordsInternal();
    if (isMaximizedWpsTitlebar(window, position) && g_pInputManager->hasHeldButtons()) {
        // Some WPS windows send the X11 move message on press, before the pointer has moved.
        wpsTitlebarPress = WpsTitlebarPress{window, position};
        return true;
    }

    return beginWpsTitlebarDrag(window);
}

void handleX11ClientMessage(CXWM* xwm, xcb_client_message_event_t* event) {
    if (!startWpsTitlebarDrag(*event)) {
        using HandleMessage = void (*)(CXWM*, xcb_client_message_event_t*);
        reinterpret_cast<HandleMessage>(x11ClientMessageHook->m_original)(xwm, event);
    }
}

void handleX11Property(CXWM* xwm, xcb_property_notify_event_t* event) {
    using HandleProperty = void (*)(CXWM*, xcb_property_notify_event_t*);
    reinterpret_cast<HandleProperty>(x11PropertyHook->m_original)(xwm, event);
    if (event->atom != gtkFrameExtentsAtom)
        return;

    const auto tracked = std::ranges::find(trackedWindows, event->window, &TrackedWindow::x11Window);
    if (tracked == trackedWindows.end())
        return;
    const auto window = tracked->window.lock();
    if (!validMapped(window))
        return;

    const auto extents = event->state == XCB_PROPERTY_DELETE ? FrameExtents{} : readFrameExtents(event->window);
    if (extents != tracked->frameExtents) {
        tracked->frameExtents = extents;
        if (hasPopupTag(window))
            setAppPopupTag(window, true);
        g_pHyprRenderer->damageWindow(window, true);
    }
}

void trackWpsTitlebarButton(IPointer::SButtonEvent event, Event::SCallbackInfo& info) {
    wpsTitlebarPress.reset();
    if (info.cancelled || event.button != BTN_LEFT)
        return;

    if (event.state == WL_POINTER_BUTTON_STATE_PRESSED) {
        const auto surface = Desktop::View::CWLSurface::fromResource(g_pSeatManager->m_state.pointerFocus.lock());
        const auto pointed = surface ? Desktop::View::CWindow::fromView(surface->view()) : nullptr;
        if (!isWpsWindow(pointed))
            return;
        const auto position = g_pInputManager->getMouseCoordsInternal();
        const auto focused = Desktop::focusState()->window();
        if (isMaximizedWpsTitlebar(pointed, position))
            wpsTitlebarPress = WpsTitlebarPress{pointed, position};
        else if (focused != pointed && isMaximizedWpsTitlebar(focused, position))
            wpsTitlebarPress = WpsTitlebarPress{focused, position};
        return;
    }

    const auto window = wpsDragWindow.lock();
    wpsDragWindow.reset();
    if (const auto target = g_layoutManager->dragController()->target(); window && target && target->window() == window) {
        // End before the keybind manager handles the event so WPS gets its matching release.
        g_layoutManager->endDragTarget();
    }
}

void dragMaximizedWpsTitlebar(Vector2D position, Event::SCallbackInfo& info) {
    constexpr double dragThreshold = 8;
    if (info.cancelled || !wpsTitlebarPress ||
        position.distanceSq(wpsTitlebarPress->position) < dragThreshold * dragThreshold)
        return;

    const auto press = *wpsTitlebarPress;
    wpsTitlebarPress.reset();
    const auto window = press.window.lock();
    if (isWpsWindow(window) && Desktop::focusState()->window() == window &&
        Fullscreen::controller()->getFullscreenModes(window).internal == Fullscreen::FSMODE_MAXIMIZED)
        beginWpsTitlebarDrag(window, press.position);
}

void reportWaylandWindowState(const PHLWINDOW& window, bool maximized, bool floatingPopup) {
    if (!validMapped(window) || window->backend().isX11())
        return;

    const auto surface = window->backend().surface();
    if (!surface || !surface->client())
        return;

    struct WindowStateUpdate {
        const PHLWINDOW& window;
        bool maximized;
        bool floatingPopup;
    } update{window, maximized, floatingPopup};

    wl_client_for_each_resource(surface->client(), [](wl_resource* resource, void* data) {
        if (std::string_view(wl_resource_get_class(resource)) != "xdg_toplevel")
            return WL_ITERATOR_CONTINUE;
        const auto toplevel = CXDGToplevelResource::fromResource(resource);
        const auto& update = *static_cast<WindowStateUpdate*>(data);
        if (!toplevel || toplevel->m_window != update.window)
            return WL_ITERATOR_CONTINUE;

        // Hyprland 0.57.2 starts every xdg_toplevel with all four tiled edges.
        // GTK treats those edges as flush with the output and suppresses its dialog decorations.
        if (wl_resource_get_version(resource) >= 2) {
            constexpr std::array tiledEdges{
                XDG_TOPLEVEL_STATE_TILED_LEFT, XDG_TOPLEVEL_STATE_TILED_RIGHT,
                XDG_TOPLEVEL_STATE_TILED_TOP, XDG_TOPLEVEL_STATE_TILED_BOTTOM,
            };
            auto& states = toplevel->m_pendingApply.states;
            const auto previousSize = states.size();
            if (update.floatingPopup) {
                std::erase_if(states, [&tiledEdges](auto state) {
                    return std::ranges::find(tiledEdges, state) != tiledEdges.end();
                });
            } else {
                for (const auto edge : tiledEdges)
                    if (std::ranges::find(states, edge) == states.end())
                        states.push_back(edge);
            }
            if (states.size() != previousSize)
                toplevel->setSize(toplevel->m_pendingApply.size);
        }
        toplevel->setMaximized(update.maximized);
        return WL_ITERATOR_STOP;
    }, &update);
}

void syncWaylandWindowState(const PHLWINDOW& window) {
    if (!validMapped(window) || window->backend().isX11())
        return;

    // Hyprland marks every native Wayland toplevel as maximized at map time.
    const auto mode = Fullscreen::controller()->getFullscreenModes(window).internal;
    const bool floatingPopup = mode == Fullscreen::FSMODE_NONE && window->isFloating() && hasPopupTag(window);
    reportWaylandWindowState(window, Fullscreen::controller()->isFullscreen(window, Fullscreen::FSMODE_MAXIMIZED),
                            floatingPopup);
}

bool isAppPopup(const PHLWINDOW& window) {
    const auto& backend = window->backend();
    const auto traits = backend.traits();
    // SCX Manager reports its standalone Wayland main window as modal.
    if (!backend.isX11() && !traits.transient && !traits.overrideRedirect &&
        window->metadata().initialAppID() == "org.cachyos.scx-manager")
        return false;

    // Synology Drive's main dialog is transient for an unmapped Qt client leader.
    if (backend.isX11() && !traits.overrideRedirect && g_pXWayland && g_pXWayland->m_wm &&
        window->metadata().initialAppID() == "cloud-drive-ui" && window->metadata().initialTitle() == "Synology Drive Client") {
        const auto surface = lookupX11Surface(g_pXWayland->m_wm.get(), backend.clientID().id);
        if (surface) {
            const auto parent = surface->m_parent.lock();
            if (!parent || !parent->m_mapped)
                return false;
        }
    }

    if (traits.modal || traits.transient || traits.overrideRedirect || traits.suggestsNoBorder)
        return true;

    if (!backend.isX11() || !g_pXWayland || !g_pXWayland->m_wm)
        return false;

    const auto surface = lookupX11Surface(g_pXWayland->m_wm.get(), backend.clientID().id);
    if (!surface)
        return false;

    const std::array popupTypes{
        HYPRATOMS.at("_NET_WM_WINDOW_TYPE_DIALOG"),
        HYPRATOMS.at("_NET_WM_WINDOW_TYPE_UTILITY"),
        HYPRATOMS.at("_NET_WM_WINDOW_TYPE_TOOLBAR"),
    };
    return surface->m_parent || surface->m_role.contains("task_dialog") || surface->m_role.contains("pop-up") ||
        std::ranges::any_of(surface->m_atoms, [&popupTypes](const auto atom) {
            return std::ranges::find(popupTypes, atom) != popupTypes.end();
        });
}

bool usesQtWaylandWidgets(pid_t pid) {
    if (pid <= 0)
        return false;

    std::ifstream maps("/proc/" + std::to_string(pid) + "/maps");
    std::array<bool, 2> widgets{}, wayland{};
    for (std::string line; std::getline(maps, line);) {
        const auto slash = line.rfind('/');
        if (slash == std::string::npos)
            continue;
        auto name = std::string_view(line).substr(slash + 1);
        name = name.substr(0, name.find(' '));
        const auto library = [name](std::string_view stem) {
            return name.starts_with(stem) && (name.size() == stem.size() || name[stem.size()] == '.');
        };
        widgets[0] |= library("libQt5Widgets.so");
        widgets[1] |= library("libQt6Widgets.so");
        wayland[0] |= library("libQt5WaylandClient.so");
        wayland[1] |= library("libQt6WaylandClient.so");
        if ((widgets[0] && wayland[0]) || (widgets[1] && wayland[1]))
            return true;
    }
    return false;
}

bool isQtWidgetsClient(const PHLWINDOW& window) {
    const auto tracked = std::ranges::find_if(trackedWindows, [&window](const TrackedWindow& item) { return item.window == window; });
    if (tracked == trackedWindows.end())
        return false;
    if (!tracked->qtWidgetsClient.has_value())
        tracked->qtWidgetsClient = usesQtWaylandWidgets(window->backend().pid());
    return *tracked->qtWidgetsClient;
}

bool hasFramablePopupGeometry(const PHLWINDOW& window) {
    const auto& backend = window->backend();
    const auto traits = backend.traits();
    if (backend.isX11() || !traits.transient || traits.overrideRedirect || !traits.wantsFocus ||
        !window->isFloating() || Fullscreen::controller()->getFullscreenModes(window).internal != Fullscreen::FSMODE_NONE)
        return false;

    const auto& app = window->metadata().initialAppID();
    // These apps retain the unframed path until their own dialogs have been verified.
    if (app == "co.hyprlab.Hylki" || app == "wechat" || app == "com.tencent.WeChat" ||
        app == "com.tencent.wechat" || isWpsApp(app) || app == "wps-office" || app == "com.kingsoft.wpsoffice")
        return false;

    const auto surface = backend.surface();
    const auto body = backend.geometry().box;
    if (!surface || surface->hasVisibleSubsurface() || body.w < 120 || body.h < 64)
        return false;

    const auto& state = surface->m_current;
    if (body.pos() == Vector2D{} && body.size() == state.size && state.transform == WL_OUTPUT_TRANSFORM_NORMAL) {
        // The verified Qt Widgets dialogs fill the surface. Round the original edges without insetting them.
        return CRegion(body).subtract(state.opaque).empty() &&
            CRegion(body).subtract(state.effectiveInputRegion()).empty() && isQtWidgetsClient(window);
    }

    if (!hasInsetGeometry(window, surface, body) || state.inputIsInfinite || state.opaque.empty())
        return false;

    // Require the independently reported geometry, finite resize region and opaque body to agree.
    // GTK 3 and GTK 4 add a 10 or 12 logical-pixel resize band around the content rectangle.
    auto input = state.effectiveInputRegion();
    const auto hit = input.getExtents();
    const auto grip = body.x - hit.x;
    if ((grip != 10 && grip != 12) || hit.y != body.y - grip ||
        hit.w != body.w + 2 * grip || hit.h != body.h + 2 * grip || !CRegion(hit).subtract(input).empty())
        return false;

    const auto opaque = state.opaque.copy().getExtents();
    const auto sideInset = opaque.x - body.x;
    if (sideInset < 0 || sideInset > 16 || opaque.w != body.w - 2 * sideInset || opaque.y != body.y || opaque.h != body.h)
        return false;

    return CRegion(body.x + 16, body.y + 16, body.w - 32, body.h - 32).subtract(state.opaque).empty();
}

bool hasOpaquePopupBody(const PHLWINDOW& window, bool framed) {
    const auto& backend = window->backend();
    if (!window->isFloating() || backend.traits().overrideRedirect ||
        Fullscreen::controller()->getFullscreenModes(window).internal != Fullscreen::FSMODE_NONE)
        return false;

    const auto surface = backend.surface();
    if (!surface || surface->hasVisibleSubsurface())
        return false;
    const auto& state = surface->m_current;
    if (!state.texture || state.transform != WL_OUTPUT_TRANSFORM_NORMAL || state.size.x <= 0 || state.size.y <= 0)
        return false;

    const CBox fullSurface{{}, state.size};
    auto body = fullSurface;
    if (backend.isX11()) {
        const auto tracked = std::ranges::find_if(trackedWindows, [&window](const TrackedWindow& item) { return item.window == window; });
        if (tracked == trackedWindows.end() || tracked->frameExtents != FrameExtents{})
            return false;
    } else {
        body = backend.geometry().box;
        if (!framed && body != fullSurface)
            return false;
    }

    // Preserve client shapes when opacity or input leaves any part of the visible rectangle uncovered.
    const bool opaque = state.texture->m_opaque || CRegion(body).subtract(state.opaque).empty();
    return opaque && CRegion(body).subtract(state.effectiveInputRegion()).empty();
}

void setAppPopupTag(const PHLWINDOW& window, bool popup) {
    auto& rules = *window->m_ruleApplicator;
    const bool framed = popup && hasFramablePopupGeometry(window);
    const auto updateTag = [&](const std::string& name, bool enabled) {
        return rules.m_tagKeeper.isTagged(name, true) != enabled &&
            rules.m_tagKeeper.applyTag((enabled ? "+" : "-") + name);
    };
    const bool plainChanged = updateTag(appPopupTag, popup && !framed);
    const bool framedChanged = updateTag(framedPopupTag, framed);
    const bool opaqueChanged = updateTag(opaquePopupTag, popup && hasOpaquePopupBody(window, framed));
    if (plainChanged || framedChanged || opaqueChanged)
        rules.propertiesChanged(Desktop::Rule::RULE_PROP_TAG);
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
    const auto refreshPopup = [weakWindow](const auto&) {
        if (const auto target = weakWindow.lock(); validMapped(target)) {
            setAppPopupTag(target, isAppPopup(target));
            syncWaylandWindowState(target);
        }
    };
    auto popupTraits = window->backend().m_events.traitsChanged.listen(refreshPopup);
    auto popupMetadata = window->backend().m_events.metadataChanged.listen(refreshPopup);
    auto popupCommit = window->backend().m_events.commit.listen([weakWindow](bool) {
        if (const auto target = weakWindow.lock(); validMapped(target) && hasPopupTag(target))
            setAppPopupTag(target, true);
    });
    auto& tracked = trackedWindows.emplace_back(weakWindow, std::move(stateRequest), std::move(popupTraits),
        std::move(popupMetadata), std::move(popupCommit), std::nullopt);
    if (window->backend().isX11() && !window->backend().traits().overrideRedirect) {
        tracked.x11Window = window->backend().clientID().id;
        tracked.frameExtents = readFrameExtents(tracked.x11Window);
    }
    setAppPopupTag(window, isAppPopup(window));
    syncWaylandWindowState(window);
}

}

APICALL EXPORT std::string PLUGIN_API_VERSION() {
    return HYPRLAND_API_VERSION;
}

APICALL EXPORT PLUGIN_DESCRIPTION_INFO PLUGIN_INIT(HANDLE handle) {
    if (std::string_view(__hyprland_api_get_hash()) != __hyprland_api_get_client_hash())
        throw std::runtime_error("Native Window Controls: Hyprland ABI mismatch");

    // Exact symbols from the compositor build checked above.
    lookupX11Surface = reinterpret_cast<LookupX11Surface>(dlsym(RTLD_DEFAULT, "_ZN4CXWM12windowForXIDEj"));
    if (!lookupX11Surface)
        throw std::runtime_error("Native Window Controls: X11 window lookup unavailable");

    geometryUVHook = installHook(handle,
        "_ZN6Render16IElementRenderer21calculateUVForSurfaceERNS_14CRenderContextEN9Hyprutils6Memory14CSharedPointerIN7Desktop4View7CWindowEEENS5_I18CWLSurfaceResourceEENS5_IN7Monitor8CMonitorEEEbRKNS3_4Math8Vector2DESI_b",
        reinterpret_cast<const void*>(croppedWindowUV));
    geometryHitHook = installHook(handle,
        "_ZNK7Desktop14CViewHitTester15windowSurfaceAtERKN9Hyprutils4Math8Vector2DENS1_6Memory14CSharedPointerINS_4View7CWindowEEERS3_",
        reinterpret_cast<const void*>(insetWindowSurfaceAt));
    floatingBoundsHook = installHook(handle,
        "_ZN6Layout8Floating25CDefaultFloatingAlgorithm16fitBoxInWorkAreaERKN9Hyprutils4Math4CBoxENS2_6Memory14CSharedPointerINS_7ITargetEEEb",
        reinterpret_cast<const void*>(fitFloatingBox));
    fullscreenModeHook = installHook(handle,
        "_ZN10Fullscreen21CFullscreenController17setFullscreenModeEN9Hyprutils6Memory14CSharedPointerIN7Desktop4View7CWindowEEESt8optionalINS_15eFullscreenModeEESA_S8_IbENS_26eFullscreenMutationContextE",
        reinterpret_cast<const void*>(keepFloatingMaximized));
    surfaceBoxHook = installHook(handle,
        "_ZN19CSurfacePassElement9getTexBoxEv", reinterpret_cast<const void*>(surfaceBox));
    borderHook = installHook(handle,
        "_ZN6Render2GL18CGLElementRenderer4drawERNS_14CRenderContextEN9Hyprutils6Memory12CWeakPointerI18CBorderPassElementEERKNS4_4Math7CRegionE",
        reinterpret_cast<const void*>(drawWindowBorder));
    x11PropertyHook = installHook(handle,
        "_ZN4CXWM20handlePropertyNotifyEP27xcb_property_notify_event_t", reinterpret_cast<const void*>(handleX11Property));
    x11ClientMessageHook = installHook(handle,
        "_ZN4CXWM19handleClientMessageEP26xcb_client_message_event_t", reinterpret_cast<const void*>(handleX11ClientMessage));
    wpsMouseButton = Event::bus()->m_events.input.mouse.button.listen(trackWpsTitlebarButton);
    wpsMouseMove = Event::bus()->m_events.input.mouse.move.listen(dragMaximizedWpsTitlebar);
    windowOpened = Event::bus()->m_events.window.open.listen(trackWindow);
    const auto refreshWindowState = [](const PHLWINDOW& window) {
        if (validMapped(window) && hasPopupTag(window))
            setAppPopupTag(window, true);
        syncWaylandWindowState(window);
    };
    fullscreenChanged = Event::bus()->m_events.window.fullscreen.listen(refreshWindowState);
    floatingChanged = Event::bus()->m_events.window.floating.listen(refreshWindowState);
    windowClosed = Event::bus()->m_events.window.close.listen([](const PHLWINDOW& window) {
        std::erase_if(trackedWindows, [&window](const TrackedWindow& tracked) {
            return !tracked.window || tracked.window == window;
        });
    });
    for (const auto& window : Desktop::windowState()->windows())
        trackWindow(window);

    if (HyprlandAPI::addLuaFunction(handle, "native_window_controls", "slide_minimize", startMinimizeAnimation)) {
        minimizeTimer = makeShared<CEventLoopTimer>(std::nullopt, [](SP<CEventLoopTimer>, void*) { clearMinimizeAnimation(); }, nullptr);
        g_pEventLoopManager->addTimer(minimizeTimer);
        minimizeRender = Event::bus()->m_events.render.stage.listen(renderMinimizeAnimation);
    }

    return {"native-window-controls", "Native window controls and geometry.", "Local configuration", "1.20"};
}

APICALL EXPORT void PLUGIN_EXIT() {
    minimizeRender.reset();
    if (minimizeTimer) {
        g_pEventLoopManager->removeTimer(minimizeTimer);
        minimizeTimer.reset();
    }
    clearMinimizeAnimation();
    if (genieShader) {
        if (const auto gl = g_pHyprRenderer->glBackend())
            gl->makeEGLCurrent();
        genieShader.reset();
    }
    genieShaderAttempted = false;
    windowOpened.reset();
    windowClosed.reset();
    fullscreenChanged.reset();
    floatingChanged.reset();
    wpsMouseMove.reset();
    wpsMouseButton.reset();
    wpsTitlebarPress.reset();
    wpsDragWindow.reset();
    x11ClientMessageHook->unhook();
    x11PropertyHook->unhook();
    borderHook->unhook();
    surfaceBoxHook->unhook();
    fullscreenModeHook->unhook();
    floatingBoundsHook->unhook();
    geometryHitHook->unhook();
    geometryUVHook->unhook();
    for (auto& tracked : trackedWindows) {
        tracked.popupCommit.reset();
        tracked.popupTraits.reset();
        tracked.popupMetadata.reset();
        if (const auto window = tracked.window.lock()) {
            setAppPopupTag(window, false);
            reportWaylandWindowState(window, true, false);
        }
    }
    trackedWindows.clear();
    frameConnection.reset();
    gtkFrameExtentsAtom = XCB_ATOM_NONE;
}
