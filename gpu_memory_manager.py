"""
GPU显存智能管理器
==================

功能：
1. 实时监控GPU显存使用率
2. 基于阈值自动触发清理
3. 空闲检测与自动清理
4. 任务完成后自动清理
5. TTS服务优化（停止重复实例）
6. 中等清理策略（保留正在使用的服务）

作者: HeyGem Team
版本: 1.0
"""

import os
import gc
import time
import threading
import subprocess
import configparser
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Dict, List, Optional

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


class GPUMemoryManager:
    """GPU显存智能管理器"""

    def __init__(self, config_path: str = "config/config.ini"):
        """初始化管理器"""
        self.config_path = config_path
        self.config = self._load_config()

        # 配置参数
        self.enabled = self.config.getboolean('GPU_MEMORY', 'enabled', fallback=True)
        self.threshold = self.config.getint('GPU_MEMORY', 'threshold', fallback=70)
        self.monitor_interval = self.config.getint('GPU_MEMORY', 'monitor_interval', fallback=30)
        self.idle_timeout = self.config.getint('GPU_MEMORY', 'idle_timeout', fallback=60)
        self.model_idle_timeout = self.config.getint('GPU_MEMORY', 'model_idle_timeout', fallback=300)
        self.cleanup_strategy = self.config.get('GPU_MEMORY', 'cleanup_strategy', fallback='medium')
        self.cleanup_after_task = self.config.getboolean('GPU_MEMORY', 'cleanup_after_task', fallback=True)
        self.tts_auto_optimize = self.config.getboolean('GPU_MEMORY', 'tts_auto_optimize', fallback=True)
        self.tts_keep_port = self.config.getint('GPU_MEMORY', 'tts_keep_port', fallback=11996)

        # 运行状态
        self._monitor_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._last_api_request = datetime.now()
        self._last_cleanup = datetime.now()
        self._is_running = False

        # 统计信息
        self.stats = {
            'total_cleanups': 0,
            'threshold_triggered': 0,
            'idle_triggered': 0,
            'task_triggered': 0,
            'manual_triggered': 0,
            'memory_freed_mb': 0,
            'last_cleanup_time': None
        }

        logger.info(f"[GPU管理器] 初始化完成 - 阈值:{self.threshold}% 监控间隔:{self.monitor_interval}s 策略:{self.cleanup_strategy}")

    def _load_config(self) -> configparser.ConfigParser:
        """加载配置文件"""
        config = configparser.ConfigParser()
        if os.path.exists(self.config_path):
            config.read(self.config_path, encoding='utf-8')
        return config

    def get_gpu_memory_info(self) -> Dict:
        """获取GPU显存信息"""
        try:
            result = subprocess.run(
                ['nvidia-smi', '--query-gpu=memory.total,memory.used,memory.free,utilization.memory',
                 '--format=csv,noheader,nounits'],
                capture_output=True, text=True, timeout=5
            )

            if result.returncode == 0:
                parts = result.stdout.strip().split(',')
                if len(parts) >= 4:
                    total = int(parts[0].strip())
                    used = int(parts[1].strip())
                    free = int(parts[2].strip())
                    utilization = int(parts[3].strip())

                    return {
                        'total_mb': total,
                        'used_mb': used,
                        'free_mb': free,
                        'utilization_percent': utilization,
                        'available': True
                    }
        except Exception as e:
            logger.warning(f"[GPU管理器] 获取显存信息失败: {e}")

        return {
            'total_mb': 0,
            'used_mb': 0,
            'free_mb': 0,
            'utilization_percent': 0,
            'available': False
        }

    def get_gpu_processes(self) -> List[Dict]:
        """获取GPU进程列表"""
        try:
            result = subprocess.run(
                ['nvidia-smi', '--query-compute-apps=pid,used_memory', '--format=csv,noheader,nounits'],
                capture_output=True, text=True, timeout=5
            )

            processes = []
            if result.returncode == 0:
                for line in result.stdout.strip().split('\n'):
                    if line.strip():
                        parts = line.split(',')
                        if len(parts) >= 2:
                            pid = int(parts[0].strip())
                            memory_mb = int(parts[1].strip())

                            # 获取进程命令行
                            try:
                                cmd_result = subprocess.run(
                                    ['ps', '-p', str(pid), '-o', 'cmd', '--no-headers'],
                                    capture_output=True, text=True, timeout=2
                                )
                                cmd = cmd_result.stdout.strip() if cmd_result.returncode == 0 else ''
                            except:
                                cmd = ''

                            processes.append({
                                'pid': pid,
                                'memory_mb': memory_mb,
                                'command': cmd
                            })

            return processes
        except Exception as e:
            logger.warning(f"[GPU管理器] 获取GPU进程失败: {e}")
            return []

    def cleanup_pytorch_cache(self) -> int:
        """清理PyTorch CUDA缓存（在独立进程中执行，避免阻塞主线程GIL）"""
        freed_mb = 0
        try:
            before = self.get_gpu_memory_info()

            # 在独立进程中执行 torch.cuda.empty_cache() + gc.collect()
            # 避免 GIL 阻塞 uvicorn 事件循环
            result = subprocess.run(
                ['python', '-c',
                 'import torch; import gc; '
                 'torch.cuda.empty_cache() if torch.cuda.is_available() else None; '
                 'gc.collect()'],
                capture_output=True, text=True, timeout=10
            )

            # 也在当前进程做一次轻量级清理（不调用 synchronize）
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except:
                pass
            gc.collect()

            after = self.get_gpu_memory_info()
            freed_mb = before['used_mb'] - after['used_mb']

            logger.info(f"[GPU管理器] PyTorch缓存已清理，释放 {freed_mb}MB")
        except Exception as e:
            logger.warning(f"[GPU管理器] 清理PyTorch缓存失败: {e}")

        return max(0, freed_mb)

    def stop_duplicate_tts_instances(self) -> int:
        """停止重复的TTS实例"""
        stopped_count = 0

        if not self.tts_auto_optimize:
            return stopped_count

        try:
            # 查找所有TTS进程
            result = subprocess.run(
                ['ps', 'aux'],
                capture_output=True, text=True, timeout=5
            )

            tts_processes = []
            for line in result.stdout.split('\n'):
                if 'api_server.py' in line and '--port' in line:
                    parts = line.split()
                    pid = int(parts[1])

                    # 提取端口号
                    port = None
                    for i, part in enumerate(parts):
                        if part == '--port' and i + 1 < len(parts):
                            try:
                                port = int(parts[i + 1])
                                break
                            except:
                                pass

                    if port and port != self.tts_keep_port:
                        tts_processes.append({'pid': pid, 'port': port})

            # 停止非保留端口的TTS实例
            for proc in tts_processes:
                try:
                    subprocess.run(['kill', str(proc['pid'])], timeout=5)
                    stopped_count += 1
                    logger.info(f"[GPU管理器] 已停止重复TTS实例 PID:{proc['pid']} 端口:{proc['port']}")
                except Exception as e:
                    logger.warning(f"[GPU管理器] 停止TTS实例失败 PID:{proc['pid']}: {e}")

        except Exception as e:
            logger.warning(f"[GPU管理器] TTS优化失败: {e}")

        return stopped_count

    def medium_cleanup(self) -> Dict:
        """中等清理策略"""
        result = {
            'success': True,
            'freed_mb': 0,
            'actions': [],
            'errors': []
        }

        logger.info(f"[GPU管理器] 开始中等清理...")

        # 1. 清理PyTorch缓存
        try:
            freed = self.cleanup_pytorch_cache()
            result['freed_mb'] += freed
            result['actions'].append(f"清理PyTorch缓存 (释放{freed}MB)")
        except Exception as e:
            result['errors'].append(f"清理PyTorch缓存失败: {e}")

        # 2. 停止重复TTS实例
        try:
            stopped = self.stop_duplicate_tts_instances()
            if stopped > 0:
                result['actions'].append(f"停止{stopped}个重复TTS实例")
                # TTS实例释放大约7GB
                result['freed_mb'] += stopped * 7000
        except Exception as e:
            result['errors'].append(f"TTS优化失败: {e}")

        # 3. 强制垃圾回收
        try:
            gc.collect()
            result['actions'].append("执行垃圾回收")
        except Exception as e:
            result['errors'].append(f"垃圾回收失败: {e}")

        logger.info(f"[GPU管理器] 中等清理完成，释放约 {result['freed_mb']}MB")
        return result

    def should_cleanup(self):
        """判断是否需要清理

        Returns:
            tuple: (should_clean: bool, reason: str)
        """
        # 1. 检查显存阈值
        mem_info = self.get_gpu_memory_info()
        if mem_info['available'] and mem_info['utilization_percent'] >= self.threshold:
            return True, f"显存使用率{mem_info['utilization_percent']}% 超过阈值{self.threshold}%"

        # 2. 检查空闲时间
        idle_seconds = (datetime.now() - self._last_api_request).total_seconds()
        if idle_seconds >= self.idle_timeout:
            return True, f"系统空闲{int(idle_seconds)}秒 超过阈值{self.idle_timeout}秒"

        return False, ""

    def cleanup(self, reason: str = "manual", force: bool = False) -> Dict:
        """执行清理"""
        if not self.enabled and not force:
            return {
                'success': False,
                'message': 'GPU显存管理未启用',
                'freed_mb': 0
            }

        # 记录清理前状态
        before = self.get_gpu_memory_info()

        # 执行清理
        if self.cleanup_strategy == 'medium':
            result = self.medium_cleanup()
        else:
            # 默认使用中等清理
            result = self.medium_cleanup()

        # 记录清理后状态
        after = self.get_gpu_memory_info()
        actual_freed = before['used_mb'] - after['used_mb']

        # 更新统计
        self.stats['total_cleanups'] += 1
        self.stats['memory_freed_mb'] += actual_freed
        self.stats['last_cleanup_time'] = datetime.now()

        if reason == 'threshold':
            self.stats['threshold_triggered'] += 1
        elif reason == 'idle':
            self.stats['idle_triggered'] += 1
        elif reason == 'task':
            self.stats['task_triggered'] += 1
        elif reason == 'manual':
            self.stats['manual_triggered'] += 1

        self._last_cleanup = datetime.now()

        logger.info(f"[GPU管理器] 清理完成 - 原因:{reason} 释放:{actual_freed}MB 前:{before['used_mb']}MB 后:{after['used_mb']}MB")

        return {
            'success': result['success'],
            'reason': reason,
            'freed_mb': actual_freed,
            'before': before,
            'after': after,
            'actions': result['actions'],
            'errors': result['errors']
        }

    def record_api_request(self):
        """记录API请求（用于空闲检测）"""
        self._last_api_request = datetime.now()

    def cleanup_after_task_completion(self, task_type: str = "unknown"):
        """任务完成后清理"""
        if not self.cleanup_after_task:
            return

        logger.info(f"[GPU管理器] 任务完成，触发清理 - 类型:{task_type}")
        self.cleanup(reason='task')

    def _monitor_loop(self):
        """监控循环（清理操作在子线程池中执行，避免阻塞）"""
        logger.info("[GPU管理器] 监控线程已启动")
        self._cleanup_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="gpu-cleanup")
        self._cleanup_running = False

        while not self._stop_event.is_set():
            try:
                # 跳过：如果上一次清理还在执行
                if self._cleanup_running:
                    pass
                else:
                    # 检查是否需要清理
                    should_clean, reason_text = self.should_cleanup()

                    if should_clean:
                        # 避免频繁清理（至少间隔30秒）
                        since_last = (datetime.now() - self._last_cleanup).total_seconds()
                        if since_last >= 30:
                            reason = 'threshold' if '阈值' in reason_text else 'idle'
                            logger.info(f"[GPU管理器] 触发自动清理 - {reason_text}")
                            self._cleanup_running = True
                            future = self._cleanup_executor.submit(self._safe_cleanup, reason)
                            future.add_done_callback(lambda f: setattr(self, '_cleanup_running', False))

            except Exception as e:
                logger.error(f"[GPU管理器] 监控循环异常: {e}")

            # 等待下一次检查
            self._stop_event.wait(self.monitor_interval)

        self._cleanup_executor.shutdown(wait=False)
        logger.info("[GPU管理器] 监控线程已停止")

    def _safe_cleanup(self, reason: str):
        """在独立线程中执行清理，捕获异常"""
        try:
            self.cleanup(reason=reason)
        except Exception as e:
            logger.error(f"[GPU管理器] 异步清理失败: {e}")

    def start_monitoring(self):
        """启动监控"""
        if not self.enabled:
            logger.warning("[GPU管理器] GPU显存管理未启用，跳过监控")
            return

        if self._is_running:
            logger.warning("[GPU管理器] 监控已在运行中")
            return

        self._stop_event.clear()
        self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._monitor_thread.start()
        self._is_running = True

        logger.info("[GPU管理器] 监控已启动")

    def stop_monitoring(self):
        """停止监控"""
        if not self._is_running:
            return

        logger.info("[GPU管理器] 正在停止监控...")
        self._stop_event.set()

        if self._monitor_thread:
            self._monitor_thread.join(timeout=5)

        self._is_running = False
        logger.info("[GPU管理器] 监控已停止")

    def get_status(self) -> Dict:
        """获取管理器状态"""
        mem_info = self.get_gpu_memory_info()
        gpu_processes = self.get_gpu_processes()

        return {
            'enabled': self.enabled,
            'is_running': self._is_running,
            'config': {
                'threshold': self.threshold,
                'monitor_interval': self.monitor_interval,
                'idle_timeout': self.idle_timeout,
                'cleanup_strategy': self.cleanup_strategy,
                'tts_auto_optimize': self.tts_auto_optimize,
                'tts_keep_port': self.tts_keep_port
            },
            'memory': mem_info,
            'processes': gpu_processes,
            'stats': {
                **self.stats,
                'last_cleanup_time': self.stats['last_cleanup_time'].isoformat() if self.stats['last_cleanup_time'] else None,
                'last_api_request': self._last_api_request.isoformat(),
                'idle_seconds': int((datetime.now() - self._last_api_request).total_seconds())
            }
        }


