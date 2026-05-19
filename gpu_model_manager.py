"""
GPU模型进程级精细管理系统 (方案3)
=====================================

核心组件：
1. ModelRegistry - 模型注册表
2. UsageTracker - 使用追踪器
3. PriorityManager - 优先级管理器
4. LifecycleManager - 生命周期管理器
5. Scheduler - 智能调度器
6. PredictiveLoader - 预测性加载器
7. AlertSystem - 告警系统

作者: HeyGem Team
版本: 3.0
"""

import os
import gc
import time
import json
import signal
import subprocess
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from enum import Enum
from dataclasses import dataclass, asdict
from collections import defaultdict

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

# 数据库导入
from database import get_db_session
from sqlalchemy import text


# ==================== 枚举定义 ====================

class ModelPriority(Enum):
    """模型优先级"""
    HIGH = "high"        # 高优先级：常驻内存
    MEDIUM = "medium"    # 中优先级：空闲15分钟后卸载
    LOW = "low"          # 低优先级：空闲5分钟后卸载


class ModelStatus(Enum):
    """模型状态"""
    LOADED = "loaded"          # 已加载
    UNLOADED = "unloaded"      # 未加载
    LOADING = "loading"        # 加载中
    UNLOADING = "unloading"    # 卸载中
    ERROR = "error"            # 错误状态


class ModelType(Enum):
    """模型类型"""
    TTS = "tts"                      # TTS语音合成
    DIGITAL_HUMAN = "digital_human"  # 数字人生成
    SRT = "srt"                      # SRT字幕服务
    VOCAL_SEP = "vocal_separation"   # 人声分离
    OTHER = "other"                  # 其他


# ==================== 数据类定义 ====================

@dataclass
class ModelInfo:
    """模型信息"""
    name: str                    # 模型名称
    type: ModelType             # 模型类型
    priority: ModelPriority     # 优先级
    command: str                # 启动命令
    port: Optional[int] = None  # 服务端口
    expected_memory_mb: int = 0 # 预期显存占用
    grace_stop_cmd: Optional[str] = None  # 优雅停止命令
    restart_delay_sec: int = 30 # 重启延迟

    # 运行时状态
    status: ModelStatus = ModelStatus.UNLOADED
    pid: Optional[int] = None
    actual_memory_mb: int = 0
    last_used_at: Optional[datetime] = None
    total_calls: int = 0
    load_count: int = 0
    unload_count: int = 0


# ==================== 1. 模型注册表 ====================

class ModelRegistry:
    """模型注册表 - 管理所有GPU模型信息"""

    def __init__(self):
        self.models: Dict[str, ModelInfo] = {}
        self._register_default_models()
        logger.info("[ModelRegistry] 模型注册表初始化完成")

    def _register_default_models(self):
        """注册默认模型"""
        # TTS模型
        self.register(ModelInfo(
            name="index-tts-vllm",
            type=ModelType.TTS,
            priority=ModelPriority.HIGH,
            command="cd /mnt/d/HeyGem-Linux-Python-Hack/index-tts-vllm && nohup env INDEXTTS_USE_CUDA_KERNEL=0 VLLM_USE_V1=0 /root/miniconda3/envs/index-tts-vllm/bin/python api_server.py --model_dir /mnt/d/HeyGem-Linux-Python-Hack/index-tts-vllm/model --port 11996 --gpu_memory_utilization 0.3 >> /tmp/index_tts_vllm.log 2>&1 &",
            port=11996,
            expected_memory_mb=7000,
            grace_stop_cmd="supervisorctl stop index-tts-vllm",
            restart_delay_sec=30
        ))

        # SRT字幕服务
        self.register(ModelInfo(
            name="zm-srt-server",
            type=ModelType.SRT,
            priority=ModelPriority.MEDIUM,
            command="nohup /root/miniconda3/envs/py10/bin/python -m gunicorn -w 1 -k gthread -t 3600 --threads 3 -b 0.0.0.0:8883 --timeout 3600 --log-level info zm.srt_server:app >> /tmp/srt_server.log 2>&1 &",
            port=8883,
            expected_memory_mb=2000,
            restart_delay_sec=10
        ))

        # 数字人生成模型（通过multiprocessing）
        self.register(ModelInfo(
            name="digital-human-worker",
            type=ModelType.DIGITAL_HUMAN,
            priority=ModelPriority.HIGH,
            command="",  # 由video_synthesis管理
            expected_memory_mb=2000,
            restart_delay_sec=5
        ))

        # 人声分离模型
        self.register(ModelInfo(
            name="vocal-separation",
            type=ModelType.VOCAL_SEP,
            priority=ModelPriority.LOW,
            command="",  # 按需加载
            expected_memory_mb=1000,
            restart_delay_sec=5
        ))

    def register(self, model: ModelInfo):
        """注册模型"""
        self.models[model.name] = model
        logger.info(f"[ModelRegistry] 注册模型: {model.name} ({model.type.value}, 优先级:{model.priority.value})")

    def get(self, name: str) -> Optional[ModelInfo]:
        """获取模型"""
        return self.models.get(name)

    def get_all(self) -> List[ModelInfo]:
        """获取所有模型"""
        return list(self.models.values())

    def get_by_priority(self, priority: ModelPriority) -> List[ModelInfo]:
        """按优先级获取模型"""
        return [m for m in self.models.values() if m.priority == priority]

    def get_loaded_models(self) -> List[ModelInfo]:
        """获取已加载的模型"""
        return [m for m in self.models.values() if m.status == ModelStatus.LOADED]


