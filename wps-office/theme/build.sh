#!/bin/sh
set -eu
cd "$(dirname "$0")"
qt=${QT5_INCLUDE:-/usr/include/x86_64-linux-gnu/qt5}
wps=/opt/kingsoft/wps-office/office6
out=${1:-options.so}
set -- -std=c++17 -Wall -O2 -fPIC -shared -DQT_NO_DEBUG -DQT_NO_VERSION_TAGGING -DQT_NAMESPACE=kso_qt \
    -I"$qt" -I"$qt/QtCore" -I"$qt/QtGui" -I"$qt/QtWidgets" -Wl,-z,defs
# Only the editor-side library links WPS's Qt. Other processes inherit
# LD_PRELOAD, so the entry point must also load without those libraries.
g++ "$@" "-DARC_ART=\"$HOME/.local/lib/wps-xwayland/arc-art\"" style.cpp \
    -L"$wps" -lQt5WidgetsKso -lQt5GuiKso -lQt5CoreKso -o "$(dirname "$out")/options-theme.so"
g++ "$@" entry.cpp -ldl -o "$out"
