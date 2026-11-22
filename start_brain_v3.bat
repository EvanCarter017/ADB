@echo off
chcp 65001 >nul
title Peptides Ad Brain V3.0 — 多肽独立站矩阵广告数据大脑（全动态解耦版）
cd /d "%~dp0"

echo ================================================================================
echo   Peptides Ad Brain V3.0 — 自营交易室量化决策 · 双轨审图生链 · 60秒拒付抢救中枢
echo   四死全活架构 ^| M:N 时效排班 ^| 分国家动态保本 CPA ^| 独立站探针 API 双向闭环
echo ================================================================================
echo.
echo   [工作台地址]  http://127.0.0.1:8890/
echo   [超管总控台]  admin  / peptides888   (全局双口径ROI、权重审批、1变N裂变、字典热配置)
echo   [一线投手台]  MG / GH / LM / LJ / YANG / DG  密码: buyer123  (M:N 站点物理隔离)
echo   [私域抢救台]  CS1    / cs123         (60秒大单拒付黄金抢救与 WhatsApp 二转录入)
echo.

start "" "http://127.0.0.1:8890/"
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8890
pause
