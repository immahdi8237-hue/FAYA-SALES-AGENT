@echo off
chcp 65001 >nul
setlocal

set PYTHON=C:\Users\FAYATECH\AppData\Local\Programs\Python\Python312\python.exe
set NODE=C:\Program Files\nodejs

if not exist "%PYTHON%" (
    echo [ERROR] Python 3.12 not found. Install from: winget install Python.Python.3.12
    exit /b 1
)

echo ============================================
echo   FAYA Sales Agent - Local Dev Startup
echo ============================================
echo.

:: Start Backend
echo [1/2] Starting backend (FastAPI :8000)...
cd /d "%~dp0backend"
set NO_PROXY=
set FAYA_DATABASE_URL=sqlite:///data/faya.db
set FAYA_SECRET_KEY=local-dev-secret-key-change-in-prod
set FAYA_ENVIRONMENT=development
set FAYA_SCHEDULER_ENABLED=true
start "FAYA Backend" /min "%PYTHON%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000

timeout /t 3 /nobreak >nul

:: Start Frontend
echo [2/2] Starting frontend (Next.js :3000)...
cd /d "%~dp0frontend"
set PATH=%NODE%;%PATH%
set NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api
start "FAYA Frontend" /min "%NODE%\npx.cmd" next dev --port 3000

echo.
echo ============================================
echo   Backend:  http://127.0.0.1:8000
echo   Frontend: http://localhost:3000
echo   API Docs: http://127.0.0.1:8000/api/docs
echo.
echo   Login: admin / Faya@1403!
echo ============================================
echo.
echo Press any key to stop both servers...
pause >nul
taskkill /fi "WINDOWTITLE eq FAYA Backend" /f >nul 2>&1
taskkill /fi "WINDOWTITLE eq FAYA Frontend" /f >nul 2>&1
echo Servers stopped.
