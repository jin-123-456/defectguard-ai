@echo off
chcp 65001 >nul
echo ================================================
echo   DefectGuard AI - 一键启动 (本地开发模式)
echo   无需 Docker，SQLite + 本地存储
echo ================================================
echo.

:: Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到 Python，请先安装 Python 3.9+
    pause
    exit /b 1
)

:: Check Node
node --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到 Node.js，请先安装 Node.js 18+
    pause
    exit /b 1
)

echo [1/3] 安装后端依赖...
cd /d "%~dp0backend"
pip install -r requirements.txt >nul 2>&1
echo       完成

echo [2/3] 安装前端依赖...
cd /d "%~dp0frontend"
call npm install --legacy-peer-deps >nul 2>&1
echo       完成

echo [3/3] 启动服务...
echo.
echo   后端: http://localhost:8000
echo   前端: http://localhost:3000
echo   API文档: http://localhost:8000/docs
echo.
echo   按 Ctrl+C 停止所有服务
echo ================================================

:: Start backend
cd /d "%~dp0backend"
start "DefectGuard-API" cmd /c "python run_dev.py"

:: Wait for backend
timeout /t 5 /nobreak >nul

:: Start frontend
cd /d "%~dp0frontend"
start "DefectGuard-Frontend" cmd /c "npx vite --port 3000 --host"

echo.
echo 服务已启动！浏览器访问 http://localhost:3000
pause
