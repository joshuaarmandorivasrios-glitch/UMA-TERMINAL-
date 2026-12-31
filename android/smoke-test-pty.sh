#!/bin/sh
set -eu

APP_ID="com.uma.mobile.debug"
ACTIVITY="$APP_ID/com.uma.mobile.MainActivity"
TAGGED_LOG="/tmp/uma-pty-smoke.log"
FULL_LOG="/tmp/uma-full-logcat.log"

adb wait-for-device
adb logcat -c
adb install -r android/app/build/outputs/apk/debug/app-debug.apk
adb shell am force-stop "$APP_ID"
adb shell am start -n "$ACTIVITY"

attempt=0
while [ "$attempt" -lt 90 ]; do
  adb logcat -d -s UMA_PTY:I UMA_PTY:E UMA_PYTHON:I UMA_PYTHON:E UMA_APP:I UMA_APP:E > "$TAGGED_LOG"
  if grep -q "OPERATIONS_STUDIO_READY" "$TAGGED_LOG"; then
    break
  fi
  if grep -q "PYTHON_RUNTIME_FAILED" "$TAGGED_LOG" || grep -q "OPERATIONS_STUDIO_NOT_READY" "$TAGGED_LOG"; then
    break
  fi
  attempt=$((attempt + 1))
  sleep 1
done

adb logcat -d -v time > "$FULL_LOG"
echo "===== UMA TAGGED LOGS ====="
cat "$TAGGED_LOG"

if ! grep -q "PYTHON_RUNTIME_READY" "$TAGGED_LOG"; then
  echo "===== FULL ANDROID LOGCAT (STARTUP FAILURE) ====="
  tail -n 1200 "$FULL_LOG"
  adb shell dumpsys activity activities | tail -n 120
  exit 1
fi

for marker in PYTHON_CORE_IMPORTS_OK PYTHON_SUBPROCESS_OK OPERATIONS_STUDIO_SERVER_READY OPERATIONS_STUDIO_READY PYTHON_CORE_PTY_OK; do
  if ! grep -q "$marker" "$TAGGED_LOG"; then
    echo "Missing Android smoke marker: $marker"
    echo "===== FULL ANDROID LOGCAT ====="
    tail -n 1200 "$FULL_LOG"
    exit 1
  fi
done

echo "UMA Android runtime, Operations Studio and Python PTY smoke test passed."
