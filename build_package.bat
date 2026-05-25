@echo off
chcp 65001 >nul
setlocal

echo ========================================
echo   MT5 Observer - 完整打包脚本
echo ========================================
echo.

:: 1. 清理旧文件
echo [1/5] 清理旧构建文件...
if exist "build" rmdir /s /q "build"
if exist "dist\MT5_Observer" rmdir /s /q "dist\MT5_Observer"
if exist "output" rmdir /s /q "output"
mkdir output
echo    ✅ 缓存已清理
echo.

:: 2. PyInstaller 打包
echo [2/5] 开始 PyInstaller 打包...
echo    这可能需要 2-5 分钟，请耐心等待...
python -m PyInstaller observer.spec --clean --noconfirm
if errorlevel 1 (
    echo    ❌ PyInstaller 打包失败！
    pause
    exit /b 1
)
echo    ✅ PyInstaller 打包完成
echo.

:: 3. 检查输出
echo [3/5] 检查输出文件...
if not exist "dist\MT5_Observer\MT5_Observer.exe" (
    echo    ❌ 未找到输出文件！
    pause
    exit /b 1
)
echo    ✅ 可执行文件创建成功
echo.

:: 4. 定位 Inno Setup
echo [4/5] 查找 Inno Setup Compiler...
set "ISCC=C:\Program1\ISCC.exe"
if not exist "%ISCC%" set "ISCC=C:\Program1\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=C:\Program Files\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
    echo    ❌ 未找到 Inno Setup 6！
    echo    请先安装 Inno Setup 6: https://jrsoftware.org/isdl.php
    pause
    exit /b 1
)
echo    ✅ Inno Setup 已找到: %ISCC%
echo.

:: 5. 构建安装包
echo [5/5] 构建安装包...
"%ISCC%" installer\setup.iss
if errorlevel 1 (
    echo    ❌ 安装包构建失败！
    pause
    exit /b 1
)
echo    ✅ 安装包构建完成
echo.

:: 总结
echo ========================================
echo   打包完成！
echo ========================================
echo.
echo 输出位置:
echo   可执行文件: dist\MT5_Observer\
echo   安装包:     output\MT5_Observer_Setup_*.exe
echo.
dir output\*.exe
echo.
echo ========================================
pause
