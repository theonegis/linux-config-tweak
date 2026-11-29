-- Native minimize and Wayland maximize compatibility for Hyprland 0.57.2.
if hl.version() ~= "0.57.2" then
	return
end

local config_home = os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")
local plugin_path = config_home .. "/hypr/plugins/native-window-controls-0.57.2-v1.3.so"
hl.on("hyprland.start", function()
	hl.exec_cmd("hyprctl plugin load '" .. plugin_path:gsub("'", "'\\''") .. "'")
end)
