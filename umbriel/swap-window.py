#!/usr/bin/env python3
"""Swap the focused window with a directional neighbor in Umbriel."""

import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys


def action(*args):
    subprocess.run(('/usr/bin/umbriel', 'msg', *args), check=True, stdout=subprocess.DEVNULL)


def windows():
    return json.loads(subprocess.check_output(('/usr/bin/umbriel', 'windows', '--json')))


def center(window, axis, extent):
    return 2 * window[axis] + window[extent]


def nearest_neighbor(source, candidates, direction):
    along, across = ('xw', 'yh') if direction in ('left', 'right') else ('yh', 'xw')
    sign = -1 if direction in ('left', 'up') else 1

    def distance(target):
        axis, extent = across
        gap = max(0, source[axis] - target[axis] - target[extent], target[axis] - source[axis] - source[extent])
        along_distance = abs(center(target, *along) - center(source, *along))
        across_distance = abs(center(target, *across) - center(source, *across))
        return gap, along_distance, across_distance

    forward = (target for target in candidates if sign * (center(target, *along) - center(source, *along)) > 0)
    return min(forward, key=distance, default=None)


def eligible(window):
    return (window['floating'] and window['visible'] and not window['minimized']
            and not window['maximized'] and not window['fullscreen'] and not window['pinned']
            and not window['scratchpad'] and not window['parent'])


def move_to(window, target):
    action('window-move-by', str(target['x'] - window['x']), str(target['y'] - window['y']), '--window', window['id'])


def swap_regions(source, target):
    action('window-focus', target['id'])
    try:
        action('window-set-region', source['region'])
        try:
            action('window-focus', source['id'])
            action('window-set-region', target['region'])
        except subprocess.CalledProcessError:
            action('window-focus', target['id'])
            action('window-set-region', target['region'])
            raise
    finally:
        action('window-focus', source['id'])


def swap(direction):
    listed = windows()
    focused = next((window for window in listed if window['active']), None)
    if focused is None:
        return
    if not focused['floating']:
        action(f'window-swap-{direction}')
        return
    if not eligible(focused):
        return

    candidates = (window for window in listed if eligible(window)
                  and window['workspace'] == focused['workspace'] and window['output'] == focused['output'])
    target = nearest_neighbor(focused, candidates, direction)
    if target is None:
        return
    if focused['region'] and target['region']:
        swap_regions(focused, target)
        return

    move_to(focused, target)
    try:
        move_to(target, focused)
    except subprocess.CalledProcessError:
        moved = next((window for window in windows() if window['id'] == focused['id']), None)
        if moved is not None:
            move_to(moved, focused)
        raise


if __name__ == '__main__':
    lock_path = Path(os.environ['XDG_RUNTIME_DIR']) / 'umbriel-swap-window.lock'
    with lock_path.open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        swap(sys.argv[1])
