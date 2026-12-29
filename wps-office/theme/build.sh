#!/bin/sh
set -eu
cd "$(dirname "$0")"
qt=${QT5_INCLUDE:-/usr/include/x86_64-linux-gnu/qt5}
g++ -std=c++17 -Wall -O2 -fPIC -shared -DQT_NO_DEBUG "-DARC_ART=\"$HOME/.local/lib/wps-xwayland/arc-art\"" -DQT_NO_VERSION_TAGGING -DQT_NAMESPACE=kso_qt \
    -I"$qt" -I"$qt/QtCore" -I"$qt/QtGui" -I"$qt/QtWidgets" style.cpp -o "${1:-options.so}" -Wl,-z,defs -ldl
