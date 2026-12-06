local config_home = os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")
local state_path = config_home .. "/hypr/window-geometry.tsv"
local saved = {}
local last_floating = {}
local login_windows = {}
local monitor_areas = {}

hl.config({ misc = { float_force_onscreen = 0, new_float_force_onscreen = 2 } })

-- These clients use the same app ID for their main window and their fixed-size
-- sign-in or startup windows. Include legacy sizes saved with XWayland scaling.
local auxiliary_sizes = {
	wechat = { ["280x380"] = true, ["300x106"] = true },
	QQ = { ["320x460"] = true, ["160x230"] = true },
	wemeetapp = { ["322x322"] = true, ["377x542"] = true, ["377x669"] = true, ["188x334"] = true },
}

local function is_auxiliary_size(app, width, height)
	local sizes = auxiliary_sizes[app]
	return sizes and sizes[string.format("%dx%d", math.floor(width + 0.5), math.floor(height + 0.5))]
end

local file = io.open(state_path, "r")
if file then
	for line in file:lines() do
		local values, monitor_relative = line:gsub("\tmonitor$", "")
		local app, x, y, width, height = values:match("^([^\t]+)\t(-?%d+)\t(-?%d+)\t(%d+)\t(%d+)$")
		width, height = tonumber(width), tonumber(height)
		if app and width > 0 and height > 0 and not is_auxiliary_size(app, width, height) then
			saved[app] = {
				x = tonumber(x), y = tonumber(y), width = width, height = height,
				legacy = monitor_relative == 0,
			}
		end
	end
	file:close()
end

local function write_state()
	local temp_path = state_path .. ".tmp"
	local output = io.open(temp_path, "w")
	if not output then
		return
	end
	local apps = {}
	for app in pairs(saved) do
		table.insert(apps, app)
	end
	table.sort(apps)
	for _, app in ipairs(apps) do
		local box = saved[app]
		local suffix = box.legacy and "" or "\tmonitor"
		if not output:write(string.format("%s\t%d\t%d\t%d\t%d%s\n", app, box.x, box.y, box.width, box.height, suffix)) then
			output:close()
			os.remove(temp_path)
			return
		end
	end
	if output:close() then
		os.rename(temp_path, state_path)
	end
end

local function monitor_size(monitor)
	local width, height = monitor.width / monitor.scale, monitor.height / monitor.scale
	if monitor.transform % 2 == 1 then
		return height, width
	end
	return width, height
end

local function work_area(monitor)
	local reserved = monitor.reserved
	local width, height = monitor_size(monitor)
	return {
		x = math.ceil(monitor.x + reserved.left + 8),
		y = math.ceil(monitor.y + reserved.top + 8),
		right = math.floor(monitor.x + width - reserved.right - 8),
		bottom = math.floor(monitor.y + height - reserved.bottom - 8),
	}
end

local function move_floating_window(dx, dy)
	local window = hl.get_active_window()
	if not window or not window.floating or window.fullscreen ~= 0 or not window.monitor or
		not window.workspace or window.workspace.special then
		return
	end
	local area = work_area(window.monitor)
	local at, size = window.at, window.size
	local x = dx == 0 and at.x or math.max(area.x, math.min(at.x + dx, area.right - size.x))
	local y = dy == 0 and at.y or math.max(area.y, math.min(at.y + dy, area.bottom - size.y))
	if x ~= at.x or y ~= at.y then
		hl.dispatch(hl.dsp.window.move({ window = "address:" .. window.address, x = x, y = y, relative = false }))
	end
end

local function monitor_center(monitor)
	local width, height = monitor_size(monitor)
	return monitor.x + width / 2, monitor.y + height / 2
end

local function adjacent_monitor(source, dx, dy)
	if not source then
		return
	end
	local x, y = monitor_center(source)
	local best, best_distance
	for _, monitor in ipairs(hl.get_monitors()) do
		if monitor.id ~= source.id and monitor.dpms_status and not monitor.is_mirror then
			local mx, my = monitor_center(monitor)
			local offset_x, offset_y = mx - x, my - y
			local ahead = offset_x * dx + offset_y * dy
			local sideways = math.abs(offset_x * dy + offset_y * dx)
			local distance = ahead * ahead + sideways * sideways
			if ahead > 0 and ahead >= sideways and (not best_distance or distance < best_distance) then
				best, best_distance = monitor, distance
			end
		end
	end
	return best
end

local function move_cursor_to_monitor(monitor)
	local x, y = monitor_center(monitor)
	hl.dispatch(hl.dsp.cursor.move({ x = math.floor(x), y = math.floor(y) }))
end

local function move_window_and_cursor(dx, dy)
	local window = hl.get_active_window()
	local target = window and adjacent_monitor(window.monitor, dx, dy)
	if not target then
		return
	end
	local selector = "address:" .. window.address
	hl.dispatch(hl.dsp.window.move({ window = selector, monitor = target.name, follow = true }))
	local moved = hl.get_window(selector)
	if moved and moved.monitor and moved.monitor.id == target.id then
		move_cursor_to_monitor(target)
	end
end

