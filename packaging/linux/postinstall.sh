#!/bin/sh
# Runs as root after the package is installed. Your own settings and Python packages are set up per user, by
# `clove --setup` (or the first `clove`), in your home folder, so nothing here touches them.
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q /usr/share/icons/hicolor 2>/dev/null
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications 2>/dev/null
echo "CLOVE is installed. Each person who uses it runs:  clove --setup"
exit 0
