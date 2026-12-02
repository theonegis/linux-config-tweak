local actions = { minimized_prefix = "special:minimized-" }
local desktop_snapshot

local function is_minimized(window)
	return window and window.workspace and window.workspace.addressable_name == actions.minimized_prefix .. window.address
end

function actions.present(window)
	local workspace = window.workspace
	if not workspace then
		return
	end

	if window.fullscreen == 1 then
		-- Other floating windows can stay above a maximized window despite a raise.
		-- Lower them in reverse stacking order so their order behind it is preserved.
		local windows = hl.get_windows()
		for index = #windows, 1, -1 do
			local other = windows[index]
			if other.address ~= window.address and other.floating and not other.pinned
				and other.workspace and other.workspace.name == workspace.name then
				hl.dispatch(hl.dsp.window.alter_zorder({ window = "address:" .. other.address, mode = "bottom" }))
			end
		end
	elseif window.floating and window.fullscreen == 0 then
		hl.dispatch(hl.dsp.window.alter_zorder({ window = "address:" .. window.address, mode = "top" }))
	end
end

function actions.activate(selector)
	local window = hl.get_window(selector)
	if not window then
		return
	end
	if is_minimized(window) then
		if not actions.restore_minimized(window) then
			return
		end
		window = hl.get_window(selector)
		if not window then
			return
		end
	end

	local active = hl.get_active_window()
	local already_active = active and active.address == window.address
	if window.floating and window.fullscreen == 0 then
		-- A window below a maximized one must be raised before it can take focus.
		actions.present(window)
	end
	hl.dispatch(hl.dsp.focus({ window = selector }))
	if already_active and window.fullscreen == 1 then
		-- A repeat selection may not emit window.active.
		actions.present(window)
	end
end

function actions.minimize(window, animate)
	window = window or hl.get_active_window()
	if not window or not window.workspace then
		return
	end

	-- A separate special workspace lets each dock icon restore just its window.
	local destination = actions.minimized_prefix .. window.address
	if window.workspace.addressable_name ~= destination then
		local controls = hl.plugin and hl.plugin.native_window_controls
		if animate ~= false and not window.pinned and controls and controls.slide_minimize then
			controls.slide_minimize(window.address, destination)
		end
		hl.dispatch(hl.dsp.window.move({
			window = "address:" .. window.address,
			workspace = destination,
			follow = false,
		}))
	end
end

local function restore_window(entry)
	local window = hl.get_window(entry.selector)
	if not window or window.stable_id ~= entry.id or not window.workspace
		or window.workspace.addressable_name ~= entry.minimized_workspace then
		return false
	end

	local origin_exists = hl.get_workspace(entry.workspace) ~= nil
	hl.dispatch(hl.dsp.window.move({ window = entry.selector, workspace = entry.workspace, follow = false }))
	window = hl.get_window(entry.selector)
	if not window or not window.workspace or window.workspace.addressable_name ~= entry.workspace then
		return false
	end
	if not origin_exists and not window.workspace.special and entry.monitor
		and window.monitor and window.monitor.name ~= entry.monitor and hl.get_monitor(entry.monitor) then
		hl.dispatch(hl.dsp.workspace.move({ workspace = entry.workspace, monitor = entry.monitor }))
	end
	if window.fullscreen ~= entry.fullscreen or window.fullscreen_client ~= entry.fullscreen_client then
		hl.dispatch(hl.dsp.window.fullscreen_state({
			window = entry.selector, internal = entry.fullscreen, client = entry.fullscreen_client, action = "set",
		}))
	end
	if entry.pinned then
		hl.dispatch(hl.dsp.window.pin({ window = entry.selector, action = "enable" }))
	end
	return true
end

function actions.restore_desktop_window(window)
	local entry = desktop_snapshot and desktop_snapshot.by_address[window.address]
	return entry ~= nil and restore_window(entry)
end

function actions.restore_minimized(window)
	if not is_minimized(window) then
		return false
	end
	if actions.restore_desktop_window(window) then
		return true
	end

	local workspace = hl.get_active_workspace()
	if not workspace or workspace.special then
		return false
	end
	local selector = "address:" .. window.address
	hl.dispatch(hl.dsp.window.move({ window = selector, workspace = workspace.addressable_name, follow = false }))
	local restored = hl.get_window(selector)
	return restored and restored.workspace and restored.workspace.addressable_name == workspace.addressable_name
end

function actions.activate_minimized_app(app_id)
	for _, window in ipairs(hl.get_windows()) do
		if window.initial_class == app_id and is_minimized(window) then
			actions.activate("address:" .. window.address)
			return
		end
	end
end

local function restore_desktop()
	local snapshot = desktop_snapshot
	desktop_snapshot = nil
	for _, entry in ipairs(snapshot.windows) do
		restore_window(entry)
	end
	local focused = snapshot.focused and hl.get_window(snapshot.focused.selector)
	if focused and focused.stable_id == snapshot.focused.id and focused.workspace
		and focused.workspace.addressable_name == snapshot.focused.workspace then
		actions.activate(snapshot.focused.selector)
	end
end

function actions.toggle_desktop()
	if desktop_snapshot then
		restore_desktop()
		return
	end

	local active = hl.get_active_window()
	local snapshot = { windows = {}, by_address = {} }
	for _, window in ipairs(hl.get_windows()) do
		local workspace = window.workspace
		if window.mapped and workspace and (not workspace.special or workspace.visible)
			and not workspace.addressable_name:find(actions.minimized_prefix, 1, true) then
			local address = window.address
			local entry = {
				selector = "address:" .. address, id = window.stable_id,
				workspace = workspace.addressable_name, monitor = window.monitor and window.monitor.name,
				minimized_workspace = actions.minimized_prefix .. address,
				fullscreen = window.fullscreen, fullscreen_client = window.fullscreen_client, pinned = window.pinned,
			}
			snapshot.windows[#snapshot.windows + 1] = entry
			snapshot.by_address[address] = entry
			if active and address == active.address then
				snapshot.focused = entry
			end
		end
	end
	if #snapshot.windows == 0 then
		return
	end
	desktop_snapshot = snapshot
	for _, entry in ipairs(snapshot.windows) do
		local window = hl.get_window(entry.selector)
		if window and window.workspace and window.workspace.addressable_name == entry.workspace then
			if entry.pinned then
				hl.dispatch(hl.dsp.window.pin({ window = entry.selector, action = "disable" }))
			end
			actions.minimize(window, false)
		end
	end
end

hl.on("config.unload", function()
	if desktop_snapshot then
		restore_desktop()
	end
end)

return actions
