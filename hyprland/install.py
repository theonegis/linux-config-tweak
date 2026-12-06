#!/usr/bin/env python3
"""Install or roll back the Hyprland and Dux stacking configuration."""

import argparse
import filecmp
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import fcntl


ROOT = Path(__file__).resolve().parent
OUTPUTS = Path("hypr/dms/outputs.lua")
HYPR_ENTRY = Path("hypr/hyprland.lua")
DUX_SETTINGS = Path("dms/settings.json")
DUX_SESSION = Path("dms/session.json")
BACKUPS = Path("hyprland-stacking/backups")
DISPLAY_FILES = {OUTPUTS, Path("dms/monitors.json")}
DISPLAY_FIELDS = {
    DUX_SETTINGS: {
        "screenPreferences": {}, "showOnLastDisplay": {}, "displayProfiles": {},
        "displayPreviousRefreshModes": {}, "displayProfileAutoSelect": False,
        "displayShowDisconnected": False, "displaySnapToEdge": True,
    },
    DUX_SESSION: {
        "hyprlandOutputSettings": {}, "niriOutputSettings": {},
        "activeDisplayProfile": {}, "activeDisplayProfileModes": {},
        "displayGamma": 1, "displayContrast": 1,
    },
}
SCREEN_FIELDS = {"screenPreferences": ["all"], "showOnLastDisplay": True}
TRAY = Path("dms/tray-uniform")
TRAY_LIBRARY = TRAY / "modules/TrayArtwork/libtrayartwork.so"
TRAY_UNIT = Path("systemd/user/dms.service.d/60-tray-uniform.conf")
GTK_MODULE = Path("gtk-3.0/modules/libdesktop-theme.so")
ONLYOFFICE_ENTRY = Path("applications/onlyoffice-desktopeditors.desktop")
WORDCRAFT_ENTRY = Path("applications/ai.storyteller.wordcraft.desktop")
DMS_WANTS = Path("systemd/user/hyprland-session.target.wants/dms.service")
WOWTYPE_UNIT = Path("systemd/user/wowtype-fcitx5.service")
WOWTYPE_READY_UNIT = WOWTYPE_UNIT.with_suffix(".service.d") / "10-wayland-ready.conf"
WOWTYPE_DPI_UNIT = WOWTYPE_UNIT.with_suffix(".service.d") / "20-xwayland-dpi.conf"
WOWTYPE_WANTS = WOWTYPE_UNIT.parent / "graphical-session.target.wants" / WOWTYPE_UNIT.name
WOWTYPE_AUTOSTART = Path("autostart/org.fcitx.Fcitx5.desktop")
WOWTYPE_RUNTIME = Path("wowtype-runtime")

LUA_STRING = r"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')"""
LUA_NUMBER = r"[-+]?\d+(?:\.\d+)?"
LUA_FIELD = rf"\s*\w+\s*=\s*(?:{LUA_STRING}|{LUA_NUMBER}|true|false)\s*"
LUA_STATIC_MONITOR = re.compile(
    rf"^hl\.monitor\(\s*\{{{LUA_FIELD}(?:,{LUA_FIELD})*,?\s*\}}\s*\)[ \t]*;?[ \t]*(?:--[^\n]*)?$",
    re.M,
)
LUA_DISPLAY_RULE = re.compile(r"\bhl\.(?:monitor|monitor_rule)\b|\bhl\.workspace_rule\s*\(\s*\{[^}]*\bmonitor\s*=", re.S)
LUA_LINE_COMMENT = re.compile(r"(?m)^[ \t]*--[^\n]*")
MIGRATED_OUTPUTS_HEADER = "-- Display rules migrated from this machine's Hyprland configuration.\n"


def xdg_path(name, default):
    raw = os.environ.get(name)
    return (Path(raw) if raw and Path(raw).is_absolute() else default).resolve()


def copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target, follow_symlinks=False)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def json_object(path):
    with path.open(encoding="utf-8") as stream:
        data = json.load(stream)
    if not isinstance(data, dict):
        raise ValueError(f"{path} 需要是 JSON 对象")
    return data


def json_text(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def exists(path):
    return path.is_symlink() or path.exists()


def monitor_error(path):
    raise ValueError(f"无法安全迁移 {path} 的显示器规则。请先将显示器规则整理到 hypr/dms/outputs.lua，再运行。")


def legacy_rules(path, loading):
    canonical = path.resolve()
    if canonical in loading:
        monitor_error(path)
    rules = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.partition("#")[0].strip()
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if key == "source" and sep:
            pattern = os.path.expanduser(os.path.expandvars(value))
            if "$" in pattern:
                monitor_error(path)
            matches = sorted(glob.glob(str(path.parent / pattern)))
            if not matches:
                monitor_error(path)
            for include in matches:
                rules.extend(legacy_rules(Path(include), (*loading, canonical)))
        if re.match(r"^monitorv2\b", key) or (key == "workspace" and re.search(r"(?:^|,)\s*monitor:", value)):
            monitor_error(path)
        if key != "monitor":
            continue
        output, *fields = [word.strip() for word in value.split(",")]
        fields_out = [f"output = {json.dumps(output, ensure_ascii=False)}"]
        if "$" in output:
            monitor_error(path)
        if fields == ["disable"]:
            rules.append(f"hl.monitor({{ {fields_out[0]}, disabled = true }})")
            continue
        if len(fields) < 3 or (len(fields) - 3) % 2 or output == "addreserved":
            monitor_error(path)
        mode, position, scale, *extras = fields
        for name, word in zip(("mode", "position", "scale"), (mode, position, scale)):
            if not word or "$" in word:
                monitor_error(path)
            literal = word if name == "scale" and re.fullmatch(LUA_NUMBER, word) else json.dumps(word, ensure_ascii=False)
            fields_out.append(f"{name} = {literal}")
        for name, word in zip(extras[::2], extras[1::2]):
            if name in {"transform", "bitdepth", "vrr"} and re.fullmatch(r"\d+", word):
                fields_out.append(f"{name} = {word}")
            elif name in {"mirror", "cm"} and word and "$" not in word:
                fields_out.append(f"{name} = {json.dumps(word, ensure_ascii=False)}")
            else:
                monitor_error(path)
        rules.append("hl.monitor({ " + ", ".join(fields_out) + " })")
    return rules


def stage_outputs(config, destination, report=True):
    hypr = config / "hypr"
    current = config / OUTPUTS
    entry = hypr / "hyprland.lua"
    calls = []
    if exists(entry):
        # Separate, already-loaded output modules remain under the user's control.
        pending = [entry]
        seen = set()
        while pending:
            path = pending.pop()
            if path == current or path in seen:
                continue
            seen.add(path)
            contents = path.read_text(encoding="utf-8")
            code = LUA_LINE_COMMENT.sub("", contents)
            if re.search(r"\b(?:dofile|loadfile)\s*\(|\bpackage\.path\b|\bhl\s*\[\s*['\"]monitor|\bhyprctl\b[^\n]*\bkeyword\s+monitor\b", code):
                monitor_error(path)
            if path == entry:
                calls = [match[0] for match in LUA_STATIC_MONITOR.finditer(code)]
                code = LUA_STATIC_MONITOR.sub("", code)
            if LUA_DISPLAY_RULE.search(code):
                monitor_error(path)
            modules = re.findall(r"""\brequire\s*\(?\s*['"]([\w.-]+)['"]""", code)
            if len(modules) != len(re.findall(r"\brequire\s*(?:\(|['\"])", code)):
                monitor_error(path)
            for name in modules:
                module = hypr / (name.replace(".", "/") + ".lua")
                if name == "dms.outputs":
                    continue
                if not module.is_file():
                    module = hypr / name.replace(".", "/") / "init.lua"
                if not module.is_file():
                    monitor_error(path)
                pending.append(module)
    elif exists(hypr / "hyprland.conf"):
        calls = legacy_rules(hypr / "hyprland.conf", ())

    destination.unlink(missing_ok=True)
    if exists(current):
        if not current.is_file() or calls:
            monitor_error(current)
        if report:
            print(f"保留显示器配置 {current}")
    elif calls:
        write(destination, MIGRATED_OUTPUTS_HEADER + "\n".join(calls) + "\n")
        if report:
            print(f"迁移 {len(calls)} 条本机显示器规则到 {current}")
    else:
        copy(ROOT / "config" / OUTPUTS, destination)


def path_command(*names):
    for name in names:
        if path := shutil.which(name):
            return path
    raise ValueError(f"找不到命令 {' 或 '.join(names)}")


def compile_modules(stage):
    hyprland = path_command("Hyprland")
    path_command("dms")
    path_command("qs")
    build = stage / "build"
    build.mkdir()
    data = stage / "data"
    gpp, cc, pkg = (path_command(name) for name in ("g++", "cc", "pkg-config"))
    version = json.loads(subprocess.check_output([hyprland, "--version-json"], text=True))["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or tuple(map(int, version.split("."))) < (0, 57, 2):
        raise ValueError(f"需要 Hyprland 0.57.2 或更新的 Lua 版本，当前为 {version}")

    def flags(*args):
        return shlex.split(subprocess.check_output([pkg, *args], text=True))

    def build_module(compiler, args, output):
        output.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([compiler, "-O2", "-fPIC", "-shared", *args, "-o", output], check=True)

    qt = ("Qt6Qml", "Qt6Quick", "wayland-client")
    qt_headers = Path(subprocess.check_output([pkg, "--variable=includedir", "Qt6Gui"], text=True).strip())
    qt_version = subprocess.check_output([pkg, "--modversion", "Qt6Gui"], text=True).strip()
    qpa_headers = qt_headers / "QtGui" / qt_version / "QtGui"
    moc = Path(subprocess.check_output([pkg, "--variable=libexecdir", "Qt6Core"], text=True).strip()) / "moc"
    if not moc.is_file():
        moc = Path(path_command("moc6", "moc-qt6", "/usr/lib/qt6/moc"))
    source = ROOT / "data" / TRAY / "modules/TrayArtwork/alpha-bounds.cpp"
    subprocess.run([moc, *flags("--cflags", *qt), source, "-o", build / "alpha-bounds.moc"], check=True)
    build_module(gpp, ["-std=c++17", "-I", build, "-I", qpa_headers, source,
                       *flags("--cflags", "--libs", *qt)], data / TRAY_LIBRARY)
    gtk = ROOT / "data/gtk-3.0/modules/desktop-theme.c"
    build_module(cc, [gtk, *flags("--cflags", "--libs", "gtk+-3.0", "gmodule-2.0")], data / GTK_MODULE)


def systemd_quote(value):
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'


def stage_dms_session(config, destination):
    local = config / "systemd/user"
    units = (local, Path("/etc/systemd/user"), Path("/usr/local/lib/systemd/user"), Path("/usr/lib/systemd/user"))
    service = next((unit / "dms.service" for unit in units if exists(unit / "dms.service")), None)
    if service is None:
        print("未找到 dms.service。请用提供该用户服务的 Dux Shell 包启动桌面。")
        return
    if not service.is_file():
        print(f"保留当前屏蔽或失效的 Dux 服务设置 {service}。")
        return
    if not any(exists(unit / "hyprland-session.target") for unit in units):
        write(destination / "systemd/user/hyprland-session.target", """[Unit]
Description=Hyprland session
BindsTo=graphical-session.target
Wants=graphical-session-pre.target
After=graphical-session-pre.target
PropagatesStopTo=graphical-session.target
""")
    if not (config / DMS_WANTS).is_file():
        link = destination / DMS_WANTS
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(service)


def stage_onlyoffice_launcher(applications, data):
    office_entry = next((directory / ONLYOFFICE_ENTRY.name for directory in applications
                         if (directory / ONLYOFFICE_ENTRY.name).is_file()), None)
    if not office_entry:
        return
    launcher = office_entry.read_text(encoding="utf-8")
    command = r'Exec=sh -c "exec \\"\\${XDG_DATA_HOME:-\\$HOME/.local/share}/onlyoffice/run\\" \\"\\$@\\"" onlyoffice'
    updated = re.sub(r"(?m)^Exec=(?:/usr/bin/)?onlyoffice-desktopeditors(?=[ \t]|$)",
                     lambda _: command, launcher)
    if updated != launcher:
        write(data / ONLYOFFICE_ENTRY, updated)


def stage_wayland_office_launchers(applications, local_data, data):
    tencent_docs = r'Exec=sh -c "exec \\"\\${XDG_DATA_HOME:-\\$HOME/.local/share}/tencent-docs-wayland/run\\" \\"\\$@\\"" tencent-docs-wayland'
    wordcraft = "Exec=env WORDCRAFT_WAYLAND=1 XMODIFIERS=@im=fcitx wordcraft"
    for entry, executable, command in (
        (WORDCRAFT_ENTRY, r"(?:env XMODIFIERS=@im=fcitx )?(?:/usr/bin/)?wordcraft", wordcraft),
        (Path("applications/tencent-docs.desktop"), r'(?P<quote>"?)/opt/tencent/tencent-docs/tdappdesktop(?P=quote)', tencent_docs),
    ):
        packaged = next((directory / entry.name for directory in applications
                         if (directory / entry.name).is_file()), None)
        if packaged is None:
            continue
        installed = local_data / entry
        source = installed if installed.is_file() else packaged
        launcher = source.read_text(encoding="utf-8")
        updated = re.sub(rf"(?m)^Exec={executable}(?=[ \t]|$)", lambda _: command, launcher)
        if updated != launcher:
            write(data / entry, updated)


def stage_input_method_widget(settings):
    def widget_id(widget):
        if isinstance(widget, dict):
            return widget.get("id") or widget.get("widgetId")
        return widget

    for bar in settings.get("barConfigs", []):
        sections = [bar.get(name, []) for name in ("leftWidgets", "centerWidgets", "rightWidgets")]
        if any(widget_id(widget) == "inputMethod" for section in sections for widget in section):
            continue
        for section in sections:
            for index, widget in enumerate(section):
                if widget_id(widget) == "systemTray" and not (
                    isinstance(widget, dict) and widget.get("enabled") is False
                ):
                    section.insert(index + 1, "inputMethod")
                    break
            else:
                continue
            break


def stage_desktop(stage, homes):
    conf, data = stage / "config", stage / "data"
    system_data = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    applications = [Path(path) / "applications" for path in system_data.split(":") if Path(path).is_absolute()]
    have_wowtype = os.access(homes["data"] / WOWTYPE_RUNTIME / "usr/bin/fcitx5", os.X_OK)
    for bucket in ("config", "data", "state"):
        for source in sorted((ROOT / bucket).rglob("*")):
            if not source.is_file() and not source.is_symlink():
                continue
            relative = source.relative_to(ROOT / bucket)
            if relative in {OUTPUTS, TRAY_UNIT, DUX_SETTINGS}:
                continue
            if any(part.startswith(".") or part == "__pycache__" for part in relative.parts) or source.suffix in {".pyc", ".so"}:
                continue
            if bucket == "state" and exists(homes["state"] / relative):
                continue
            if relative.parts[0] == "fcitx5" and relative.name == "profile":
                if not have_wowtype or exists(homes["config"] / relative):
                    continue
            if relative in {WOWTYPE_UNIT, WOWTYPE_READY_UNIT, WOWTYPE_DPI_UNIT, WOWTYPE_AUTOSTART} and not have_wowtype:
                continue
            if relative.parts[0] == "applications" and not any((directory / relative.name).is_file() for directory in applications):
                continue
            if source.is_symlink() and not source.exists():
                print(f"跳过缺少目标的主题链接 {relative}。")
                continue
            copy(source, stage / bucket / relative)

    stage_onlyoffice_launcher(applications, data)
    stage_wayland_office_launchers(applications, homes["data"], data)
    stage_outputs(homes["config"], conf / OUTPUTS)
    stage_dms_session(homes["config"], conf)
    for name in ("wechat-light", "wechat-dark"):
        shutil.copytree(ROOT.parent / "fcitx5-theme" / name, data / "fcitx5/themes" / name)

    theme_candidates = (
        homes["data"] / "icons/Colloid-Catppuccin",
        Path("/usr/share/icons/Colloid-Catppuccin"),
    )
    theme = next((path for path in theme_candidates if (path / "index.theme").is_file()), None)
    if theme:
        subprocess.run([sys.executable, ROOT / "data" / TRAY / "install-dock-icons.py",
                        "--source-theme", theme, "--data-home", data], check=True, stdout=subprocess.DEVNULL)
    else:
        print("未找到 Colloid-Catppuccin，保留目标机器的图标设置。")

    settings_source = json_object(ROOT / "config" / DUX_SETTINGS)
    settings_target = homes["config"] / DUX_SETTINGS
    if theme:
        launcher = homes["data"] / "icons/Colloid-Catppuccin-Uniform/apps/scalable/colloid-applications-nine-dots.svg"
        for dock in settings_source["dockConfigs"]:
            dock["launcherLogoCustomPath"] = str(launcher)
    else:
        for name in ("iconThemeDark", "iconThemeLight"):
            settings_source.pop(name)
        for dock in settings_source["dockConfigs"]:
            dock["launcherLogoMode"] = "apps"
            dock["launcherLogoCustomPath"] = ""
    if exists(settings_target):
        existing = json_object(settings_target)
        for key in ("configVersion", "barConfigs", "dockConfigs"):
            if key in existing:
                settings_source.pop(key)
        existing.update(settings_source)
        settings_source = existing
    stage_input_method_widget(settings_source)
    write(conf / DUX_SETTINGS, json_text(settings_source))

    local_data = homes["data"]
    if (data / TRAY_LIBRARY).is_file() or (local_data / TRAY_LIBRARY).is_file():
        start = systemd_quote(str(local_data / TRAY / "start").replace("$", "$$"))
        unit = (ROOT / "config" / TRAY_UNIT).read_text(encoding="utf-8")
        unit = unit.replace(f"%h/.local/share/{TRAY}/start", start)
        unit += f"Environment={systemd_quote(f'XDG_DATA_HOME={local_data}')}\n"
        write(conf / TRAY_UNIT, unit)
    if have_wowtype:
        if not exists(homes["config"] / WOWTYPE_WANTS):
            link = conf / WOWTYPE_WANTS
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(Path("..") / WOWTYPE_UNIT.name)
        for relative, executable, prefix in ((WOWTYPE_UNIT, "run", ""), (WOWTYPE_DPI_UNIT, "set-xwayland-dpi", "-")):
            unit_path = conf / relative
            default = f"{prefix}%h/.local/share/{WOWTYPE_RUNTIME}/{executable}"
            command = prefix + str(local_data / WOWTYPE_RUNTIME / executable)
            unit = unit_path.read_text(encoding="utf-8")
            write(unit_path, unit.replace(default, systemd_quote(command.replace("$", "$$"))))
    if not ((data / GTK_MODULE).is_file() or (local_data / GTK_MODULE).is_file()):
        uwsm = conf / "uwsm/env"
        lines = uwsm.read_text(encoding="utf-8").splitlines(keepends=True)
        write(uwsm, "".join(line for line in lines if not line.startswith("export GTK3_MODULES=")))


def target_for(root, relative):
    for parent in reversed(relative.parents):
        directory = root / parent
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise ValueError(f"无法写入配置目录 {directory}")
    target = root / relative
    if exists(target) and not target.is_symlink() and not target.is_file():
        raise ValueError(f"目标不是普通文件 {target}")
    return target


def unchanged(source, target):
    if source.is_symlink() or target.is_symlink():
        return source.is_symlink() and target.is_symlink() and os.readlink(source) == os.readlink(target)
    return target.is_file() and (source.stat().st_mode & 0o777) == (target.stat().st_mode & 0o777) and filecmp.cmp(source, target, shallow=False)


def atomic_copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".stacking-", dir=target.parent) as temporary:
        staged = Path(temporary) / "file"
        copy(source, staged)
        staged.replace(target)


def snapshot(changed, directory):
    manifest = []
    for bucket, relative, _, target, had_file in changed:
        saved = Path(bucket) / relative
        if had_file:
            copy(target, directory / saved)
        manifest.append({"path": str(target), "backup": str(saved) if had_file else None})
    write(directory / "manifest.json", json_text(manifest))


def change_files(changed, checkpoint):
    applied = []
    try:
        for bucket, relative, source, target, had_file in changed:
            applied.append((bucket, relative, target, had_file))
            if source is None:
                target.unlink(missing_ok=True)
            else:
                atomic_copy(source, target)
    except BaseException:
        for bucket, relative, target, had_file in reversed(applied):
            try:
                if had_file:
                    atomic_copy(checkpoint / bucket / relative, target)
                else:
                    target.unlink(missing_ok=True)
            except OSError as error:
                print(f"未能自动复原 {target}，可从 {checkpoint} 恢复。{error}", file=sys.stderr)
        raise


def apply(stage, homes, dry_run):
    changed = []
    for bucket, root in homes.items():
        for source in sorted((stage / bucket).rglob("*")):
            if not source.is_file() and not source.is_symlink():
                continue
            relative = source.relative_to(stage / bucket)
            target = target_for(root, relative)
            if not (source.is_symlink() or target.is_symlink()) and target.is_file():
                # Existing settings can be private, including keys merged from Dux.
                source.chmod((target.stat().st_mode & 0o777) | (source.stat().st_mode & 0o100))
            if not unchanged(source, target):
                changed.append((bucket, relative, source, target, exists(target)))
    legacy_gtk4 = Path("/usr/share/themes/ZorinBlue-Light/gtk-4.0")
    for name in ("assets", "gtk-dark.css", "gtk.css"):
        relative = Path("gtk-4.0") / name
        target = homes["config"] / relative
        if target.is_symlink() and target.readlink() == legacy_gtk4 / name:
            changed.append(("config", relative, None, target_for(homes["config"], relative), True))
    if not changed:
        print("配置已是当前版本。")
        return
    if dry_run:
        for _, _, source, target, had_file in changed:
            action = "备份并替换" if had_file else "新建"
            if source is None:
                action = "备份并移除"
            print(f"{action} {target}")
        return

    backups = homes["state"] / BACKUPS
    backups.mkdir(mode=0o700, parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix=datetime.now().strftime("%Y%m%d-%H%M%S-"), dir=backups))
    snapshot(changed, backup)
    print(f"备份目录 {backup}", flush=True)
    change_files(changed, backup)
    print(f"安装完成，共变更 {len(changed)} 个文件。请重新登录 Hyprland。")


