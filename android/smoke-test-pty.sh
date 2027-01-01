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
: > "$TAGGED_LOG"
: > "$FULL_LOG"
while [ "$attempt" -lt 90 ]; do
  # Read the complete recent log buffer first, then extract UMA markers.
  # Filtering inside logcat previously returned an empty stream on the slow emulator.
  timeout 15s adb logcat -d -v brief -t 4000 > "$FULL_LOG" 2>/dev/null || true
  grep -E "UMA_PTY|UMA_PYTHON|UMA_APP" "$FULL_LOG" > "$TAGGED_LOG" || true

  if grep -q "PYTHON_RUNTIME_FAILED" "$TAGGED_LOG" || grep -q "OPERATIONS_STUDIO_NOT_READY" "$TAGGED_LOG"; then
    break
  fi

  ready=true
  for marker in PYTHON_RUNTIME_READY PYTHON_CORE_IMPORTS_OK PYTHON_SUBPROCESS_OK OPERATIONS_STUDIO_SERVER_READY PYTHON_CORE_PTY_OK; do
    if ! grep -q "$marker" "$TAGGED_LOG"; then
      ready=false
      break
    fi
  done
  if [ "$ready" = "true" ]; then
    break
  fi

  attempt=$((attempt + 1))
  sleep 2
done

timeout 15s adb logcat -d -v brief -t 4000 > "$FULL_LOG" 2>/dev/null || true
grep -E "UMA_PTY|UMA_PYTHON|UMA_APP" "$FULL_LOG" > "$TAGGED_LOG" || true
timeout 10s adb logcat -b crash -d -v time > "$CRASH_LOG" 2>/dev/null || true
echo "===== UMA TAGGED LOGS ====="
cat "$TAGGED_LOG"
echo "===== ANDROID CRASH BUFFER ====="
cat "$CRASH_LOG"

if ! grep -q "PYTHON_RUNTIME_READY" "$TAGGED_LOG"; then
  echo "UMA Python runtime did not report readiness."
  echo "===== UMA / APP / RUNTIME LOGCAT ====="
  grep -Ei "UMA_|com\\.uma\\.mobile|AndroidRuntime|FATAL EXCEPTION|Fatal signal|ANR in|OutOfMemory" "$FULL_LOG" | tail -n 300 || true
  echo "===== ANDROID ACTIVITY STATE ====="
  timeout 10s adb shell dumpsys activity activities | tail -n 120 || true
  exit 1
fi

for marker in PYTHON_RUNTIME_READY PYTHON_CORE_IMPORTS_OK PYTHON_SUBPROCESS_OK OPERATIONS_STUDIO_SERVER_READY PYTHON_CORE_PTY_OK; do
  if ! grep -q "$marker" "$TAGGED_LOG"; then
    echo "Missing Android smoke marker: $marker"
    echo "===== UMA / APP / RUNTIME LOGCAT ====="
    grep -Ei "UMA_|com\\.uma\\.mobile|AndroidRuntime|FATAL EXCEPTION|Fatal signal|ANR in|OutOfMemory" "$FULL_LOG" | tail -n 300 || true
    exit 1
  fi
done

if ! adb shell pidof "$APP_ID" >/dev/null 2>&1; then
  echo "UMA app process exited after startup."
  grep -Ei "UMA_|com\\.uma\\.mobile|AndroidRuntime|FATAL EXCEPTION|Fatal signal" "$FULL_LOG" | tail -n 300 || true
  exit 1
fi

echo "UMA Android runtime, Operations Studio and Python PTY smoke test passed."