local function is_auxiliary_window(window)
	if window.initial_class == "io.github.theonegis.DesktopShortcuts.Hyprland" then
		return true
	end
	for _, tag in ipairs(window.tags or {}) do
		if tag == "app-popup" or tag == "app-popup*" or tag == "app-popup-framed" or tag == "app-popup-framed*" then
			return true
		end
	end
	return is_auxiliary_size(window.initial_class, window.size.x, window.size.y)
end

local function snap_window_to_half(dx, dy)
	local window = hl.get_active_window()
	if not window or not window.monitor or not window.workspace or window.workspace.special
		or is_auxiliary_window(window) then
		return
	end

	local area = work_area(window.monitor)
	local gap = 4 -- Each half contributes half of the 8px gap.
	if dx < 0 then
		area.right = math.floor((area.x + area.right) / 2) - gap
	elseif dx > 0 then
		area.x = math.floor((area.x + area.right) / 2) + gap
	elseif dy < 0 then
		area.bottom = math.floor((area.y + area.bottom) / 2) - gap
	else
		area.y = math.floor((area.y + area.bottom) / 2) + gap
	end
	local width, height = area.right - area.x, area.bottom - area.y
	if width < 1 or height < 1 then
		return
	end

	local selector = "address:" .. window.address
	if window.fullscreen ~= 0 then
		hl.dispatch(hl.dsp.window.fullscreen_state({ window = selector, internal = 0, client = 0, action = "set" }))
	end
	if not window.floating then
		hl.dispatch(hl.dsp.window.float({ window = selector, action = "set" }))
	end
	local target = hl.get_window(selector)
	if not target or not target.floating or target.fullscreen ~= 0 then
		return
	end
	hl.dispatch(hl.dsp.window.resize({ window = selector, x = width, y = height, relative = false }))
	hl.dispatch(hl.dsp.window.move({ window = selector, x = area.x, y = area.y, relative = false }))
end

local move_step = 48
for _, direction in ipairs({
	{ "Left", -1, 0, "e-1" }, { "Right", 1, 0, "e+1" }, { "Up", 0, -1, "e-1" }, { "Down", 0, 1, "e+1" },
}) do
	local key, dx, dy, workspace = table.unpack(direction)
	local nudge_shortcut = "CTRL + ALT + " .. key:lower()
	hl.unbind(nudge_shortcut)
	hl.bind(nudge_shortcut, function()
		move_floating_window(dx * move_step, dy * move_step)
	end, { repeating = true, description = "Move floating window " .. key:lower() })

	local window_shortcut = "SUPER + ALT + " .. key:lower()
	hl.unbind(window_shortcut)
	hl.bind(window_shortcut, function()
		move_window_and_cursor(dx, dy)
	end, { description = "Move window and pointer to the monitor " .. key:lower() })

	local cursor_shortcut = "SUPER + CTRL + " .. key:lower()
	hl.unbind(cursor_shortcut)
	hl.bind(cursor_shortcut, function()
		local target = adjacent_monitor(hl.get_monitor_at_cursor(), dx, dy)
		if target then
			move_cursor_to_monitor(target)
		end
	end, { description = "Move pointer to the monitor " .. key:lower() })

	local snap_shortcut = "SUPER + " .. key:lower()
	hl.unbind(snap_shortcut)
	hl.bind(snap_shortcut, function()
		snap_window_to_half(dx, dy)
	end, { description = "Snap window to the " .. key:lower() .. " half" })

	local workspace_shortcut = "SUPER + SHIFT + " .. key:lower()
	hl.unbind(workspace_shortcut)
	hl.bind(workspace_shortcut, hl.dsp.focus({ workspace = workspace }), {
		description = workspace == "e-1" and "Switch to previous workspace" or "Switch to next workspace",
	})
end

local function app_key(window)
	if is_auxiliary_window(window) then
		return
	end
	local app = window.initial_class
	if app and app ~= "" and not app:find("[\t\r\n]") then
		return app
	end
end

local function floating_box(window)
	if is_auxiliary_window(window) or not window.floating or window.fullscreen ~= 0 or not window.monitor or
		not window.workspace or window.workspace.special then
		return
	end
	local at, size = window.at, window.size
	if size.x < 1 or size.y < 1 then
		return
	end
	local monitor = window.monitor
	return {
		x = math.floor(at.x - monitor.x + 0.5),
		y = math.floor(at.y - monitor.y + 0.5),
		width = math.floor(size.x + 0.5),
		height = math.floor(size.y + 0.5),
	}
end

local function place_window(window, restore)
	local current = floating_box(window)
	if not current then
		return
	end
	local monitor = window.monitor
	local area = work_area(monitor)
	local box = restore and saved[app_key(window)] or current
	local width = math.min(box.width, area.right - area.x)
	local height = math.min(box.height, area.bottom - area.y)
	if width < 1 or height < 1 then
		return
	end
	local x = math.max(area.x, math.min(box.x + (box.legacy and area.x or monitor.x), area.right - width))
	local y = math.max(area.y, math.min(box.y + (box.legacy and area.y or monitor.y), area.bottom - height))
	local selector = "address:" .. window.address
	local resized = width ~= current.width or height ~= current.height
	if resized then
		hl.dispatch(hl.dsp.window.resize({ window = selector, x = width, y = height, relative = false }))
	end
	if resized or x ~= current.x + monitor.x or y ~= current.y + monitor.y then
		hl.dispatch(hl.dsp.window.move({ window = selector, x = x, y = y, relative = false }))
	end
