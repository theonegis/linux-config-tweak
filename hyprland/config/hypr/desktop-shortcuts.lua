local window_actions = require("window-actions")
local minimized_prefix = window_actions.minimized_prefix

local function quit_focused_app()
	local focused = hl.get_active_window()
	if not focused then
		return
	end

	local app_id = focused.initial_class
	if not app_id or app_id == "" then
		hl.dispatch(hl.dsp.window.close())
		return
	end

	for _, window in ipairs(hl.get_windows()) do
		if window.initial_class == app_id then
			hl.dispatch(hl.dsp.window.close({ window = "address:" .. window.address }))
		end
	end
end

local function minimize_focused_window()
	window_actions.minimize()
end

hl.on("window.minimize", function(window, minimizing)
	if minimizing and window then
		local selector = "address:" .. window.address
		hl.timer(function()
			local target = hl.get_window(selector)
			if target then
				window_actions.minimize(target)
			end
		end, { timeout = 1, type = "oneshot" })
	end
end)

hl.on("window.active", function(window)
	if not window or not window.workspace then
		return
	end

	local address = window.address
	local minimized_workspace = minimized_prefix .. address
	if window.workspace.addressable_name ~= minimized_workspace then
		if window.floating or window.fullscreen == 1 then
			hl.timer(function()
				local focused = hl.get_active_window()
				if focused and focused.address == address then
					window_actions.present(focused)
				end
			end, { timeout = 1, type = "oneshot" })
		end
		return
	end

	-- Let the dock's workspace activation settle before returning the window.
	hl.timer(function()
		local focused = hl.get_active_window()
		if focused and focused.address == address and focused.workspace
			and focused.workspace.addressable_name == minimized_workspace then
			window_actions.activate("address:" .. address)
		end
	end, { timeout = 30, type = "oneshot" })
end)

local function bind(key, dispatcher, description)
	local shortcut = "SUPER + " .. key
	hl.unbind(shortcut)
	hl.bind(shortcut, dispatcher, { description = description })
end

local open_apps_command = 'bash "${XDG_CONFIG_HOME:-$HOME/.config}/hypr/open-apps.sh"'

hl.on("hyprland.start", function()
	hl.exec_cmd(open_apps_command .. " --prepare")
end)

local icon_switch_pending = false
local function select_window_icon(direction)
	return function()
		icon_switch_pending = true
		hl.dispatch(hl.dsp.event("window-icons:" .. direction))
	end
end

hl.unbind("ALT + TAB")
hl.unbind("ALT + SHIFT + TAB")
hl.bind("ALT + TAB", select_window_icon("next"), { description = "Next window icon" })
hl.bind("ALT + SHIFT + TAB", select_window_icon("previous"), { description = "Previous window icon" })

local stack_switch_pending = false
local function select_window_preview(direction)
	return function()
		stack_switch_pending = true
		-- Use the same socket for steps and confirmation to keep fast key presses ordered.
		hl.dispatch(hl.dsp.event("window-stack:" .. direction))
	end
end

bind("TAB", select_window_preview("next"), "Next window preview")
bind("SHIFT + TAB", select_window_preview("previous"), "Previous window preview")

