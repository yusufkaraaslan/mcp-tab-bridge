#!/usr/bin/env bash
# Reproduce the experiment on an isolated GNOME Wayland display.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
LAB=$(mktemp -d /tmp/little-zen.XXXXXXXX)
export LAB
export TEST_DISPLAY="wayland-zen-test-${LAB##*.}"
export PYTHONDONTWRITEBYTECODE=1
cleanup() {
    if [[ -n ${zen:-} ]]; then
        kill "$zen" 2>/dev/null || true
        wait "$zen" 2>/dev/null || true
    fi
    if [[ -s $LAB/mutter.pid ]]; then
        kill "$(cat "$LAB/mutter.pid")" 2>/dev/null || true
    fi
    wait "$compositor" 2>/dev/null || true
    rm -r -- "$LAB"
}
env -u DISPLAY -u WAYLAND_DISPLAY dbus-run-session -- bash -c '
    printf "DBUS_SESSION_BUS_ADDRESS=%s\n" "$DBUS_SESSION_BUS_ADDRESS" > "$LAB/bus"
    echo $$ > "$LAB/mutter.pid"
    export GIO_USE_VFS=local
    exec mutter --headless --no-x11 --virtual-monitor 1920x1200 --wayland-display "$TEST_DISPLAY"
' >"$LAB/mutter.log" 2>&1 &
compositor=$!
trap cleanup EXIT
for i in {1..100}; do
    [[ -S "$XDG_RUNTIME_DIR/$TEST_DISPLAY" ]] && break
    sleep .1
done
[[ -S "$XDG_RUNTIME_DIR/$TEST_DISPLAY" ]] || { tail "$LAB/mutter.log"; exit 1; }
mkdir "$LAB/profile" "$LAB/home"
cp user.js "$LAB/profile/"
export BRIDGE_BROWSER=zen
app=app.zen_browser.zen
if [[ ${2:-} == firefox ]]; then
    [[ ${1:-} == --focus ]] || exit 2
    export BRIDGE_BROWSER=firefox
    app=org.mozilla.firefox
fi
if [[ ${1:-} == --focus ]]; then
    # The test driver normally makes background windows pretend to have focus.
    echo 'user_pref("focusmanager.testmode", false);' >> "$LAB/profile/user.js"
    export FOCUS_TEST=1
fi
env -u DISPLAY WAYLAND_DISPLAY="$TEST_DISPLAY" flatpak run --nosocket=x11 --nosocket=fallback-x11 \
    --socket=wayland --filesystem="$LAB" --env=HOME="$LAB/home" --env=MOZ_NO_REMOTE=1 --env=MOZ_ENABLE_WAYLAND=1 \
    "$app" -no-remote -new-instance -profile "$LAB/profile" \
    --remote-debugging-port 0 >"$LAB/zen.log" 2>&1 &
zen=$!
for i in {1..200}; do
    [[ -s $LAB/profile/WebDriverBiDiServer.json ]] && break
    sleep .1
done
[[ -s $LAB/profile/WebDriverBiDiServer.json ]] || { tail "$LAB/zen.log"; exit 1; }
sleep 3
PYTHONPATH=../../src python3 -u experiment.py || { tail -12 "$LAB/zen.log"; exit 1; }
