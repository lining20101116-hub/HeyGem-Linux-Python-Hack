#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
强制重启服务脚本
终止所有Python进程并重新启动服务
"""

import os
import sys
import time
import subprocess
import psutil


def kill_all_python_processes():
    """终止所有Python进程（除了当前脚本）"""
    current_pid = os.getpid()
    killed_count = 0

    print("[1/3] 查找并终止Python进程...")

    for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            if proc.info['name'] and 'python' in proc.info['name'].lower():
                if proc.info['pid'] != current_pid:
                    print(f"  终止进程: PID={proc.info['pid']}, Name={proc.info['name']}")
                    proc.kill()
                    killed_count += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            pass

    if killed_count > 0:
        print(f"[OK] 已终止 {killed_count} 个Python进程")
        print("\n[2/3] 等待进程完全退出...")
        time.sleep(3)
        print("[OK] 等待完成")
    else:
        print("[INFO] 未找到需要终止的Python进程")

    return killed_count


def check_port_8000():
    """检查8000端口是否被占用"""
    for conn in psutil.net_connections():
        if conn.laddr.port == 8000 and conn.status == 'LISTEN':
            return True
    return False


def start_service():
    """启动服务"""
    print("\n[3/3] 启动服务...")

    # 检查端口
    if check_port_8000():
        print("[WARNING] 端口8000仍被占用，请手动检查")
        return False

    # 启动服务（在新窗口中）
    if sys.platform == 'win32':
        # Windows: 使用start命令在新窗口启动
        subprocess.Popen(['start', 'cmd', '/k', 'python', 'main.py'], shell=True)
        print("[OK] 服务已在新窗口启动")
        print("\n请查看新窗口的服务日志")
    else:
        # Linux: 后台启动
        subprocess.Popen(['python', 'main.py'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print("[OK] 服务已在后台启动")

    return True


if __name__ == "__main__":
    print("=" * 60)
    print("强制重启服务")
    print("=" * 60)
    print()

    try:
        # 终止所有Python进程
        kill_all_python_processes()

        # 启动服务
        if start_service():
            print("\n" + "=" * 60)
            print("[SUCCESS] 服务重启完成")
            print("=" * 60)
            print("\n等待10-15秒后服务应该可以访问:")
            print("  http://localhost:8000")
            print("\n如果服务启动失败，请检查新窗口的错误信息")
        else:
            print("\n" + "=" * 60)
            print("[FAILED] 服务启动失败")
            print("=" * 60)

    except Exception as e:
        print(f"\n[ERROR] 重启失败: {e}")
        import traceback
        traceback.print_exc()
