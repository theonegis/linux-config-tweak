-- Native window controls compatibility for Hyprland 0.57.2.
if hl.version() ~= "0.57.2" then
	return
end

-- The plugin tags app dialogs and other managed popup windows.
hl.config({ decoration = { blur = { popups = false } } })
hl.window_rule({
	name = "app-popup-appearance",
	match = { tag = "app-popup" },
	decorate = false,
	border_size = 0,
	rounding = 0,
	no_blur = true,
	no_shadow = true,
	no_glow = true,
	no_dim = true,
	dim_around = false,
})

local config_home = os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")
local plugin_path = "'" .. (config_home .. "/hypr/plugins/native-window-controls-0.57.2-v1.9.so"):gsub("'", "'\\''") .. "'"
hl.on("hyprland.start", function()
	hl.exec_cmd("test ! -f " .. plugin_path .. " || hyprctl plugin load " .. plugin_path)
end)
