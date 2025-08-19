@echo off
:: =====================================================
:: WSL2 端口转发设置脚本（双击运行）
:: 自动转发 192.168.10.31:5000 和 11996 到 WSL2
:: =====================================================

:: 请求管理员权限（关键！）
>nul 2>&1 "%SYSTEMROOT%\system32\cacls.exe" "%SYSTEMROOT%\system32\config\system"
if '%errorlevel%' NEQ '0' (
    echo 请求管理员权限...
    goto UACPrompt
) else ( goto Admin )

:UACPrompt
    echo Set UAC = CreateObject^("Shell.Application"^) > "%temp%\getadmin.vbs"
    echo UAC.ShellExecute "%~s0", "", "", "runas", 1 >> "%temp%\getadmin.vbs"
    "%temp%\getadmin.vbs"
    del "%temp%\getadmin.vbs"
    exit /B

:Admin
    pushd "%CD%"
    CD /D "%~dp0"

:: 开始执行
echo.
echo 正在设置 WSL2 端口转发...
echo.

:: 设置监听地址和端口
set LISTEN_IP=192.168.10.31
set PORTS=11996 5000 8880 8881 8882

:: 删除已有规则
for %%p in (%PORTS%) do (
    echo 删除旧规则: %LISTEN_IP%:%%p
    netsh interface portproxy delete v4tov4 listenport=%%p listenaddress=%LISTEN_IP% >nul 2>&1
)

:: 获取 WSL2 IP
for /f "delims=" %%i in ('wsl hostname -I 2^>nul') do set WSL_IP=%%i
if "%WSL_IP%"=="" (
    echo ❌ 错误：无法获取 WSL2 的 IP 地址。
    echo 请确保 WSL 已启动（可在命令行运行 wsl）。
    goto End
)

echo 🟢 WSL2 IP 地址: %WSL_IP%
echo.

:: 添加新规则
for %%p in (%PORTS%) do (
    echo 正在添加: %LISTEN_IP%:%%p -> %WSL_IP%:%%p
    netsh interface portproxy add v4tov4 listenport=%%p listenaddress=%LISTEN_IP% connectport=%%p connectaddress=%WSL_IP% >nul
)

:: 显示结果
echo.
echo ✅ 当前转发规则：
netsh interface portproxy show all | findstr "%LISTEN_IP%"

echo.
echo 🎉 端口转发设置完成！
echo    你可以通过以下地址访问：
echo    http://%LISTEN_IP%:11996/download/test.txt
echo    http://%LISTEN_IP%:5000/download/test.txt
echo.
pause
goto End

:End
echo.
