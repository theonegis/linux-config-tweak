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
	hl.exec_cmd('qs --no-duplicate --path "${XDG_CONFIG_HOME:-$HOME/.config}/hypr/startup-wallpaper.qml"')
	local command = "dbus-update-activation-environment --systemd --all"
	if not os.getenv("HYPRLAND_NO_SD_TARGET") then
		command = command .. "; systemctl --user start hyprland-session.target"
	end
	hl.exec_cmd(command)
end)
-- DMS_STARTUP_END

-- Clear the console buffer before the compositor returns the VT to text mode.
hl.on("hyprland.shutdown", function()
	if not os.getenv("XDG_VTNR") then
		return
	end
	local tty = io.open("/dev/tty", "w")
	if tty then
		tty:write("\27[H\27[2J\27[3J")
		tty:close()
	end
end)

hl.config({
	input = {
		-- empty inherits XKB_DEFAULT_LAYOUT (libxkbcommon), falls back to "us"
		kb_layout = "",
		numlock_by_default = true,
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
hl.curve("window_arrive", { type = "bezier", points = { { 0.20, 0.65 }, { 0.30, 1.00 } } })
hl.curve("window_glide", { type = "bezier", points = { { 0.20, 0.76 }, { 0.26, 1.00 } } })

hl.config({ decoration = { dim_inactive = true, dim_strength = 0.08 } })
hl.animation({ leaf = "windowsIn", enabled = true, speed = 1.5, bezier = "window_arrive", style = "slide top" })
hl.animation({ leaf = "windowsOut", enabled = true, speed = 1.5, bezier = "linear", style = "slide bottom" })
hl.animation({ leaf = "windowsMove", enabled = true, speed = 1.2, bezier = "window_arrive" })
hl.animation({ leaf = "fade", enabled = true, speed = 2.6, bezier = "window_glide" })
hl.animation({ leaf = "fadeIn", enabled = true, speed = 1.5, bezier = "window_glide" })
hl.animation({ leaf = "fadeOut", enabled = true, speed = 1.5, bezier = "linear" })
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
hl.layer_rule({ match = { namespace = "^(quickshell|startup-wallpaper)$" }, no_anim = true })
hl.layer_rule({ match = { namespace = "^dms:.*" }, no_anim = true })

require("dms.colors")
require("dms.outputs")
require("dms.layout")
require("dms.cursor")
require("dms.input")
require("dms.binds")

-- Apply these after the DMS layout, input, and cursor defaults.
hl.config({
	input = {
		follow_mouse = 0,
		swallow_focus_click = false,
		float_switch_override_focus = 0,
		focus_on_close = 2,
	},
	misc = { mouse_move_focuses_monitor = false },
	group = {
		auto_group = false,
		drag_into_group = 2, -- Dropping onto a group bar is an explicit grouping action.
	},
	general = {
		border_size = 1,
		float_gaps = -1, -- Follow the configured tiled outer gaps.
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

hl.unbind("SUPER + W")
hl.bind("SUPER + W", hl.dsp.window.close(), { description = "Close window" })
hl.bind("ALT + F4", hl.dsp.window.close(), { description = "Close window" })
hl.bind("SUPER + ALT + W", hl.dsp.group.toggle(), { description = "Toggle window group" })
hl.bind("SUPER + ALT + C", hl.dsp.window.center(), { description = "Center window" })

-- The stock shortcut sends a window to the scratchpad. Its companion keys are screenshots here.
hl.unbind("SUPER + SHIFT + S")
for _, binding in ipairs({
	{ "R", "togglesplit", "Toggle tiled split" },
	{ "bracketleft", "preselect l", "Select left split for next tile" },
	{ "bracketright", "preselect r", "Select right split for next tile" },
}) do
	local key, message, description = table.unpack(binding)
	local shortcut = "SUPER + " .. key
	local dispatch = hl.dsp.layout(message)
	hl.unbind(shortcut)
	hl.bind(shortcut, function()
		local window = hl.get_active_window()
		if window and not window.floating and window.fullscreen == 0 then
			hl.dispatch(dispatch)
		end
	end, { description = description })
end

require("dms.binds-user")
require("dms.windowrules")
require("desktop-shortcuts")
require("window-controls")

require("window-placement")

hl.window_rule({
    name = "firefox-no-outer-border",
    match = { class = "^firefox$" },
    border_size = 0,
})
