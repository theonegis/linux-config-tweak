#!/usr/bin/python3
"""AC-only automatic performance mode for COSMIC and system76-power."""
import os
from pathlib import Path
import sys
import time

import dbus

INTERFACE = "org.freedesktop.UPower.PowerProfiles"
OBJECT = "/org/freedesktop/UPower/PowerProfiles"
INTERVAL = 5
HIGH, LOW = 0.40, 0.20
UP, DOWN = 3, 12
MANUAL_PAUSE = 300


def on_ac(supplies=Path("/sys/class/power_supply")):
    # Require positive evidence of mains power. A full battery may not be charging.
    for supply in supplies.iterdir():
        try:
            if (supply / "type").read_text().strip() in {"Mains", "USB_PD"}:
                if (supply / "online").read_text().strip() == "1":
                    return True
        except OSError:
            continue
    return False


def safe_brightness(root=Path("/sys/class")):
    # system76-power's Balanced profile can dim screens and keyboard LEDs.
    for folder, pattern, limit in [("backlight", "*", 40), ("leds", "*kbd_backlight*", 50)]:
        for device in (root / folder).glob(pattern):
            try:
                maximum = int((device / "max_brightness").read_text())
                current = int((device / "brightness").read_text())
            except (ValueError, OSError):
                return False
            if maximum <= 0 or current > maximum * limit // 100:
                return False
    return True


def cpu_ticks():
    with open("/proc/stat") as stats:
        # guest times are already part of user and nice. Don't count iowait as work.
        fields = list(map(int, stats.readline().split()[1:9]))
    return sum(fields), fields[3] + fields[4]


def utilization(old, new):
    total = new[0] - old[0]
    idle = new[1] - old[1]
    return 1 - idle / total if 0 <= idle <= total and total > 0 else None


class Profiles:
    def __init__(self):
        bus = dbus.SystemBus()
        obj = bus.get_object(INTERFACE, OBJECT, introspect=False)
        self.props = dbus.Interface(obj, dbus.PROPERTIES_IFACE)
        self.dim_blocked = False

    def current(self):
        return str(self.props.Get(INTERFACE, "ActiveProfile", timeout=3))

    def switch(self, expected, target):
        # Recheck immediately before a write, including any visible app holds.
        state = self.props.GetAll(INTERFACE, timeout=3)
        if state["ActiveProfile"] != expected or state.get("ActiveProfileHolds"):
            return False
        if target == "performance" and (state.get("PerformanceInhibited") or not on_ac()):
            return False
        if not safe_brightness():
            if not self.dim_blocked:
                print("Paused to preserve backlight brightness")
            self.dim_blocked = True
            return False
        self.dim_blocked = False
        self.props.Set(INTERFACE, "ActiveProfile", dbus.String(target, variant_level=1), timeout=5)
        if self.current() != target:
            raise RuntimeError("Power profile change was not applied")
        print(f"{expected} -> {target}")
        return True


class Policy:
    def __init__(self, profiles, marker):
        self.profiles = profiles
        self.marker = marker
        self.previous = None
        self.resume = 0
        self.count = 0

    def release(self):
        if self.marker.exists():
            if self.profiles.current() != "performance" or self.profiles.switch("performance", "balanced"):
                self.marker.unlink()
                self.previous = "balanced"
                self.count = 0

    def sample(self, ac, load, now):
        current = self.profiles.current()
        if self.previous is not None and current != self.previous:
            self.marker.unlink(missing_ok=True)
            self.resume = now + MANUAL_PAUSE
            self.count = 0
            print(f"External profile change to {current}, pausing automatic boosts")
        self.previous = current
        if self.marker.exists():
            self.count = self.count + 1 if load is not None and load <= LOW else 0
            if not ac or self.count >= DOWN:
                self.release()
        elif current == "balanced" and ac and now >= self.resume and load is not None and load >= HIGH:
            self.count += 1
            if self.count >= UP:
                self.count = 0
                # ExecStopPost can recover a boost even after abnormal termination.
                if self.profiles.switch("balanced", "performance"):
                    self.marker.touch()
                    self.previous = "performance"
        else:
            self.count = 0


def main():
    profiles = Profiles()
    if sys.argv[1:] == ["profile"]:
        print(profiles.current())
        return
    if sys.argv[1:] in (["balanced"], ["performance"]):
        target = sys.argv[1]
        source = "balanced" if target == "performance" else "performance"
        if profiles.current() != target and not profiles.switch(source, target):
            sys.exit("Profile unchanged. Check brightness, AC power and manual profile selection.")
        return

    policy = Policy(profiles, Path(os.environ["RUNTIME_DIRECTORY"]) / "boost")
    if sys.argv[1:] == ["release"]:
        policy.release()
        return
    if sys.argv[1:]:
        sys.exit("Invalid argument")
    old = cpu_ticks()
    while True:
        time.sleep(INTERVAL)
        new = cpu_ticks()
        policy.sample(on_ac(), utilization(old, new), time.monotonic())
        old = new


if __name__ == "__main__":
    main()
