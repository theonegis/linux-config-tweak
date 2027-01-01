#!/bin/sh
set -eu
cd "$(dirname "$0")"
g++ -std=c++17 -Wall -Wextra -O2 -shared -fPIC -Wl,-z,defs splash.cpp -lxcb -ldl -o "${1:-splash.so}"