-- XKB keycodes on the evdev keyboard map.
local other_alt_by_keycode = { [64] = "Alt_R", [108] = "Alt_L" }
local other_super_by_keycode = { [133] = "Super_R", [134] = "Super_L" }
hl.on("input.keyboard.key", function(keycode, _, state)
	if state ~= 0 then
		return
	end
	local other_alt = other_alt_by_keycode[keycode]
	if icon_switch_pending and other_alt and not hl.is_key_down(other_alt) then
		icon_switch_pending = false
		hl.dispatch(hl.dsp.event("window-icons:confirm"))
	end
	local other_super = other_super_by_keycode[keycode]
	if stack_switch_pending and other_super and not hl.is_key_down(other_super) then
		stack_switch_pending = false
		hl.dispatch(hl.dsp.event("window-stack:confirm"))
	end
end)
bind("A", hl.dsp.exec_cmd("dms ipc call hypr toggleOverview"), "Workspace overview")
bind("O", hl.dsp.window.center(), "Center window")
bind("CTRL + F", hl.dsp.window.float({ action = "toggle" }), "Toggle window floating")
bind("space", hl.dsp.exec_cmd("dms ipc call spotlight toggle"), "Spotlight search")
bind("Slash", hl.dsp.exec_cmd([[/usr/bin/python3 "${XDG_DATA_HOME:-$HOME/.local/share}/linux-config-tweak/show-desktop-shortcuts.py" hyprland]]), "Show custom shortcuts")
bind("Q", quit_focused_app, "Quit focused app")
bind("M", hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle" }), "Maximize or restore window")
bind("H", minimize_focused_window, "Minimize window to dock")
bind("D", window_actions.toggle_desktop, "Show desktop or restore windows")
bind("I", hl.dsp.exec_cmd("dms ipc call settings focusOrToggle"), "Dux Settings")
bind("Return", hl.dsp.exec_cmd("gtk-launch dev.warp.Warp"), "Open Warp")
bind("K", hl.dsp.exec_cmd("gtk-launch kitty"), "Open Kitty")
bind("E", hl.dsp.exec_cmd("gtk-launch dev.duxlabs.files"), "Open Dux Files")
local screenshot_region = [[helper="${XDG_DATA_HOME:-$HOME/.local/share}/dms/screenshot-hidpi"; if [ -x "$helper" ]; then exec "$helper" screenshot region; fi; exec dms screenshot region]]
bind("S", hl.dsp.exec_cmd(screenshot_region), "Screenshot: select region")
hl.unbind("Print")
hl.bind("Print", hl.dsp.exec_cmd(screenshot_region), { description = "Screenshot: select region" })
bind("SHIFT + S", hl.dsp.exec_cmd("dms screenshot full"), "Screenshot: full screen")
bind("CTRL + S", hl.dsp.exec_cmd("dms screenshot window"), "Screenshot: focused window")
hl.unbind("SUPER + T")
bind("B", hl.dsp.exec_cmd("google-chrome-stable"), "Open Google Chrome")
bind("G", hl.dsp.exec_cmd("gtk-launch chatgpt"), "Open ChatGPT")
bind("C", hl.dsp.exec_cmd([[command -v code >/dev/null 2>&1 && exec code; dms ipc call toast error "VS Code is not installed"]]), "Open VS Code")

hl.window_rule({
	match = { class = "^io[.]github[.]theonegis[.]DesktopShortcuts[.]Hyprland$" },
	float = true,
	center = true,
})

hl.config({
	input = { touchpad = { drag_3fg = 1 } },
	gestures = { workspace_swipe_invert = false },
})

-- Reserve three fingers for libinput drag and move Dux's workspace gesture to four.
hl.gesture({ fingers = 3, direction = "horizontal", action = "unset" })
hl.gesture({ fingers = 4, direction = "horizontal", action = "workspace" })
hl.gesture({
	fingers = 4,
	direction = "up",
	action = function()
		hl.exec_cmd(open_apps_command)
	end,
})
hl.gesture({
	fingers = 4,
	direction = "down",
	action = function()
		hl.exec_cmd(open_apps_command .. " --close")
		for _, window in ipairs(hl.get_windows()) do
			window_actions.minimize(window, false)
		end
	end,
})

-- A title-bar press can otherwise drag a maximized ChatGPT window out of place.
hl.window_rule({
	match = { class = "^chatgpt$", fullscreen_state_internal = 1 },
	no_xdg_drags = true,
})

local chatgpt_press
local chatgpt_click

local function points_are_close(first, second)
	return math.abs(first.x - second.x) <= 6 and math.abs(first.y - second.y) <= 6
end

hl.bind("mouse:272", function()
	chatgpt_press = hl.get_cursor_pos()
end, { non_consuming = true })

hl.bind("mouse:272", function()
	local press = chatgpt_press
	chatgpt_press = nil
	local previous = chatgpt_click
	chatgpt_click = nil

	local window = hl.get_active_window()
	local position = hl.get_cursor_pos()
	if not press or not window or window.initial_class ~= "chatgpt" or window.fullscreen > 1
		or not points_are_close(press, position) then
		return
	end

	-- The center of ChatGPT's Electron title bar is clear of menus and window controls.
	local x, y = position.x - window.at.x, position.y - window.at.y
	if x < 320 or x > window.size.x - 120 or y < 3 or y > 32 then
		return
	end

	local address, mode = window.address, window.fullscreen
	if previous and previous.address == address and points_are_close(previous.position, position) then
		if previous.mode == mode then
			-- Allow the app to process the click first and avoid toggling twice.
			hl.timer(function()
				local focused = hl.get_active_window()
				if focused and focused.address == address and focused.fullscreen == mode then
					hl.dispatch(hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle" }))
				end
			end, { timeout = 30, type = "oneshot" })
		end
		return
	end

	local click = { address = address, mode = mode, position = position }
	chatgpt_click = click
	hl.timer(function()
		if chatgpt_click == click then
			chatgpt_click = nil
		end
	end, { timeout = 400, type = "oneshot" })
end, { non_consuming = true, release = true, description = "ChatGPT title-bar double-click" })
