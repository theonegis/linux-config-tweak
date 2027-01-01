#!/usr/bin/env python3
"""Install the WPS launchers and the optional editor theme and X11 adapters for this user."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
LIB = HOME / ".local/lib/wps-xwayland"
BIN = HOME / ".local/bin"
APPS = HOME / ".local/share/applications"
STATE = HOME / ".local/state/wps-xwayland"
TOOLS = {"prometheus": "wps", "wps": "wps", "et": "et", "wpp": "wpp", "pdf": "wpspdf"}


def fingerprint(path):
    if path.is_symlink():
        return "link:" + os.readlink(path)
    if path.is_file():
        return hashlib.sha256(path.read_bytes()).hexdigest()
    if path.exists():
        raise ValueError(f"路径不是普通文件 {path}")
    return None


def refresh():
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(APPS)], check=True)


def replace(path, content, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        if isinstance(content, Path):
            staged.symlink_to(content)
        else:
            staged.write_bytes(content)
            staged.chmod(mode)
        staged.replace(path)


def desktop_files():
    desktop = HOME / "Desktop"
    if shutil.which("xdg-user-dir"):
        name = subprocess.check_output(["xdg-user-dir", "DESKTOP"], text=True).strip()
        if name and Path(name).is_relative_to(HOME):
            desktop = Path(name)
    for component, tool in TOOLS.items():
        filename = f"wps-office-{component}.desktop"
        for dest in (APPS / filename, desktop / filename):
            if dest.is_symlink():
                raise ValueError(f"请先检查符号链接 {dest}")
            source = dest if dest.is_file() else Path("/usr/share/applications") / filename
            if not source.is_file() or (dest.parent != APPS and source != dest):
                continue
            data = source.read_text()
            old = f"Exec=/usr/bin/{tool} "
            new = f"Exec={BIN / tool} "
            if new not in data and old not in data:
                raise ValueError(f"保留自定义启动命令，未覆盖 {dest}")
            yield dest, (data.replace(old, new).encode(), source.stat().st_mode & 0o777)


def plan(tmp):
    files = {LIB / "launch": ((ROOT / "launch").read_bytes(), 0o755)}
    for tool in sorted(set(TOOLS.values())):
        if not os.access("/usr/bin/" + tool, os.X_OK):
            raise ValueError(f"未安装 /usr/bin/{tool}")
        path = BIN / tool
        if fingerprint(path) is not None and path.resolve() != LIB / "launch":
            raise ValueError(f"保留已有启动程序 {path}")
        files[path] = (LIB / "launch", None)
    files.update(desktop_files())
    output = tmp / "options.so"
    subprocess.run(["sh", ROOT / "theme/build.sh", output], check=True)
    for src in sorted((ROOT / "arc-art").glob("*.svg")):
        files[LIB / "arc-art" / src.name] = (src.read_bytes(), 0o644)
    for name in ("entry.cpp", "style.cpp", "options.inc", "build.sh", "README.md"):
        files[LIB / "options-src" / name] = ((ROOT / "theme" / name).read_bytes(), 0o644)
    files[LIB / "options-theme.so"] = ((tmp / "options-theme.so").read_bytes(), 0o755)
    files[LIB / "options.so"] = (output.read_bytes(), 0o755)
    for component in ("cursor", "splash"):
        output = tmp / f"{component}.so"
        subprocess.run(["sh", ROOT / component / "build.sh", output], check=True)
        files[LIB / output.name] = (output.read_bytes(), 0o755)
    return files


def restore(backup):
    backup = backup.resolve()
    if backup.parent != STATE.resolve() or not backup.name.startswith("install-"):
        raise ValueError("请指定本脚本生成的备份目录")
    records = json.loads((backup / "manifest.json").read_text())
    for dest, expected in records.items():
        path = Path(dest)
        if not path.is_relative_to(HOME) or fingerprint(path) != expected:
            raise ValueError(f"安装后文件有改动，停止回退 {path}")
    for dest in reversed(records):
        path = Path(dest)
        original = backup / path.relative_to(HOME)
        if original.is_file():
            replace(path, original.read_bytes(), original.stat().st_mode & 0o777)
        else:
            path.unlink()
    refresh()


def install():
    with tempfile.TemporaryDirectory() as tmp:
        files = plan(Path(tmp))
    changes = {}
    for path, (data, mode) in files.items():
        if path.is_symlink() and not isinstance(data, Path):
            raise ValueError(f"请先检查符号链接 {path}")
        if isinstance(data, Path):
            if path.is_symlink():
                continue
        elif path.is_file() and data == path.read_bytes() and (mode != 0o755 or os.access(path, os.X_OK)):
            continue
        changes[path] = (data, mode)
    if not changes:
        print("启动入口和样式已是当前版本")
        return
    STATE.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(dir=STATE, prefix="install-"))
    print("备份目录", backup)
    manifest = {}
    for path in changes:
        original = backup / path.relative_to(HOME)
        if path.is_file():
            original.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, original)
    try:
        for path, (data, mode) in changes.items():
            replace(path, data, mode)
            manifest[str(path)] = fingerprint(path)
        refresh()
    finally:
        (backup / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print("已安装。请完全退出 WPS 后重新打开。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restore", type=Path, metavar="BACKUP")
    args = parser.parse_args()
    if args.restore:
        restore(args.restore)
    else:
        install()