# ==================== 2. 使用追踪器 ====================

class UsageTracker:
    """使用追踪器 - 追踪模型使用情况"""

    def __init__(self, registry: ModelRegistry):
        self.registry = registry
        self.db_session = None
        logger.info("[UsageTracker] 使用追踪器初始化完成")

    def _get_db(self):
        """获取数据库会话"""
        if self.db_session is None:
            self.db_session = get_db_session()
        return self.db_session

    def record_call(self, model_name: str):
        """记录模型调用"""
        model = self.registry.get(model_name)
        if not model:
            return

        model.last_used_at = datetime.now()
        model.total_calls += 1

        # 更新数据库
        try:
            db = self._get_db()
            db.execute(text("""
                INSERT INTO gpu_model_stats (model_name, model_type, priority, status, last_used_at, total_calls, load_count, unload_count)
                VALUES (:name, :type, :priority, :status, :last_used, :calls, 0, 0)
                ON DUPLICATE KEY UPDATE
                    last_used_at = :last_used,
                    total_calls = total_calls + 1,
                    updated_time = CURRENT_TIMESTAMP
            """), {
                "name": model.name,
                "type": model.type.value,
                "priority": model.priority.value,
                "status": model.status.value,
                "last_used": model.last_used_at,
                "calls": model.total_calls
            })
            db.commit()
        except Exception as e:
            logger.error(f"[UsageTracker] 记录调用失败: {e}")

    def get_idle_time(self, model_name: str) -> int:
        """获取模型空闲时间（秒）"""
        model = self.registry.get(model_name)
        if not model or not model.last_used_at:
            return 0

        return int((datetime.now() - model.last_used_at).total_seconds())

    def get_usage_stats(self, model_name: str) -> Dict:
        """获取模型使用统计"""
        model = self.registry.get(model_name)
        if not model:
            return {}

        return {
            "model_name": model.name,
            "total_calls": model.total_calls,
            "last_used_at": model.last_used_at.isoformat() if model.last_used_at else None,
            "idle_seconds": self.get_idle_time(model.name),
            "load_count": model.load_count,
            "unload_count": model.unload_count
        }


# ==================== 3. 优先级管理器 ====================

