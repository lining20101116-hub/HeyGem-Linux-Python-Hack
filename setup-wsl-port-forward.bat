@echo off
setlocal enabledelayedexpansion

:: =====================================================
:: WSL2 端口转发设置脚本（双击运行）
:: =====================================================

:: 请求管理员权限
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

    set LISTEN_IP=192.168.1.2
    set PORTS=11996 8880 8881 8882 8883

    :: 获取 WSL2 IP
    for /f "tokens=1" %%i in ('wsl hostname -I 2^>nul') do set WSL_IP=%%i
    if "%WSL_IP%"=="" (
        echo ?? 错误：无法获取 WSL2 的 IP 地址。
        goto End
    )

    echo ?? WSL2 IP: %WSL_IP%

    :: 删除旧规则
    for %%p in (%PORTS%) do (
        netsh interface portproxy delete v4tov4 listenport=%%p listenaddress=%LISTEN_IP% >nul 2>&1
        netsh advfirewall firewall delete rule name="WSL2 Port %%p" >nul 2>&1
    )

    :: 添加新规则
    for %%p in (%PORTS%) do (
        netsh interface portproxy add v4tov4 listenport=%%p listenaddress=%LISTEN_IP% connectport=%%p connectaddress=%WSL_IP% >nul
        if !errorlevel! equ 0 (
            netsh advfirewall firewall add rule name="WSL2 Port %%p" dir=in action=allow protocol=TCP localport=%%p >nul
            echo ?? 成功: %LISTEN_IP%:%%p ^-> %WSL_IP%:%%p
        ) else (
            echo ?? 失败: 无法添加端口 %%p 的转发规则
        )
    )
    :: === 新增：开启新窗口运行 WSL 命令 ===
    start "heygem" wsl
:End
    pause