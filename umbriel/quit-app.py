"""Request normal closure of all windows belonging to the active Umbriel app."""

import json
import subprocess


def main():
    windows = json.loads(subprocess.check_output(["umbriel", "windows", "--json"]))
    focused = next((window for window in windows if window["focused"]), None)
    if focused is None:
        return

    app_id = focused["app_id"]
    for window in windows:
        if (app_id and window["app_id"] == app_id) or window["id"] == focused["id"]:
            subprocess.run(["umbriel", "msg", "window-close", window["id"]], check=False)


if __name__ == "__main__":
    main()
