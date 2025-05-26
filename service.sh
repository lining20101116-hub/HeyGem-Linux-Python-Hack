#!/bin/bash

# 服务管理脚本
# 用法: ./service.sh start|stop

SERVICE="/miniconda3/envs/heygem/bin/python /data/HeyGem-Linux-Python-Hack/api.py"
LOGFILE="/data/HeyGem-Linux-Python-Hack/log/dh.log"

start_service() {
  nohup $SERVICE >> $LOGFILE 2>&1 &
  echo "服务已启动，日志输出到 $LOGFILE"
}

stop_service() {
  PIDS=$(ps aux | grep "$SERVICE" | grep -v grep | awk '{print $2}')
  if [ -z "$PIDS" ]; then
    echo "未找到 api.py 相关进程，无需停止。"
  else
    for PID in $PIDS; do
      pkill -TERM -P $PID
      kill -TERM $PID
      echo "已停止 api.py 相关进程及其子进程，主PID: $PID"
    done
  fi
}

case "$1" in
  start)
    start_service
    ;;
  stop)
    stop_service
    ;;
  *)
    echo "用法: $0 {start|stop}"
    exit 1
    ;;
esac 