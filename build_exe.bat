@echo off
chcp 65001 >nul
setlocal

echo ========================================
echo   MT5 Observer 打包脚本
echo ========================================
echo.

:: 1. 清理旧的构建文件
echo [1/3] 清理旧文件...
if exist "build" rmdir /s /q "build"
if exist "dist\MT5_Observer" rmdir /s /q "dist\MT5_Observer"
echo ✅ 清理完成
echo.

:: 2. PyInstaller 打包
echo [2/3] 开始 PyInstaller 打包...
echo    这可能需要 2-5 分钟，请耐心等待...
python -m PyInstaller observer.spec --clean --noconfirm
if errorlevel 1 (
    echo ❌ PyInstaller 打包失败！
    pause
    exit /b 1
)
echo ✅ PyInstaller 打包完成
echo.

:: 3. 检查输出
echo [3/3] 检查输出文件...
if exist "dist\MT5_Observer\MT5_Observer.exe" (
    echo ✅ 打包成功！
    echo.
    echo 📦 输出目录: dist\MT5_Observer\
    echo.
    dir "dist\MT5_Observer" | findstr "exe"
    echo.
    echo 💡 下一步：使用 Inno Setup 制作安装包
    echo    或者直接将 dist\MT5_Observer 文件夹分发给用户
) else (
    echo ❌ 未找到输出文件！
    pause
    exit /b 1
)

echo.
echo ========================================
echo   打包完成！
echo ========================================
pause
