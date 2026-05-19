#!/usr/bin/env python3
"""
定时清理调度器模块
自动清理超过指定时间的已完成/失败任务
"""

import threading
import time
from datetime import datetime
from typing import Optional, Dict, Any, Callable
from dataclasses import dataclass, field

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

from cleanup_service import get_cleanup_service


@dataclass
class SchedulerConfig:
    """调度器配置"""
    enabled: bool = True  # 是否启用定时清理
    interval_hours: float = 1.0  # 清理间隔（小时）
    expire_hours: int = 24  # 任务过期时间（小时）
    run_on_startup: bool = True  # 启动时是否立即执行一次


@dataclass
class SchedulerStatus:
    """调度器状态"""
    is_running: bool = False
    last_run_time: Optional[datetime] = None
    last_run_result: Optional[Dict[str, Any]] = None
    next_run_time: Optional[datetime] = None
    total_runs: int = 0
    total_cleaned: int = 0
    errors: list = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_running": self.is_running,
            "last_run_time": self.last_run_time.isoformat() if self.last_run_time else None,
            "last_run_result": self.last_run_result,
            "next_run_time": self.next_run_time.isoformat() if self.next_run_time else None,
            "total_runs": self.total_runs,
            "total_cleaned": self.total_cleaned,
            "recent_errors": self.errors[-5:] if self.errors else []  # 只返回最近5个错误
        }


class ScheduledCleanupManager:
    """定时清理管理器"""

    def __init__(self, config: Optional[SchedulerConfig] = None):
        self.config = config or SchedulerConfig()
        self.status = SchedulerStatus()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._cleanup_service = get_cleanup_service()

    def _run_cleanup(self) -> Dict[str, Any]:
        """执行清理任务"""
        try:
            logger.info(f"[定时清理] 开始执行，过期时间阈值: {self.config.expire_hours} 小时")

            result = self._cleanup_service.scheduled_cleanup(hours=self.config.expire_hours)

            with self._lock:
                self.status.last_run_time = datetime.now()
                self.status.last_run_result = result
                self.status.total_runs += 1

                # 统计清理数量
                cleaned = (
                    result.get("grouped_tasks_cleaned", 0) +
                    result.get("grouped_mix_videos_cleaned", 0) +
                    result.get("tasks_cleaned", 0)
                )
                self.status.total_cleaned += cleaned

            logger.info(f"[定时清理] 执行完成，本次清理 {cleaned} 条记录")
            return result

        except Exception as e:
            error_msg = f"[定时清理] 执行失败: {str(e)}"
            logger.error(error_msg)

            with self._lock:
                self.status.errors.append({
                    "time": datetime.now().isoformat(),
                    "error": str(e)
                })
                # 只保留最近20个错误
                if len(self.status.errors) > 20:
                    self.status.errors = self.status.errors[-20:]

            return {"error": str(e)}

    def _scheduler_loop(self):
        """调度循环"""
        logger.info(f"[定时清理] 调度器启动，间隔: {self.config.interval_hours} 小时")

        # 计算间隔秒数
        interval_seconds = self.config.interval_hours * 3600

        # 如果配置为启动时执行
        if self.config.run_on_startup:
            logger.info("[定时清理] 启动时执行首次清理...")
            self._run_cleanup()

        while not self._stop_event.is_set():
            # 计算下次执行时间
            with self._lock:
                self.status.next_run_time = datetime.now() + \
                    __import__('datetime').timedelta(seconds=interval_seconds)

            # 等待指定时间或停止信号
            if self._stop_event.wait(interval_seconds):
                break  # 收到停止信号

            # 执行清理
            if not self._stop_event.is_set():
                self._run_cleanup()

        logger.info("[定时清理] 调度器已停止")

    def start(self) -> bool:
        """启动定时清理"""
        if not self.config.enabled:
            logger.warning("[定时清理] 调度器已禁用，不启动")
            return False

        with self._lock:
            if self.status.is_running:
                logger.warning("[定时清理] 调度器已在运行中")
                return False

            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._scheduler_loop,
                name="ScheduledCleanupThread",
                daemon=True
            )
            self._thread.start()
            self.status.is_running = True

        logger.info("[定时清理] 调度器启动成功")
        return True

    def stop(self) -> bool:
        """停止定时清理"""
        with self._lock:
            if not self.status.is_running:
                logger.warning("[定时清理] 调度器未在运行")
                return False

            self._stop_event.set()

            if self._thread and self._thread.is_alive():
                self._thread.join(timeout=5)

            self.status.is_running = False
            self.status.next_run_time = None

        logger.info("[定时清理] 调度器已停止")
        return True

    def run_now(self) -> Dict[str, Any]:
        """立即执行一次清理（不影响定时任务）"""
        logger.info("[定时清理] 手动触发清理...")
        return self._run_cleanup()

    def get_status(self) -> Dict[str, Any]:
        """获取调度器状态"""
        with self._lock:
            return {
                "config": {
                    "enabled": self.config.enabled,
                    "interval_hours": self.config.interval_hours,
                    "expire_hours": self.config.expire_hours,
                    "run_on_startup": self.config.run_on_startup
                },
                "status": self.status.to_dict()
            }

    def update_config(self,
                      enabled: Optional[bool] = None,
                      interval_hours: Optional[float] = None,
                      expire_hours: Optional[int] = None) -> Dict[str, Any]:
        """更新配置（需要重启调度器生效）"""
        with self._lock:
            if enabled is not None:
                self.config.enabled = enabled
            if interval_hours is not None:
                self.config.interval_hours = max(0.1, interval_hours)  # 最小0.1小时(6分钟)
            if expire_hours is not None:
                self.config.expire_hours = max(1, expire_hours)  # 最小1小时

        logger.info(f"[定时清理] 配置已更新: enabled={self.config.enabled}, "
                   f"interval={self.config.interval_hours}h, expire={self.config.expire_hours}h")

        return self.get_status()

    def preview_cleanup(self) -> Dict[str, Any]:
        """预览将要清理的数据"""
        return self._cleanup_service.get_cleanup_preview_by_time(hours=self.config.expire_hours)


# 全局单例
_scheduler_manager: Optional[ScheduledCleanupManager] = None


def get_scheduler_manager() -> ScheduledCleanupManager:
    """获取调度器管理器单例"""
    global _scheduler_manager
    if _scheduler_manager is None:
        _scheduler_manager = ScheduledCleanupManager()
    return _scheduler_manager


def init_scheduled_cleanup(
    enabled: bool = True,
    interval_hours: float = 1.0,
    expire_hours: int = 24,
    run_on_startup: bool = True
) -> ScheduledCleanupManager:
    """
    初始化并启动定时清理

    Args:
        enabled: 是否启用
        interval_hours: 清理间隔（小时）
        expire_hours: 任务过期时间（小时）
        run_on_startup: 启动时是否立即执行一次

    Returns:
        调度器管理器实例
    """
    global _scheduler_manager

    config = SchedulerConfig(
        enabled=enabled,
        interval_hours=interval_hours,
        expire_hours=expire_hours,
        run_on_startup=run_on_startup
    )

    _scheduler_manager = ScheduledCleanupManager(config)

    if enabled:
        _scheduler_manager.start()

    return _scheduler_manager