# 全局单例
_gpu_manager_instance: Optional[GPUMemoryManager] = None


def get_gpu_memory_manager() -> GPUMemoryManager:
    """获取GPU显存管理器单例"""
    global _gpu_manager_instance

    if _gpu_manager_instance is None:
        _gpu_manager_instance = GPUMemoryManager()

    return _gpu_manager_instance


def init_gpu_memory_manager():
    """初始化并启动GPU显存管理器"""
    manager = get_gpu_memory_manager()
    manager.start_monitoring()
    return manager


def cleanup_gpu_on_shutdown():
    """关闭时清理GPU"""
    manager = get_gpu_memory_manager()
    manager.stop_monitoring()
    manager.cleanup(reason='shutdown', force=True)


if __name__ == "__main__":
    # 测试代码
    manager = GPUMemoryManager()

    print("=== GPU显存管理器测试 ===\n")

    # 1. 获取状态
    status = manager.get_status()
    print(f"1. 显存状态:")
    print(f"   总量: {status['memory']['total_mb']}MB")
    print(f"   已用: {status['memory']['used_mb']}MB")
    print(f"   使用率: {status['memory']['utilization_percent']}%")
    print(f"   阈值: {status['config']['threshold']}%\n")

    # 2. 获取GPU进程
    print(f"2. GPU进程:")
    for proc in status['processes']:
        print(f"   PID:{proc['pid']} 显存:{proc['memory_mb']}MB")
        print(f"   命令: {proc['command'][:80]}...\n")

    # 3. 测试清理
    print("3. 执行测试清理...")
    result = manager.cleanup(reason='manual')
    print(f"   成功: {result['success']}")
    print(f"   释放: {result['freed_mb']}MB")
    print(f"   操作: {', '.join(result['actions'])}")