end

local function set_workspace_window_floating(window, floating)
	if not window.mapped or window.hidden or window.pinned or not window.accepts_input
		or window.fullscreen ~= 0 or window.floating == floating or is_auxiliary_window(window)
		or window.class == "dev.duxlabs.shell" or window.class == "com.danklinux.dms" then
		return
	end
	hl.dispatch(hl.dsp.window.float({
		window = "address:" .. window.address,
		action = floating and "set" or "unset",
	}))
end

local function switch_workspace_layout(floating)
	local workspace = hl.get_active_workspace()
	if not workspace or hl.get_active_special_workspace() then
		return
	end

	local layout = floating and "dwindle" or "scrolling"
	if workspace.tiled_layout ~= layout then
		hl.workspace_rule({ workspace = workspace.addressable_name, layout = layout })
	end
	for _, window in ipairs(workspace:get_windows()) do
		set_workspace_window_floating(window, floating)
	end
end

hl.bind("SUPER + ALT + F", function()
	switch_workspace_layout(true)
end, { description = "Switch workspace to floating" })
hl.bind("SUPER + ALT + S", function()
	switch_workspace_layout(false)
end, { description = "Switch workspace to scrolling" })

local function place_new_main_window(window)
	local workspace = window.workspace
	if workspace and not workspace.special and workspace.tiled_layout == "scrolling" then
		set_workspace_window_floating(window, false)
	end
	place_window(window, true)
end

local function restore_when_main(window, opened)
	local address = window.address
	if is_auxiliary_size(window.initial_class, window.size.x, window.size.y) then
		login_windows[address] = window.stable_id
	elseif login_windows[address] and login_windows[address] == window.stable_id then
		-- Some clients replace the login UI without opening a new window.
		if floating_box(window) then
			login_windows[address] = nil
			place_new_main_window(window)
		end
	elseif opened then
		place_new_main_window(window)
	end
end

hl.on("window.open", function(window)
	local address = window.address
	local stable_id = window.stable_id
	local function place_open_window(restore)
		local target = hl.get_window("address:" .. address)
		if not target or target.stable_id ~= stable_id then
			return
		end
		restore_when_main(target, restore)
		if not restore then
			place_window(target, false)
			last_floating[address] = floating_box(target)
		end
	end

	-- The plugin adds the popup tag while handling this same open event.
	hl.timer(function()
		place_open_window(true)
	end, { timeout = 1, type = "oneshot" })
	hl.timer(function()
		place_open_window(false)
	end, { timeout = 120, type = "oneshot" })
end)

hl.on("window.close", function(window)
	local address, app = window.address, app_key(window)
	local box = floating_box(window) or last_floating[address]
	last_floating[address] = nil
	login_windows[address] = nil
	if app and box then
		saved[app] = box
		write_state()
	end
end)

local function remember_open_windows()
	for _, window in ipairs(hl.get_windows()) do
		restore_when_main(window, false)
		if is_auxiliary_window(window) then
			last_floating[window.address] = nil
		else
			local box = floating_box(window)
			if box then
				last_floating[window.address] = box
			end
		end
	end
end

local function fit_open_windows()
	for _, window in ipairs(hl.get_windows()) do
		place_window(window, false)
	end
end

local function refresh_work_areas()
	local current_areas = {}
	local changed = false
	for _, monitor in ipairs(hl.get_monitors()) do
		local area = work_area(monitor)
		current_areas[monitor.id] = area
		local previous = monitor_areas[monitor.id]
		if not previous or previous.x ~= area.x or previous.y ~= area.y or
			previous.right ~= area.right or previous.bottom ~= area.bottom then
			changed = true
		end
	end
	monitor_areas = current_areas
	if changed then
		fit_open_windows()
	end
end

local function layer_changed()
	-- Exclusive zones can change without a monitor layout event.
	hl.timer(refresh_work_areas, { timeout = 1, type = "oneshot" })
end

hl.on("window.fullscreen", function(window)
	if window.fullscreen == 0 then
		local address = window.address
		hl.timer(function()
			local target = hl.get_window("address:" .. address)
			if target then
				place_window(target, false)
			end
		end, { timeout = 120, type = "oneshot" })
	end
end)

hl.on("monitor.layout_changed", refresh_work_areas)
hl.on("layer.opened", layer_changed)
hl.on("layer.closed", layer_changed)
refresh_work_areas()
remember_open_windows()
hl.timer(function()
	refresh_work_areas()
	remember_open_windows()
end, { timeout = 500, type = "repeat" })

hl.on("hyprland.shutdown", function()
	for _, window in ipairs(hl.get_windows()) do
		local app = app_key(window)
		local box = floating_box(window) or last_floating[window.address]
		if app and box then
			saved[app] = box
		end
	end
	write_state()
end)
