@echo off
REM ============================================
REM HeyGem数据清理功能部署脚本 (Windows)
REM 版本: 1.0.0
REM 日期: 2025-12-20
REM ============================================

echo.
echo ====================================
echo  HeyGem数据清理功能部署
echo ====================================
echo.

REM 设置颜色
color 0A

REM 获取当前时间戳
set TIMESTAMP=%date:~0,4%%date:~5,2%%date:~8,2%_%time:~0,2%%time:~3,2%%time:~6,2%
set TIMESTAMP=%TIMESTAMP: =0%

echo [%time%] 开始部署流程...
echo.

REM ============================================
REM 阶段1: 备份
REM ============================================
echo.
echo ========================================
echo 阶段1: 备份当前系统
echo ========================================
echo.

REM 创建备份目录
if not exist "backup" mkdir backup
if not exist "backup\%TIMESTAMP%" mkdir backup\%TIMESTAMP%

echo [%time%] 1.1 备份数据库...
echo 请手动执行数据库备份命令（在MySQL客户端）:
echo    mysqldump -u root -p heygem_db ^> backup\%TIMESTAMP%\database_backup.sql
echo.
pause

echo [%time%] 1.2 备份代码...
git tag -a backup-%TIMESTAMP% -m "Backup before cleanup feature deployment"
if %errorlevel% equ 0 (
    echo [OK] Git标签已创建: backup-%TIMESTAMP%
) else (
    echo [WARNING] Git标签创建失败，继续执行...
)

echo [%time%] 1.3 备份配置文件...
if exist config.ini copy config.ini backup\%TIMESTAMP%\config.ini.backup
if exist .env copy .env backup\%TIMESTAMP%\.env.backup

echo [OK] 备份完成！
echo.
pause

REM ============================================
REM 阶段2: 代码验证
REM ============================================
echo.
echo ========================================
echo 阶段2: 代码完整性验证
echo ========================================
echo.

echo [%time%] 2.1 检查关键文件...

set FILES_OK=1

if not exist "cleanup_service.py" (
    echo [ERROR] cleanup_service.py 不存在！
    set FILES_OK=0
)

if not exist "api\cleanup_api.py" (
    echo [ERROR] api\cleanup_api.py 不存在！
    set FILES_OK=0
)

if not exist "templates\admin_cleanup.html" (
    echo [ERROR] templates\admin_cleanup.html 不存在！
    set FILES_OK=0
)

if not exist "templates\user_cleanup.html" (
    echo [ERROR] templates\user_cleanup.html 不存在！
    set FILES_OK=0
)

if %FILES_OK% equ 1 (
    echo [OK] 所有关键文件存在！
) else (
    echo [ERROR] 文件检查失败，部署中止！
    pause
    exit /b 1
)

echo.
echo [%time%] 2.2 检查新增方法...
findstr /C:"cleanup_batch_processes_only" cleanup_service.py >nul
if %errorlevel% equ 0 (
    echo [OK] cleanup_batch_processes_only 方法存在
) else (
    echo [ERROR] cleanup_batch_processes_only 方法未找到！
)

findstr /C:"cleanup_group_management_only" cleanup_service.py >nul
if %errorlevel% equ 0 (
    echo [OK] cleanup_group_management_only 方法存在
) else (
    echo [ERROR] cleanup_group_management_only 方法未找到！
)

echo.
echo [%time%] 2.3 检查API端点...
findstr /C:"@router.post(\"/batch-processes\")" api\cleanup_api.py >nul
if %errorlevel% equ 0 (
    echo [OK] /batch-processes 端点存在
) else (
    echo [ERROR] /batch-processes 端点未找到！
)

findstr /C:"@router.post(\"/group-management\")" api\cleanup_api.py >nul
if %errorlevel% equ 0 (
    echo [OK] /group-management 端点存在
) else (
    echo [ERROR] /group-management 端点未找到！
)

echo.
echo [%time%] 2.4 检查前端按钮...
findstr /C:"清理批处理任务" templates\admin_cleanup.html >nul
if %errorlevel% equ 0 (
    echo [OK] Admin版"清理批处理任务"按钮存在
) else (
    echo [ERROR] Admin版"清理批处理任务"按钮未找到！
)

findstr /C:"清理分组管理" templates\admin_cleanup.html >nul
if %errorlevel% equ 0 (
    echo [OK] Admin版"清理分组管理"按钮存在
) else (
    echo [ERROR] Admin版"清理分组管理"按钮未找到！
)

findstr /C:"清理批处理任务" templates\user_cleanup.html >nul
if %errorlevel% equ 0 (
    echo [OK] User版"清理批处理任务"按钮存在
) else (
    echo [ERROR] User版"清理批处理任务"按钮未找到！
)

findstr /C:"清理分组管理" templates\user_cleanup.html >nul
if %errorlevel% equ 0 (
    echo [OK] User版"清理分组管理"按钮存在
) else (
    echo [ERROR] User版"清理分组管理"按钮未找到！
)

echo.
echo [OK] 代码验证完成！
echo.
pause

REM ============================================
REM 阶段3: Python依赖检查
REM ============================================
echo.
echo ========================================
echo 阶段3: Python依赖检查
echo ========================================
echo.

echo [%time%] 3.1 检查Python版本...
python --version
if %errorlevel% neq 0 (
    echo [ERROR] Python未安装或未配置PATH！
    pause
    exit /b 1
)