def latest_backup(state):
    directory = state / BACKUPS
    if directory.is_dir():
        manifests = []
        for backup in directory.iterdir():
            manifest = backup / "manifest.json"
            if not backup.is_symlink() and backup.is_dir() and not manifest.is_symlink() and manifest.is_file():
                manifests.append(manifest)
        if manifests:
            return max(manifests, key=lambda path: (path.stat().st_mtime_ns, path.parent.name)).parent
    raise ValueError(f"在 {directory} 找不到可回滚的安装备份。")


def manifest_entries(backup, homes):
    manifest = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, list):
        raise ValueError(f"{backup}/manifest.json 需要是安装文件清单。")
    seen = set()
    entries = []
    for row in manifest:
        if not isinstance(row, dict) or not isinstance(row.get("path"), str) or "backup" not in row:
            raise ValueError("备份清单包含无效记录。")
        path = Path(row["path"])
        saved = row["backup"]
        choices = [name for name, root in homes.items() if path != root and path.is_relative_to(root)]
        if saved is not None and isinstance(saved, str):
            saved = Path(saved)
            choices = [name for name in choices if saved == Path(name) / path.relative_to(homes[name])]
        elif saved is not None:
            raise ValueError(f"无效的备份路径 {saved!r}")
        if (not choices or ".." in path.parts or path in seen or
                path.is_relative_to(homes["state"] / BACKUPS.parent)):
            raise ValueError(f"备份清单中的路径无效或不属于当前 XDG 目录 {path}")
        bucket = max(choices, key=lambda name: len(homes[name].parts))
        relative = path.relative_to(homes[bucket])
        target = target_for(homes[bucket], relative)
        source = target_for(backup, saved) if saved is not None else None
        if source is not None and not exists(source):
            raise ValueError(f"备份缺少 {source}，未开始回滚。")
        seen.add(path)
        entries.append((bucket, relative, source, target))
    return entries


