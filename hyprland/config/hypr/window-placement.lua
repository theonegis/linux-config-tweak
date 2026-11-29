local config_home = os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")
local state_path = config_home .. "/hypr/window-geometry.tsv"
local saved = {}
local last_floating = {}
local wechat_login_windows = {}
local monitor_areas = {}

hl.config({ misc = { float_force_onscreen = 2, new_float_force_onscreen = 2 } })

local file = io.open(state_path, "r")
if file then
	for line in file:lines() do
		local values, monitor_relative = line:gsub("\tmonitor$", "")
		local app, x, y, width, height = values:match("^([^\t]+)\t(-?%d+)\t(-?%d+)\t(%d+)\t(%d+)$")
		if app and tonumber(width) > 0 and tonumber(height) > 0 then
			saved[app] = {
				x = tonumber(x), y = tonumber(y), width = tonumber(width), height = tonumber(height),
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

local function work_area(monitor)
	local reserved = monitor.reserved
	local width, height = monitor.width / monitor.scale, monitor.height / monitor.scale
	if monitor.transform % 2 == 1 then
		width, height = height, width
	end
	return {
		x = math.ceil(monitor.x + reserved.left + 8),
		y = math.ceil(monitor.y + reserved.top + 8),
		right = math.floor(monitor.x + width - reserved.right - 8),
		bottom = math.floor(monitor.y + height - reserved.bottom - 8),
	}
end

local function is_auxiliary_window(window)
	for _, tag in ipairs(window.tags or {}) do
		if tag == "app-popup" or tag == "app-popup*" then
			return true
		end
	end
	if window.initial_class == "wechat" then
		-- WeChat opens a fixed 280×380 login window with the same app ID as its main window.
		if window.size.x == 280 and window.size.y == 380 then
			wechat_login_windows[window.address] = window.stable_id
		end
		return wechat_login_windows[window.address] == window.stable_id
	end
	return false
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

hl.on("window.open", function(window)
	local address = window.address
	local stable_id = window.stable_id
	local function place_open_window(restore)
		local target = hl.get_window("address:" .. address)
		if not target or target.stable_id ~= stable_id then
			return
		end
		place_window(target, restore)
		if not restore then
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
	wechat_login_windows[address] = nil
	if app and box then
		saved[app] = box
		write_state()
	end
end)

local function remember_open_windows()
	for _, window in ipairs(hl.get_windows()) do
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