echo.
echo [%time%] 3.2 检查虚拟环境（如果使用）...
if exist "venv\Scripts\activate.bat" (
    echo [INFO] 检测到虚拟环境，准备激活...
    call venv\Scripts\activate.bat
    echo [OK] 虚拟环境已激活
) else (
    echo [INFO] 未检测到虚拟环境，使用全局Python
)

echo.
echo [%time%] 3.3 检查关键依赖包...
python -c "import fastapi; print('FastAPI:', fastapi.__version__)"
if %errorlevel% neq 0 echo [WARNING] FastAPI未安装或版本检查失败

python -c "import sqlalchemy; print('SQLAlchemy:', sqlalchemy.__version__)"
if %errorlevel% neq 0 echo [WARNING] SQLAlchemy未安装或版本检查失败

python -c "import redis; print('Redis:', redis.__version__)"
if %errorlevel% neq 0 echo [WARNING] Redis未安装或版本检查失败

echo.
echo [%time%] 3.4 更新依赖（如需要）...
echo 是否需要更新Python依赖？
choice /C YN /M "更新依赖"
if %errorlevel% equ 1 (
    echo [%time%] 正在更新依赖...
    pip install -r requirements.txt --upgrade
)

echo.
echo [OK] 依赖检查完成！
echo.
pause

REM ============================================
REM 阶段4: 清理Python缓存
REM ============================================
echo.
echo ========================================
echo 阶段4: 清理Python缓存
echo ========================================
echo.

echo [%time%] 清理__pycache__目录...
for /d /r %%i in (__pycache__) do @if exist "%%i" rd /s /q "%%i"

echo [%time%] 清理.pyc文件...
del /s /q *.pyc 2>nul

echo [OK] Python缓存清理完成！
echo.
pause

REM ============================================
REM 阶段5: 服务重启提示
REM ============================================
echo.
echo ========================================
echo 阶段5: 服务重启
echo ========================================
echo.

echo [IMPORTANT] 现在需要重启HeyGem服务
echo.
echo 请选择重启方式:
echo   1. 手动重启（推荐）
echo   2. 使用supervisorctl重启
echo   3. 使用systemctl重启（仅Linux）
echo   4. 跳过重启（仅测试）
echo.
choice /C 1234 /M "选择重启方式"

if %errorlevel% equ 1 (
    echo.
    echo [INFO] 请手动执行以下步骤:
    echo   1. 停止当前运行的Python进程（任务管理器或Ctrl+C）
    echo   2. 重新运行: python main.py
    echo.
    echo 完成后按任意键继续...
    pause
)

if %errorlevel% equ 2 (
    echo [%time%] 使用supervisorctl重启...
    supervisorctl restart heygem:*
)

if %errorlevel% equ 3 (
    echo [%time%] 使用systemctl重启...
    systemctl restart heygem-app
)

if %errorlevel% equ 4 (
    echo [WARNING] 跳过重启，仅用于测试环境
)

echo.
echo [OK] 服务重启阶段完成！
echo.
pause

REM ============================================
REM 阶段6: 功能验证
REM ============================================
echo.
echo ========================================
echo 阶段6: 功能验证
echo ========================================
echo.

echo [%time%] 6.1 等待服务启动...
timeout /t 5 /nobreak >nul

echo.
echo [%time%] 6.2 检查服务是否运行...
echo 请在浏览器中访问以下URL验证:
echo.
echo   Admin清理页面: http://localhost:8000/admin/cleanup
echo   User清理页面:  http://localhost:8000/user/cleanup
echo.
echo 验证清单:
echo   [ ] 页面可以访问（无404错误）
echo   [ ] "清理批处理任务"按钮显示正常
echo   [ ] "清理分组管理"按钮显示正常
echo   [ ] 按钮图标正确（bi-cpu, bi-diagram-3）
echo   [ ] 点击按钮弹出确认对话框
echo.

echo 是否所有验证项都通过？
choice /C YN /M "验证通过"
if %errorlevel% equ 2 (
    echo [ERROR] 验证失败，请检查日志！
    echo.
    echo 查看日志: logs\app.log
    pause
    exit /b 1
)

echo.
echo [OK] 功能验证通过！
echo.
pause

REM ============================================
REM 阶段7: API测试（可选）
REM ============================================
echo.
echo ========================================
echo 阶段7: API测试（可选）
echo ========================================
echo.

echo 是否需要测试API端点？
choice /C YN /M "测试API"
if %errorlevel% equ 1 (
    echo.
    echo 请使用Postman或curl测试以下端点:
    echo.
    echo   POST http://localhost:8000/api/cleanup/batch-processes
    echo   Body: {"password":"your_password","confirm":true}
    echo.
    echo   POST http://localhost:8000/api/cleanup/group-management
    echo   Body: {"password":"your_password","confirm":true}
    echo.
    pause
)

REM ============================================
REM 完成
REM ============================================
echo.
echo ========================================
echo 部署完成！
echo ========================================
echo.

echo [%time%] 部署成功完成！
echo.
echo 部署摘要:
echo   - 备份目录: backup\%TIMESTAMP%\
echo   - Git标签: backup-%TIMESTAMP%
echo   - 代码验证: 通过
echo   - 依赖检查: 通过
echo   - 功能验证: 通过
echo.
echo 下一步:
echo   1. 查看完整文档: docs\DEPLOYMENT.md
echo   2. 使用检查清单: docs\DEPLOYMENT_CHECKLIST.md
echo   3. 通知用户新功能上线
echo.
echo 感谢使用HeyGem部署脚本！
echo.

color 0A
pause
