local script = noctalia.pluginDir() .. "/watch.py"
local quoted = "'" .. string.gsub(script, "'", "'\"'\"'") .. "'"
noctalia.runStream("/usr/bin/python3 " .. quoted, function(label)
  noctalia.state.set("label", label)
end)
