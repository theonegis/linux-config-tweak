-- The plugin tags app dialogs and other managed popup windows.
hl.config({ decoration = { blur = { popups = false } } })
for _, tag in ipairs({ "app-popup", "app-popup-framed" }) do
	hl.window_rule({
		name = tag .. "-effects",
		match = { tag = tag },
		no_blur = true,
		no_shadow = true,
		no_glow = true,
		no_dim = true,
		dim_around = false,
		border_size = 0,
		rounding = 0,
	})
end
hl.window_rule({
	name = "app-popup-appearance",
	match = { tag = "app-popup" },
	decorate = false,
})

hl.window_rule({
	name = "opaque-dialog-corners",
	match = { tag = "app-popup-opaque" },
	rounding = 12,
})

-- The WPS crop moves the focus ring inside the client frame. Skip the shadow at the old edge.
for _, plugin in ipairs(hl.get_loaded_plugins()) do
	if plugin.name == "native-window-controls" then
		hl.window_rule({
			name = "wps-floating-shadow",
			match = {
				initial_class = "^(wpsoffice|wps|wpp|et|wpspdf)$",
				xwayland = true,
				float = true,
				fullscreen_state_internal = 0,
			},
			no_shadow = true,
		})
		hl.window_rule({
			name = "onlyoffice-floating-frame",
			match = {
				initial_class = "^ONLYOFFICE$",
				xwayland = true,
				float = true,
				fullscreen_state_internal = 0,
			},
			no_shadow = true,
			no_blur = true,
		})
		break
	end
end

local config_home = os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")
local checker = "'" .. (config_home .. "/hypr/plugins/check-native-window-controls.py"):gsub("'", "'\\''") .. "'"
hl.on("hyprland.start", function()
	hl.exec_cmd("test ! -f " .. checker .. " || python3 " .. checker)
end)
