: << 'CMDBLOCK'
@echo off
setlocal
set "SCRIPT_DIR=%~dp0"
python -c "import sys" >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    python "%SCRIPT_DIR%session_wakeup.py"
    exit /b 0
)
py -3 -c "import sys" >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    py -3 "%SCRIPT_DIR%session_wakeup.py"
    exit /b 0
)
echo {}
exit /b 0
CMDBLOCK

case "$0" in
  */*|*\\*) SCRIPT_DIR="${0%[/\\]*}" ;;
  *) SCRIPT_DIR="." ;;
esac

if command -v python3 >/dev/null 2>&1; then
  exec python3 "${SCRIPT_DIR}/session_wakeup.py"
elif command -v python >/dev/null 2>&1; then
  exec python "${SCRIPT_DIR}/session_wakeup.py"
else
  printf '{}\n'
  exit 0
fi