def merge_screen_assignments(original, current, key):
    previous = original.get(key, [])
    now = current.get(key, [])
    if not isinstance(previous, list) or not isinstance(now, list):
        return
    by_id = {bar["id"]: bar for bar in now if isinstance(bar, dict) and isinstance(bar.get("id"), str)}
    for bar in previous:
        if not isinstance(bar, dict) or not isinstance(bar.get("id"), str):
            continue
        current_bar = by_id.pop(bar["id"], None)
        if current_bar is not None:
            for name in SCREEN_FIELDS:
                if name in current_bar:
                    bar[name] = current_bar[name]
                else:
                    bar.pop(name, None)
    for bar in by_id.values():
        if any(bar.get(name, default) != default for name, default in SCREEN_FIELDS.items()):
            # Keep the screen allocation without retaining an installed appearance or icon path.
            keys = (*SCREEN_FIELDS, "id", "name", "enabled", "position")
            previous.append({k: bar[k] for k in keys if k in bar})
    if previous:
        original[key] = previous


def restore_dux_file(source, target, relative, staged):
    if not target.is_file():
        return source
    if source is not None and source.is_symlink():
        print(f"将恢复 {target} 的原有链接，当前设置会保存在回滚前快照中。")
        return source
    try:
        current = json_object(target)
    except ValueError:
        print(f"{target} 无法解析。回滚前快照会保存该文件。", file=sys.stderr)
        return source
    original = json_object(source) if source is not None else {}
    for name, default in DISPLAY_FIELDS[relative].items():
        if name in current and (name in original or current[name] != default):
            original[name] = current[name]
        else:
            original.pop(name, None)
    if relative == DUX_SETTINGS:
        for name in ("barConfigs", "dockConfigs"):
            merge_screen_assignments(original, current, name)
    if source is not None and original == json_object(source):
        return source
    if not original and source is None:
        return None
    write(staged, json_text(original))
    staged.chmod((source or target).stat().st_mode & 0o777)
    return staged


