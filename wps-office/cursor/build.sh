#!/bin/sh
set -eu
cd "$(dirname "$0")"
cc -std=gnu11 -Wall -Wextra -O2 -shared -fPIC cursor.c -Wl,-z,defs -o "${1:-cursor.so}" -lXcursor -lxcb-render -lxcb -ldl
