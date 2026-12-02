@echo off
rem Double-click to play. Options: add -Fullscreen, -Volume 50, -SpuLighting
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\play.ps1" %*
pause