def restore_hypr_entry(source, outputs, staged):
    # Inline output rules were split out during install. Keep later edits active.
    if source is None or source.is_symlink() or not outputs.is_file():
        return source
    original = source.read_text(encoding="utf-8")
    code = LUA_LINE_COMMENT.sub("", original)
    if re.search(r"""\brequire\s*\(?\s*["']dms\.outputs["']""", code):
        return source
    calls = [match[0] for match in LUA_STATIC_MONITOR.finditer(code)]
    previous_layout = (
        MIGRATED_OUTPUTS_HEADER + "\n".join(calls) + "\n" if calls
        else (ROOT / "config" / OUTPUTS).read_text(encoding="utf-8")
    )
    if outputs.read_text(encoding="utf-8") == previous_layout:
        return source
    write(staged, 'require("dms.outputs")\n' + LUA_STATIC_MONITOR.sub("", original))
    staged.chmod(source.stat().st_mode & 0o777)
    return staged


def rollback(stage, homes, dry_run):
    backup = latest_backup(homes["state"])
    marker = backup / "rolled-back"
    print(f"最近一次安装备份 {backup}")
    if exists(marker):
        print("这次安装已经回滚。")
        return
    entries = manifest_entries(backup, homes)
    generated_outputs = any(relative == OUTPUTS and source is None for _, relative, source, _ in entries)
    config_outputs = homes["config"] / OUTPUTS
    changed = []
    for bucket, relative, source, target in entries:
        if relative in DISPLAY_FILES:
            print(f"保留显示器配置 {target}")
            continue
        if relative in DISPLAY_FIELDS:
            source = restore_dux_file(source, target, relative, stage / bucket / relative)
        if relative == HYPR_ENTRY and generated_outputs:
            source = restore_hypr_entry(source, config_outputs, stage / bucket / relative)
        had_file = exists(target)
        if (source is None and had_file) or (source is not None and not unchanged(source, target)):
            changed.append((bucket, relative, source, target, had_file))
    if dry_run:
        for _, _, source, target, _ in changed:
            print(f"{'恢复' if source else '移除'} {target}")
        print(f"预计变更 {len(changed)} 个文件。")
        return
    if changed:
        checkpoint = Path(tempfile.mkdtemp(prefix="before-rollback-", dir=backup))
        snapshot(changed, checkpoint)
        print(f"回滚前快照 {checkpoint}", flush=True)
        change_files(changed, checkpoint)
    marker.touch()
    print(f"回滚完成，共变更 {len(changed)} 个文件。请重新登录 Hyprland。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="预览文件变更，不写入用户配置")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--config-only", action="store_true", help="只安装配置，不编译插件")
    mode.add_argument("--rollback", action="store_true", help="回滚最近一次安装并保留当前显示器设置")
    args = parser.parse_args()
    if os.geteuid() == 0 and not args.dry_run:
        parser.error("请使用目标桌面的普通用户运行，勿用 sudo。")
    home = Path.home()
    homes = {
        "config": xdg_path("XDG_CONFIG_HOME", home / ".config"),
        "data": xdg_path("XDG_DATA_HOME", home / ".local/share"),
        "state": xdg_path("XDG_STATE_HOME", home / ".local/state"),
    }
    with tempfile.TemporaryDirectory(prefix="hyprland-stacking-") as temporary:
        stage = Path(temporary)
        if args.dry_run:
            if args.rollback:
                rollback(stage, homes, True)
            else:
                stage_desktop(stage, homes)
                if not args.config_only:
                    print("正式安装还会编译 Qt 6 和 GTK 3 模块。原生窗口插件在登录 Hyprland 后检测、编译和验证。")
                apply(stage, homes, True)
            return
        if args.rollback:
            if not (homes["state"] / BACKUPS).is_dir():
                latest_backup(homes["state"])
        else:
            stage_outputs(homes["config"], stage / "config" / OUTPUTS, report=False)
            if not args.config_only:
                compile_modules(stage)
        lock_path = homes["state"] / BACKUPS.parent / ".install.lock"
        lock_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with lock_path.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if args.rollback:
                rollback(stage, homes, False)
            else:
                stage_desktop(stage, homes)
                apply(stage, homes, False)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"操作未完成。{error}")
