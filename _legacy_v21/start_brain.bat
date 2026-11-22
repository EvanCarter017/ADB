@echo off
chcp 65001 >nul
title Peptides Ad Brain V2.1 — 多肽广告全局数据大脑与千人千面投手带教系统
cd /d "%~dp0"

echo ============================================================================
echo   Peptides Ad Brain V2.1 — 多肽广告全局数据大脑与千人千面投手带教系统
echo   纯离线 CSV 防关联架构 ^| POAS 净利核算 ^| 3秒防炸BM安检门 ^| 收银台熔断器
echo ============================================================================
echo.
echo   [访问地址]  http://127.0.0.1:8765/
echo   [超管账号]  admin   密码: peptides888  (查看全盘 1..N 站点与老板内参)
echo   [投手账号]  b1..b5  密码: buyer123     (严格本站点隔离，越权 403 拦截)
echo.

if not exist "data\adlab.sqlite" (
    echo [初始化] 未检测到本地数据库，正在生成连续 7 天多肽实战演示数据库...
    ".venv\Scripts\python.exe" scripts\seed_peptides_workspace.py
)

start "" "http://127.0.0.1:8765/"
".venv\Scripts\python.exe" -m adlab serve --auth --host 127.0.0.1 --port 8765
pause
