# Synology Drive HiDPI (Umbriel)

Synology Drive Client is Qt5/X11. With Umbriel `xwayland_native_resolution = true`,
it sees the physical pixel grid and ignores compositor fractional scale
(currently eDP-1 `scale = 1.75`), so the UI looks tiny.

## Fix

Launch with:

```
QT_AUTO_SCREEN_SCALE_FACTOR=0 QT_SCALE_FACTOR=1.75
```

Install:

```bash
cp applications/synology-drive.desktop ~/.local/share/applications/
# Replace the vendor symlink under ~/.config/autostart/ (do not leave the
# /opt/Synology/... symlink — it starts without QT_SCALE_FACTOR and wins).
rm -f ~/.config/autostart/synology-drive-autostart.desktop
cp applications/synology-drive-autostart.desktop ~/.config/autostart/
# Optional: hide any duplicate synology-drive.desktop autostart entry.
update-desktop-database ~/.local/share/applications
env QT_AUTO_SCREEN_SCALE_FACTOR=0 QT_SCALE_FACTOR=1.75 synology-drive restart
```

After a Synology package upgrade, re-check that the autostart entry is still a
real file (not a symlink back to `/opt/Synology/...`).

# Kvantum Manager on COSMIC Wayland

Switching from KvRoughGlass to KvArc triggered a crash in the KF6 6.24.0
Wayland blur plugin with Kvantum 1.1.6. The [launcher](kvantummanager)
disables `ext_background_effect_manager_v1` for the manager on COSMIC
Wayland. It leaves the selected theme and global Qt settings intact.

Run from the repository root. If you already have a custom desktop entry,
edit its `Exec` line to point to the installed launcher instead of replacing it.

```sh
install -Dm755 applications/kvantummanager "$HOME/.local/bin/kvantummanager"
mkdir -p "$HOME/.local/share/applications"
sed "s|^Exec=kvantummanager$|Exec=$HOME/.local/bin/kvantummanager|" \
    /usr/share/applications/kvantummanager.desktop \
    > "$HOME/.local/share/applications/kvantummanager.desktop"
```

Reopen the manager from the application menu. To test the native blur path
after a KF6 update, run `KVANTUM_MANAGER_NATIVE_BLUR=1 ~/.local/bin/kvantummanager`.
