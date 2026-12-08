#!/usr/bin/env bash
# صفحهٔ مجازی + VNC + noVNC روی پورت ۶۰۸۰
set -e
Xvfb ${DISPLAY} -screen 0 ${RESOLUTION} &
sleep 1
x11vnc -display ${DISPLAY} -forever -shared -nopw -rfbport 5900 &
websockify --web=/usr/share/novnc 6080 localhost:5900 &
exec firefox-esr --no-remote
