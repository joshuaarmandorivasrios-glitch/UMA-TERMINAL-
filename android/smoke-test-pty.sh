#!/bin/sh
set -eu

APP_ID="com.uma.mobile.debug"
ACTIVITY="$APP_ID/com.uma.mobile.MainActivity"
TAGGED_LOG="/tmp/uma-pty-smoke.log"
FULL_LOG="/tmp/uma-full-logcat.log"
CRASH_LOG="/tmp/uma-crash-logcat.log"

echo "Waiting for Android device and completed boot..."
adb wait-for-device
boot_attempt=0
while [ "$boot_attempt" -lt 120 ]; do
  boot_state="$(timeout 8s adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)"
  if [ "$boot_state" = "1" ]; then
    break
  fi
  boot_attempt=$((boot_attempt + 1))
  sleep 2
done
if [ "$boot_state" != "1" ]; then
  echo "Android emulator did not report sys.boot_completed=1."
  adb devices -l || true
  exit 1
fi

adb logcat -c
echo "Installing UMA APK..."
adb install -r android/app/build/outputs/apk/debug/app-debug.apk
adb shell am force-stop "$APP_ID"
echo "Launching UMA..."
adb shell am start -n "$ACTIVITY"

attempt=0
: > "$TAGGED_LOG"
while [ "$attempt" -lt 120 ]; do
  # Keep earlier startup markers: the runtime can become ready before the
  # Operations Studio HTTP server finishes binding its ephemeral port.
  timeout 8s adb logcat -d -t 2500 -s UMA_PTY:I UMA_PTY:E UMA_PYTHON:I UMA_PYTHON:E UMA_APP:I UMA_APP:E >> "$TAGGED_LOG" 2>/dev/null || true
  if grep -q "OPERATIONS_STUDIO_SERVER_READY" "$TAGGED_LOG"; then
    break
  fi
  if grep -q "PYTHON_RUNTIME_FAILED" "$TAGGED_LOG" || grep -q "OPERATIONS_STUDIO_NOT_READY" "$TAGGED_LOG"; then
    break
  fi
  attempt=$((attempt + 1))
  sleep 2
done

timeout 20s adb logcat -d -v time > "$FULL_LOG" 2>/dev/null || true
timeout 10s adb logcat -b crash -d -v time > "$CRASH_LOG" 2>/dev/null || true
echo "===== UMA TAGGED LOGS ====="
cat "$TAGGED_LOG"
echo "===== ANDROID CRASH BUFFER ====="
cat "$CRASH_LOG"

if ! grep -q "PYTHON_RUNTIME_READY" "$TAGGED_LOG"; then
  echo "UMA Python runtime did not report readiness."
  echo "===== UMA / APP / RUNTIME LOGCAT ====="
  grep -Ei "UMA_|com\.uma\.mobile|AndroidRuntime|FATAL EXCEPTION|Fatal signal|ANR in|OutOfMemory" "$FULL_LOG" | tail -n 300 || true
  echo "===== ANDROID ACTIVITY STATE ====="
  timeout 10s adb shell dumpsys activity activities | tail -n 120 || true
  exit 1
fi

for marker in PYTHON_RUNTIME_READY PYTHON_CORE_IMPORTS_OK PYTHON_SUBPROCESS_OK OPERATIONS_STUDIO_SERVER_READY PYTHON_CORE_PTY_OK; do
  if ! grep -q "$marker" "$TAGGED_LOG"; then
    echo "Missing Android smoke marker: $marker"
    echo "===== UMA / APP / RUNTIME LOGCAT ====="
    grep -Ei "UMA_|com\.uma\.mobile|AndroidRuntime|FATAL EXCEPTION|Fatal signal|ANR in|OutOfMemory" "$FULL_LOG" | tail -n 300 || true
    exit 1
  fi
done

echo "UMA Android runtime, Operations Studio and Python PTY smoke test passed."
