local actions = { minimized_prefix = "special:minimized-" }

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

function actions.minimize(window)
	window = window or hl.get_active_window()
	if not window or not window.workspace then
		return
	end

	-- A separate special workspace lets each dock icon restore just its window.
	local destination = actions.minimized_prefix .. window.address
	if window.workspace.name ~= destination then
		hl.dispatch(hl.dsp.window.move({
			window = "address:" .. window.address,
			workspace = destination,
			follow = false,
		}))
	end
end

return actions
