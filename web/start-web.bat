@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo   暖爪咖啡 · 文案工具 网页版
echo ============================================
echo.
echo   启动后浏览器打开：http://127.0.0.1:8000
echo   要停止：在这个窗口按 Ctrl+C
echo.

set PYTHON=C:\Users\wjy\AppData\Local\Programs\Python\Python312\python.exe

"%PYTHON%" -m uvicorn app:app --host 127.0.0.1 --port 8000

pause