class PriorityManager:
    """优先级管理器 - 管理模型卸载顺序"""

    # 空闲超时配置（秒）
    IDLE_TIMEOUTS = {
        ModelPriority.HIGH: float('inf'),  # 高优先级不因空闲卸载
        ModelPriority.MEDIUM: 900,          # 15分钟
        ModelPriority.LOW: 300              # 5分钟
    }

    def __init__(self, registry: ModelRegistry, tracker: UsageTracker):
        self.registry = registry
        self.tracker = tracker
        self.peak_hours = [(9, 12), (14, 18)]  # 业务高峰时段
        logger.info("[PriorityManager] 优先级管理器初始化完成")

    def is_peak_hour(self) -> bool:
        """判断是否业务高峰期"""
        now = datetime.now()
        current_hour = now.hour

        for start, end in self.peak_hours:
            if start <= current_hour < end:
                return True
        return False

    def get_unload_candidates(self, required_memory_mb: int = 0) -> List[ModelInfo]:
        """获取可卸载的模型列表（按优先级排序）"""
        candidates = []

        for model in self.registry.get_loaded_models():
            # 检查空闲时间
            idle_time = self.tracker.get_idle_time(model.name)
            timeout = self.IDLE_TIMEOUTS.get(model.priority, 300)

            # 高峰期延长超时时间
            if self.is_peak_hour():
                timeout *= 2

            # 高优先级模型不卸载（除非显存极度不足）
            if model.priority == ModelPriority.HIGH and required_memory_mb == 0:
                continue

            # 检查是否超时
            if idle_time >= timeout or required_memory_mb > 0:
                candidates.append(model)

        # 按优先级排序（低优先级优先卸载）
        candidates.sort(key=lambda m: (
            m.priority.value,  # 优先级
            -idle_time,        # 空闲时间（越长越优先）
            -m.actual_memory_mb  # 显存占用（越大越优先）
        ))

        return candidates

    def adjust_priority(self, model_name: str, new_priority: ModelPriority):
        """动态调整模型优先级"""
        model = self.registry.get(model_name)
        if model:
            old_priority = model.priority
            model.priority = new_priority
            logger.info(f"[PriorityManager] {model_name} 优先级调整: {old_priority.value} -> {new_priority.value}")


# ==================== 4. 生命周期管理器 ====================

