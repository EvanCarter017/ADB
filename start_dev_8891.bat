@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [Ad Brain DEV 8891] 正在独立开发分支 feat/4layer-kb-bayes-recommender 启动服务 (http://0.0.0.0:8891)...
"D:\Ad Brain\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 0.0.0.0 --port 8891
