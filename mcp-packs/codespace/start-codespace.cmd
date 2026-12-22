@echo off
setlocal
if "%~1"=="" (
  echo Usage: start-codespace.cmd "C:\path\to\repo" [port]
  node "%~dp0scripts\companion-server.mjs"
) else if "%~2"=="" (
  node "%~dp0scripts\companion-server.mjs" --dir "%~1"
) else (
  node "%~dp0scripts\companion-server.mjs" --dir "%~1" --port %~2
)
