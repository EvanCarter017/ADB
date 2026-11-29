@echo off
chcp 65001 >nul
title 广告投放工作台 V4 — Peptides Ad Brain
cd /d "%~dp0"

echo ================================================================================
echo   广告投放工作台 V4 — 美西固定 UTC-8 结算 · 独立站探针闭环 · 1-1-1 新图赛马
echo ================================================================================
echo.
echo   [本机访问]    http://127.0.0.1:8890/
echo   [局域网访问]  http://192.168.1.5:8890/
echo   [投放主管台]  admin  / peptides888
echo   [技术运维台]  tech   / tech888
echo   [一线投手台]  GH / MG / LM / LJ / YANG / DG   密码: buyer123
echo.

start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 40;$i++){try{$r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:8890/api/health; if($r.StatusCode -eq 200){Start-Process 'http://127.0.0.1:8890/'; break}}catch{}; Start-Sleep -Milliseconds 500}"
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 0.0.0.0 --port 8890
pause
