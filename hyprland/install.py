#!/usr/bin/env python3
"""Install the Hyprland and Dux stacking configuration for the current user."""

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
NATIVE_PLUGIN = "hypr/plugins/native-window-controls-0.57.2-v1.9.so"
TRAY = Path("dms/tray-uniform")
TRAY_LIBRARY = TRAY / "modules/TrayArtwork/libtrayartwork.so"
TRAY_UNIT = Path("systemd/user/dms.service.d/60-tray-uniform.conf")
GTK_MODULE = Path("gtk-3.0/modules/libdesktop-theme.so")
DMS_WANTS = Path("systemd/user/hyprland-session.target.wants/dms.service")

LUA_STRING = r"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')"""
LUA_NUMBER = r"[-+]?\d+(?:\.\d+)?"
LUA_FIELD = rf"\s*\w+\s*=\s*(?:{LUA_STRING}|{LUA_NUMBER}|true|false)\s*"
LUA_STATIC_MONITOR = re.compile(
    rf"^hl\.monitor\(\s*\{{{LUA_FIELD}(?:,{LUA_FIELD})*,?\s*\}}\s*\)[ \t]*;?[ \t]*(?:--[^\n]*)?$",
    re.M,
)
LUA_DISPLAY_RULE = re.compile(r"\bhl\.(?:monitor|monitor_rule)\b|\bhl\.workspace_rule\s*\(\s*\{[^}]*\bmonitor\s*=", re.S)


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
            code = re.sub(r"(?m)^[ \t]*--[^\n]*", "", contents)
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
        write(destination, "-- Display rules migrated from this machine's Hyprland configuration.\n" + "\n".join(calls) + "\n")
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
    config, data = stage / "config", stage / "data"
    gpp, cc, pkg = (path_command(name) for name in ("g++", "cc", "pkg-config"))
    version = json.loads(subprocess.check_output([hyprland, "--version-json"], text=True))["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or tuple(map(int, version.split("."))) < (0, 57, 2):
        raise ValueError(f"需要 Hyprland 0.57.2 或更新的 Lua 版本，当前为 {version}")

    def flags(*args):
        return shlex.split(subprocess.check_output([pkg, *args], text=True))

    def build_module(compiler, args, output):
        output.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([compiler, "-O2", "-fPIC", "-shared", *args, "-o", output], check=True)

    if version == "0.57.2":
        headers = subprocess.check_output([pkg, "--modversion", "hyprland"], text=True).strip()
        if headers != version:
            raise ValueError(f"Hyprland {version} 与开发头文件 {headers} 版本不一致")
        source = ROOT / "config/hypr/plugins/native-window-controls.cpp"
        build_module(gpp, ["-std=c++23", *flags("--cflags", "hyprland"), source], config / NATIVE_PLUGIN)
    else:
        print(f"Hyprland {version}：跳过为 0.57.2 定制的原生窗口插件。")

    qt = ("Qt6Qml", "Qt6Quick")
    moc = Path(subprocess.check_output([pkg, "--variable=libexecdir", "Qt6Core"], text=True).strip()) / "moc"
    if not moc.is_file():
        moc = Path(path_command("moc6", "moc-qt6", "/usr/lib/qt6/moc"))
    source = ROOT / "data" / TRAY / "modules/TrayArtwork/alpha-bounds.cpp"
    subprocess.run([moc, *flags("--cflags", *qt), source, "-o", build / "alpha-bounds.moc"], check=True)
    build_module(gpp, ["-std=c++17", "-I", build, source, *flags("--cflags", "--libs", *qt)], data / TRAY_LIBRARY)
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


def stage_desktop(stage, homes):
    conf, data = stage / "config", stage / "data"
    system_data = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    applications = [Path(path) / "applications" for path in system_data.split(":") if Path(path).is_absolute()]
    have_wowtype = os.access(homes["data"] / "wowtype-runtime/usr/bin/fcitx5", os.X_OK)
    for bucket in ("config", "data", "state"):
        for source in sorted((ROOT / bucket).rglob("*")):
            if not source.is_file() and not source.is_symlink():
                continue
            relative = source.relative_to(ROOT / bucket)
            if relative in {OUTPUTS, TRAY_UNIT, Path("dms/settings.json")}:
                continue
            if any(part.startswith(".") or part == "__pycache__" for part in relative.parts) or source.suffix in {".pyc", ".so"}:
                continue
            if bucket == "state" and exists(homes["state"] / relative):
                continue
            if relative.parts[0] == "fcitx5" and relative.name == "profile":
                if not have_wowtype or exists(homes["config"] / relative):
                    continue
            if relative.name == "wowtype-fcitx5.service" and not have_wowtype:
                continue
            if relative.parts[0] == "applications" and not any((directory / relative.name).is_file() for directory in applications):
                continue
            if source.is_symlink() and not source.exists():
                print(f"跳过缺少目标的主题链接 {relative}。")
                continue
            copy(source, stage / bucket / relative)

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

    settings = Path("dms/settings.json")
    settings_source = json_object(ROOT / "config" / settings)
    settings_target = homes["config"] / settings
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
    write(conf / settings, json_text(settings_source))

    local_data = homes["data"]
    if (data / TRAY_LIBRARY).is_file() or (local_data / TRAY_LIBRARY).is_file():
        start = systemd_quote(str(local_data / TRAY / "start").replace("$", "$$"))
        unit = "[Service]\nExecStart=\n" + f"ExecStart={start}\nExecStopPost={start} service-stopped\n"
        unit += f"Environment={systemd_quote(f'XDG_DATA_HOME={local_data}')}\n"
        write(conf / TRAY_UNIT, unit)
    tray_qml = data / TRAY / "TrayItemIcon.normalized.qml"
    qml = tray_qml.read_text(encoding="utf-8").replace(
        'Quickshell.env("HOME") + "/.local/share/dms/tray-uniform/wowtype-mode.py"',
        '(Quickshell.env("XDG_DATA_HOME") || Quickshell.env("HOME") + "/.local/share") + "/dms/tray-uniform/wowtype-mode.py"',
    )
    write(tray_qml, qml)
    wow_unit = conf / "systemd/user/wowtype-fcitx5.service"
    if wow_unit.is_file():
        unit = wow_unit.read_text(encoding="utf-8").replace(
            "%h/.local/share/wowtype-runtime/run", systemd_quote(str(local_data / "wowtype-runtime/run").replace("$", "$$")),
        )
        write(wow_unit, unit)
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
    if not changed:
        print("配置已是当前版本。")
        return
    if dry_run:
        for _, _, _, target, had_file in changed:
            print(f"{'备份并替换' if had_file else '新建'} {target}")
        return

    backups = homes["state"] / "hyprland-stacking/backups"
    backups.mkdir(mode=0o700, parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix=datetime.now().strftime("%Y%m%d-%H%M%S-"), dir=backups))
    manifest = []
    for bucket, relative, _, target, had_file in changed:
        saved = Path(bucket) / relative
        if had_file:
            copy(target, backup / saved)
        manifest.append({"path": str(target), "backup": str(saved) if had_file else None})
    write(backup / "manifest.json", json_text(manifest))
    print(f"备份目录 {backup}", flush=True)

    applied = []
    try:
        for bucket, relative, source, target, had_file in changed:
            atomic_copy(source, target)
            applied.append((bucket, relative, target, had_file))
    except BaseException:
        for bucket, relative, target, had_file in reversed(applied):
            try:
                if had_file:
                    atomic_copy(backup / bucket / relative, target)
                else:
                    target.unlink()
            except OSError as error:
                print(f"未能自动恢复 {target}，可从备份还原。{error}", file=sys.stderr)
        raise
    print(f"安装完成，共写入 {len(changed)} 个文件。请重新登录 Hyprland。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="预览文件变更，不写入用户配置")
    parser.add_argument("--config-only", action="store_true", help="只安装配置，不编译插件")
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
            stage_desktop(stage, homes)
            if not args.config_only:
                print("正式安装还会编译 Qt 6、GTK 3 模块及匹配版本的 Hyprland 插件。")
            apply(stage, homes, True)
            return
        stage_outputs(homes["config"], stage / "config" / OUTPUTS, report=False)
        if not args.config_only:
            compile_modules(stage)
        lock_path = homes["state"] / "hyprland-stacking/.install.lock"
        lock_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with lock_path.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            stage_desktop(stage, homes)
            apply(stage, homes, False)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"安装未完成。{error}")
