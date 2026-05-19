#!/bin/bash

# 服务管理脚本
# 用法: ./service.sh start|stop|restart

SERVICE_CMD="/root/miniconda3/envs/heygem/bin/python"
SERVICE_SCRIPT="/mnt/d/HeyGem-Linux-Python-Hack/main.py"
LOGFILE="/mnt/d/HeyGem-Linux-Python-Hack/log/dh.log"
SERVICE_DIR="/mnt/d/HeyGem-Linux-Python-Hack"

# 创建日志目录
mkdir -p "$(dirname "$LOGFILE")"

start_service() {
    echo "启动依赖服务..."
    
    # 启动 Redis
    /etc/init.d/redis-server restart > /dev/null 2>&1 &
    echo "Redis 已启动"
    
    # 启动 MySQL
    # /etc/init.d/mysql restart > /dev/null 2>&1 &
    sudo mysqld_safe --user=mysql > /dev/null 2>&1 &
    echo "MySQL 已启动"
    
    # 等待基础服务启动
    sleep 3
    
    echo "启动应用服务..."
    
    # 启动 material_management 服务
    nohup /root/miniconda3/envs/heygem/bin/python -m uvicorn material_management:upload_app --host 0.0.0.0 --port 8882 --workers 8 >> /tmp/material_management.log 2>&1 &
    echo "material_management 服务已启动 (端口: 8882)"
    
    # 启动 download_server 服务
    nohup /root/miniconda3/envs/heygem/bin/python -m uvicorn download_server:app --host 0.0.0.0 --port 8881 --workers 8 >> /tmp/download_server.log 2>&1 &
    echo "download_server 服务已启动 (端口: 8881)"
    
    sleep 2
    
    # 启动 zm.srt_server 服务
    nohup /root/miniconda3/envs/py10/bin/python -m gunicorn -w 1 -k gthread -t 3600 --threads 3 -b 0.0.0.0:8883 --timeout 3600 --log-level info zm.srt_server:app >> /tmp/srt_server.log 2>&1 &
    echo "zm.srt_server 服务已启动 (端口: 8883)"
    
    # 启动 index-tts-vllm 服务
    cd /mnt/d/HeyGem-Linux-Python-Hack/index-tts-vllm && nohup env INDEXTTS_USE_CUDA_KERNEL=0 VLLM_USE_V1=0 /root/miniconda3/envs/index-tts-vllm/bin/python api_server.py --model_dir /mnt/d/HeyGem-Linux-Python-Hack/index-tts-vllm/model --port 11996 --gpu_memory_utilization 0.3 >> /tmp/index_tts_vllm.log 2>&1 &
    echo "index-tts-vllm 服务已启动 (端口: 11996)"
    
    sleep 25
    
    # 启动主服务
    cd "$SERVICE_DIR" && nohup $SERVICE_CMD "$SERVICE_SCRIPT" >> "$LOGFILE" 2>&1 &
    echo "主服务已启动，日志输出到 $LOGFILE"
    
    # 等待所有服务启动完成
    sleep 5
    echo "所有服务启动完成"
    
    # 显示进程信息
    echo "运行中的 Python 进程:"
    ps aux | grep python | grep -v grep
}

stop_service() {
    echo "停止所有 Python 服务..."
    
    # 更精确地停止进程，避免误杀其他 Python 进程
    pkill -f "uvicorn material_management:upload_app"
    pkill -f "uvicorn download_server:app"
    pkill -f "gunicorn.*zm.srt_server:app"
    pkill -f "python.*api_server.py"
    pkill -f "python.*main.py"
    
    # 等待进程停止
    sleep 3
    
    # 强制杀死任何残留的相关进程
    pkill -9 -f "uvicorn" 2>/dev/null || true
    pkill -9 -f "gunicorn" 2>/dev/null || true
    pkill -9 -f "api_server.py" 2>/dev/null || true
    pkill -9 -f "main.py" 2>/dev/null || true
    
    echo "所有服务已停止"
}

check_service() {
    echo "检查服务状态:"
    local processes=$(pgrep -f "python|uvicorn|gunicorn")
    
    if [ -n "$processes" ]; then
        echo "运行中的服务进程:"
        ps -p $processes -o pid,cmd
    else
        echo "没有找到运行中的服务进程"
    fi
}

case "$1" in
    start)
        start_service
        ;;
    stop)
        stop_service
        ;;
    restart)
        stop_service
        sleep 2
        start_service
        ;;
    status)
        check_service
        ;;
    *)
        echo "用法: $0 {start|stop|restart|status}"
        exit 1
        ;;
esac
