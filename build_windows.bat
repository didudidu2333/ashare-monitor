@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在安装打包依赖 PyInstaller 与 requests...
python -m pip install -r requirements.txt pyinstaller
echo 正在打包单文件 Windows EXE...
python -m PyInstaller --noconfirm --onefile --windowed --name AShareMonitor ashare_monitor.pyw
echo.
if exist "dist\AShareMonitor.exe" (
    echo 打包完成：dist\AShareMonitor.exe
) else (
    echo 打包失败，请检查上方错误信息。
)
pause
