@echo off
chcp 65001 >nul
echo ================================================
echo   DefectGuard AI - Docker 部署
echo   需要 Docker Desktop 已安装并运行
echo ================================================
echo.

:: Check Docker
docker --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到 Docker，请先安装 Docker Desktop
    echo 下载: https://www.docker.com/products/docker-desktop
    pause
    exit /b 1
)

echo [1/3] 停止旧容器...
docker-compose down 2>nul

echo [2/3] 构建并启动所有服务...
docker-compose up -d --build

echo [3/3] 等待服务就绪...
timeout /t 10 /nobreak >nul

echo.
echo ================================================
echo   部署完成！访问地址:
echo.
echo   前端:     http://localhost:3000
echo   API文档:  http://localhost:8000/docs
echo   MinIO:    http://localhost:9001
echo ================================================
pause
