local names = {
  ["美"] = "美式键盘",
  ["中"] = "WowType 中文",
  ["英"] = "WowType 英文",
}

local function render(label)
  local name = names[label]
  barWidget.setText(name and label or "")
  barWidget.setTooltip(name)
  barWidget.setVisible(name ~= nil)
end

noctalia.state.watch("label", render)
render(noctalia.state.get("label"))
