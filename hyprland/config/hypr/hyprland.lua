-- Hyprland configuration (Lua) — https://wiki.hypr.land/configuring/

-- Use the matching platform theme for both Qt generations.
hl.env("QT_QPA_PLATFORMTHEME", "qt6ct:qt5ct")
local qt5_plugins = (os.getenv("XDG_DATA_HOME") or os.getenv("HOME") .. "/.local/share") .. "/qt5ct/plugins"
local qt_plugin_path = os.getenv("QT_PLUGIN_PATH") or ""
if not (":" .. qt_plugin_path .. ":"):find(":" .. qt5_plugins .. ":", 1, true) then
	hl.env("QT_PLUGIN_PATH", qt5_plugins .. (qt_plugin_path == "" and "" or ":" .. qt_plugin_path))
end

-- DMS_STARTUP_BEGIN
hl.on("hyprland.start", function()
	hl.exec_cmd("dbus-update-activation-environment --systemd --all")
	if not os.getenv("HYPRLAND_NO_SD_TARGET") then
		hl.exec_cmd("systemctl --user start hyprland-session.target")
	end
end)
-- DMS_STARTUP_END

hl.config({
	input = {
		-- empty inherits XKB_DEFAULT_LAYOUT (libxkbcommon), falls back to "us"
		kb_layout = "",
		numlock_by_default = true,
		follow_mouse = 0,
		float_switch_override_focus = 0,
		focus_on_close = 2,
		-- dms/input.lua is required later and wins per key
		touchpad = {
			tap_to_click = true,
			natural_scroll = true,
		},
	},
	general = {
		gaps_in = 5,
		gaps_out = 5,
		border_size = 2,
		layout = "dwindle",
	},
	decoration = {
		rounding = 12,
		active_opacity = 1.0,
		inactive_opacity = 1.0,
		shadow = {
			enabled = true,
			range = 30,
			render_power = 4,
			offset = "0 5",
			color = "rgba(00000070)",
		},
	},
	misc = {
		disable_hyprland_logo = true,
		disable_splash_rendering = true,
	},
	dwindle = {
		preserve_split = true,
	},
	master = {
		mfact = 0.5,
	},
})

-- Window and workspace transitions.
hl.curve("window_arrive", { type = "bezier", points = { { 0.18, 0.82 }, { 0.30, 1.14 } } })
hl.curve("window_glide", { type = "bezier", points = { { 0.20, 0.76 }, { 0.26, 1.00 } } })
hl.curve("window_leave", { type = "bezier", points = { { 0.33, 0.08 }, { 0.62, 0.50 } } })

hl.config({ decoration = { dim_inactive = true, dim_strength = 0.08 } })
hl.animation({ leaf = "windowsIn", enabled = true, speed = 3.9, bezier = "window_arrive", style = "popin 92%" })
hl.animation({ leaf = "windowsOut", enabled = true, speed = 3.2, bezier = "window_leave", style = "popin 90%" })
hl.animation({ leaf = "windowsMove", enabled = true, speed = 3.5, bezier = "window_glide" })
hl.animation({ leaf = "fade", enabled = true, speed = 2.6, bezier = "window_glide" })
hl.animation({ leaf = "fadeIn", enabled = true, speed = 2.8, bezier = "window_glide" })
hl.animation({ leaf = "fadeOut", enabled = true, speed = 2.7, bezier = "window_leave" })
hl.animation({ leaf = "fadeDim", enabled = true, speed = 2.2, bezier = "window_glide" })
hl.animation({ leaf = "border", enabled = true, speed = 2.2, bezier = "window_glide" })
hl.animation({ leaf = "workspaces", enabled = true, speed = 3.6, bezier = "window_glide", style = "slidefade 18%" })
hl.animation({ leaf = "specialWorkspace", enabled = true, speed = 2.5, bezier = "window_glide", style = "fade" })
hl.layer_rule({
	match = { namespace = "^window-thumbnails$" },
	no_anim = true,
	blur = true,
	-- The translucent curtain stays below this threshold so only the panel blurs the background.
	ignore_alpha = 0.70,
})

-- New windows float by default. Super+Shift+T can still tile a window.
hl.window_rule({ match = { class = ".*" }, float = true })
hl.window_rule({ match = { class = "^(org\\.gnome\\.)" }, rounding = 12 })
hl.window_rule({
	match = { class = "^(steam)$", title = "^(notificationtoasts)" },
	no_initial_focus = true,
	pin = true,
})
hl.layer_rule({ match = { namespace = "^(quickshell)$" }, no_anim = true })
hl.layer_rule({ match = { namespace = "^dms:.*" }, no_anim = true })

require("dms.colors")
require("dms.outputs")
require("dms.layout")
require("dms.cursor")
require("dms.input")
require("dms.binds")

-- Apply these after the DMS layout and cursor defaults.
hl.config({
	general = {
		border_size = 1,
		col = {
			active_border = "rgb(316b53)",
			inactive_border = "rgb(8d978a)",
		},
		resize_on_border = true,
		extend_border_grab_area = 8,
		snap = { enabled = true, monitor_gap = 8, window_gap = 8 },
	},
	decoration = { rounding_power = 3.2 },
	cursor = { no_warps = true },
	-- Keep XWayland buffers at their native pixel size on the HiDPI display.
	xwayland = { force_zero_scaling = true },
})

hl.layer_rule({
	match = { namespace = "^dms:dock$" },
	blur = true,
	ignore_alpha = 0.2,
})

local function cycle_windows(forward)
	return function()
		hl.dispatch(hl.dsp.window.cycle_next({ next = forward }))
		hl.dispatch(hl.dsp.window.alter_zorder({ mode = "top" }))
	end
end

-- Keep the DMS workspace overview on Super+O.
hl.unbind("SUPER + TAB")
hl.bind("SUPER + TAB", cycle_windows(true), { description = "Next window" })
hl.bind("SUPER + SHIFT + TAB", cycle_windows(false), { description = "Previous window" })
hl.bind("ALT + TAB", cycle_windows(true), { description = "Next window" })
hl.bind("ALT + SHIFT + TAB", cycle_windows(false), { description = "Previous window" })

hl.unbind("SUPER + W")
hl.bind("SUPER + W", hl.dsp.window.close(), { description = "Close window" })
hl.bind("ALT + F4", hl.dsp.window.close(), { description = "Close window" })
hl.bind("SUPER + ALT + W", hl.dsp.group.toggle(), { description = "Toggle window group" })
hl.bind("SUPER + ALT + C", hl.dsp.window.center(), { description = "Center window" })

require("dms.binds-user")
require("dms.windowrules")
require("desktop-shortcuts")
require("window-controls")

require("window-placement")

-- Use square corners and no compositor border when maximized.
hl.window_rule({
    match = { fullscreen_state_internal = 1 },
    rounding = 0,
	border_size = 0,
})

hl.window_rule({
    name = "firefox-no-outer-border",
    match = { class = "^firefox$" },
    border_size = 0,
})