class LifecycleManager:
    """生命周期管理器 - 负责模型加载/卸载"""

    def __init__(self, registry: ModelRegistry):
        self.registry = registry
        self.db_session = None
        logger.info("[LifecycleManager] 生命周期管理器初始化完成")

    def _get_db(self):
        """获取数据库会话"""
        if self.db_session is None:
            self.db_session = get_db_session()
        return self.db_session

    def _get_gpu_memory(self) -> Tuple[int, int]:
        """获取GPU显存信息 (used_mb, free_mb)"""
        try:
            result = subprocess.run(
                ['nvidia-smi', '--query-gpu=memory.used,memory.free', '--format=csv,noheader,nounits'],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                parts = result.stdout.strip().split(',')
                used = int(parts[0].strip())
                free = int(parts[1].strip())
                return used, free
        except:
            pass
        return 0, 0

    def _find_process_by_port(self, port: int) -> Optional[int]:
        """根据端口查找进程PID"""
        try:
            result = subprocess.run(
                ['lsof', '-ti', f':{port}'],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                return int(result.stdout.strip().split('\n')[0])
        except:
            pass
        return None

    def load_model(self, model_name: str, reason: str = "manual") -> bool:
        """加载模型"""
        model = self.registry.get(model_name)
        if not model:
            logger.error(f"[LifecycleManager] 模型不存在: {model_name}")
            return False

        if model.status == ModelStatus.LOADED:
            logger.info(f"[LifecycleManager] 模型已加载: {model_name}")
            return True

        logger.info(f"[LifecycleManager] 开始加载模型: {model_name} (原因:{reason})")
        model.status = ModelStatus.LOADING
        start_time = time.time()
        memory_before, _ = self._get_gpu_memory()

        try:
            # 执行加载命令
            if model.command:
                subprocess.run(model.command, shell=True, timeout=60)
                time.sleep(model.restart_delay_sec)

            # 查找进程PID
            if model.port:
                model.pid = self._find_process_by_port(model.port)

            # 更新状态
            model.status = ModelStatus.LOADED
            model.load_count += 1
            model.last_used_at = datetime.now()

            memory_after, _ = self._get_gpu_memory()
            model.actual_memory_mb = memory_after - memory_before

            duration = time.time() - start_time

            # 记录日志
            self._log_lifecycle(model_name, "load", reason, memory_before, memory_after, duration, True, None)

            logger.info(f"[LifecycleManager] 模型加载成功: {model_name} (耗时:{duration:.1f}s, 显存:{model.actual_memory_mb}MB)")
            return True

        except Exception as e:
            model.status = ModelStatus.ERROR
            duration = time.time() - start_time
            error_msg = str(e)

            self._log_lifecycle(model_name, "load_failed", reason, memory_before, memory_before, duration, False, error_msg)

            logger.error(f"[LifecycleManager] 模型加载失败: {model_name} - {error_msg}")
            return False

    def unload_model(self, model_name: str, reason: str = "manual", graceful: bool = True) -> bool:
        """卸载模型"""
        model = self.registry.get(model_name)
        if not model:
            return False

        if model.status != ModelStatus.LOADED:
            return True

        logger.info(f"[LifecycleManager] 开始卸载模型: {model_name} (原因:{reason}, 优雅:{graceful})")
        model.status = ModelStatus.UNLOADING
        start_time = time.time()
        memory_before, _ = self._get_gpu_memory()

        try:
            success = False

            # 尝试优雅停止
            if graceful and model.grace_stop_cmd:
                try:
                    subprocess.run(model.grace_stop_cmd, shell=True, timeout=30)
                    time.sleep(2)
                    success = True
                except:
                    logger.warning(f"[LifecycleManager] 优雅停止失败，尝试强制停止")

            # 强制停止
            if not success and model.pid:
                try:
                    os.kill(model.pid, signal.SIGTERM)
                    time.sleep(1)
                    os.kill(model.pid, signal.SIGKILL)
                    success = True
                except:
                    pass

            # 更新状态
            model.status = ModelStatus.UNLOADED
            model.unload_count += 1
            model.pid = None

            memory_after, _ = self._get_gpu_memory()
            freed_mb = memory_before - memory_after

            duration = time.time() - start_time

            # 清理CUDA缓存
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                    gc.collect()
            except:
                pass

            # 记录日志
            self._log_lifecycle(model_name, "unload", reason, memory_before, memory_after, duration, True, None)

            logger.info(f"[LifecycleManager] 模型卸载成功: {model_name} (释放:{freed_mb}MB)")
            return True

        except Exception as e:
            model.status = ModelStatus.ERROR
            duration = time.time() - start_time
            error_msg = str(e)

            self._log_lifecycle(model_name, "unload_failed", reason, memory_before, memory_before, duration, False, error_msg)

            logger.error(f"[LifecycleManager] 模型卸载失败: {model_name} - {error_msg}")
            return False

    def _log_lifecycle(self, model_name: str, action: str, reason: str,
                      memory_before: int, memory_after: int, duration: float,
                      success: bool, error_msg: Optional[str]):
        """记录生命周期日志到数据库"""
        try:
            db = self._get_db()
            db.execute(text("""
                INSERT INTO gpu_model_lifecycle_logs
                (model_name, action, reason, memory_before_mb, memory_after_mb, duration_sec, success, error_message)
                VALUES (:name, :action, :reason, :before, :after, :duration, :success, :error)
            """), {
                "name": model_name,
                "action": action,
                "reason": reason,
                "before": memory_before,
                "after": memory_after,
                "duration": duration,
                "success": success,
                "error": error_msg
            })
            db.commit()
        except Exception as e:
            logger.error(f"[LifecycleManager] 记录日志失败: {e}")


# ==================== 5. 智能调度器 ====================

class Scheduler:
    """智能调度器 - 决策何时加载/卸载模型"""

    def __init__(self, registry: ModelRegistry, tracker: UsageTracker,
                 priority_mgr: PriorityManager, lifecycle_mgr: LifecycleManager):
        self.registry = registry
        self.tracker = tracker
        self.priority_mgr = priority_mgr
        self.lifecycle_mgr = lifecycle_mgr

        self.memory_threshold_percent = 70  # 显存阈值
        self.check_interval = 30  # 检查间隔（秒）

        self._stop_event = threading.Event()
        self._scheduler_thread = None
        self._is_running = False

        logger.info("[Scheduler] 智能调度器初始化完成")

    def start(self):
        """启动调度器"""
        if self._is_running:
            return

        self._stop_event.clear()
        self._scheduler_thread = threading.Thread(target=self._scheduler_loop, daemon=True)
        self._scheduler_thread.start()
        self._is_running = True

        logger.info("[Scheduler] 调度器已启动")

    def stop(self):
        """停止调度器"""
        if not self._is_running:
            return

        self._stop_event.set()
        if self._scheduler_thread:
            self._scheduler_thread.join(timeout=5)

        self._is_running = False
        logger.info("[Scheduler] 调度器已停止")

    def _scheduler_loop(self):
        """调度循环"""
        while not self._stop_event.is_set():
            try:
                self._check_and_optimize()
            except Exception as e:
                logger.error(f"[Scheduler] 调度循环异常: {e}")

            self._stop_event.wait(self.check_interval)

    def _check_and_optimize(self):
        """检查并优化显存使用"""
        used_mb, free_mb = self.lifecycle_mgr._get_gpu_memory()
        total_mb = used_mb + free_mb

        if total_mb == 0:
            return

        usage_percent = (used_mb / total_mb) * 100

        # 如果显存使用超过阈值，尝试卸载低优先级模型
        if usage_percent >= self.memory_threshold_percent:
            logger.info(f"[Scheduler] 显存使用率 {usage_percent:.1f}% 超过阈值 {self.memory_threshold_percent}%，开始优化")
            self._optimize_memory(required_memory_mb=0)

        # 检查空闲模型
        self._check_idle_models()

    def _optimize_memory(self, required_memory_mb: int = 0):
        """优化显存使用"""
        candidates = self.priority_mgr.get_unload_candidates(required_memory_mb)

        for model in candidates:
            logger.info(f"[Scheduler] 卸载低优先级模型: {model.name}")
            self.lifecycle_mgr.unload_model(model.name, reason="memory_optimization")

            # 检查是否已满足需求
            used_mb, free_mb = self.lifecycle_mgr._get_gpu_memory()
            if required_memory_mb > 0 and free_mb >= required_memory_mb:
                break

    def _check_idle_models(self):
        """检查并卸载空闲模型"""
        for model in self.registry.get_loaded_models():
            idle_time = self.tracker.get_idle_time(model.name)
            timeout = PriorityManager.IDLE_TIMEOUTS.get(model.priority, 300)

            if idle_time >= timeout:
                logger.info(f"[Scheduler] 模型空闲超时: {model.name} ({idle_time}s > {timeout}s)")
                self.lifecycle_mgr.unload_model(model.name, reason="idle_timeout")


# ==================== 全局单例 ====================

_model_manager_instance = None


def get_model_manager():
    """获取GPU模型管理器单例"""
    global _model_manager_instance

    if _model_manager_instance is None:
        # 初始化所有组件
        registry = ModelRegistry()
        tracker = UsageTracker(registry)
        priority_mgr = PriorityManager(registry, tracker)
        lifecycle_mgr = LifecycleManager(registry)
        scheduler = Scheduler(registry, tracker, priority_mgr, lifecycle_mgr)

        _model_manager_instance = {
            'registry': registry,
            'tracker': tracker,
            'priority_mgr': priority_mgr,
            'lifecycle_mgr': lifecycle_mgr,
            'scheduler': scheduler
        }

        logger.info("[GPUModelManager] GPU模型管理器初始化完成")

    return _model_manager_instance


def init_model_manager():
    """初始化并启动GPU模型管理器"""
    manager = get_model_manager()
    manager['scheduler'].start()
    logger.info("[GPUModelManager] GPU模型管理器已启动")
    return manager


def shutdown_model_manager():
    """关闭GPU模型管理器"""
    global _model_manager_instance

    if _model_manager_instance:
        _model_manager_instance['scheduler'].stop()
        logger.info("[GPUModelManager] GPU模型管理器已关闭")


if __name__ == "__main__":
    # 测试代码
    manager = init_model_manager()

    print("=== GPU模型管理器测试 ===\n")

    # 显示所有模型
    registry = manager['registry']
    print("注册的模型:")
    for model in registry.get_all():
        print(f"  - {model.name} ({model.type.value}, 优先级:{model.priority.value})")

    print("\n测试完成")
