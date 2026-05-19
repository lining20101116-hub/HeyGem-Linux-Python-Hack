"""
网感效果智能路由系统

功能:
1. 健康监控 - 跟踪开拍API的成功率、延迟、可用性
2. 智能路由 - 根据健康状态选择开拍API或本地渲染
3. 自动降级 - 开拍失败时自动切换到本地渲染
4. 数据统计 - 记录处理结果用于优化决策

路由策略:
- 开拍优先：优先使用开拍，失败后降级到本地
- 本地优先：优先使用本地，特定场景使用开拍
- 智能选择：根据健康评分自动选择最佳方案
- 仅开拍：只使用开拍API
- 仅本地：只使用本地渲染
"""

import os
import time
import json
import threading
from typing import Optional, Dict, Any, Tuple, List, Callable
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from enum import Enum
from collections import deque

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


class RoutingStrategy(Enum):
    """路由策略枚举"""
    KAIPAI_FIRST = "kaipai_first"        # 开拍优先，失败降级本地
    LOCAL_FIRST = "local_first"          # 本地优先，特定场景用开拍
    SMART = "smart"                       # 智能选择
    KAIPAI_ONLY = "kaipai_only"          # 仅开拍
    LOCAL_ONLY = "local_only"            # 仅本地


class ProcessingResult(Enum):
    """处理结果枚举"""
    SUCCESS = "success"
    FAILED = "failed"
    TIMEOUT = "timeout"
    DEGRADED = "degraded"  # 降级成功（开拍失败，本地成功）


@dataclass
class HealthMetrics:
    """健康指标"""
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    timeout_requests: int = 0
    degraded_requests: int = 0  # 降级到本地的次数
    total_latency_ms: float = 0
    last_success_time: Optional[datetime] = None
    last_failure_time: Optional[datetime] = None
    last_error_message: Optional[str] = None
    consecutive_failures: int = 0
    consecutive_successes: int = 0

    @property
    def success_rate(self) -> float:
        """成功率 (0-1)"""
        if self.total_requests == 0:
            return 1.0  # 默认认为可用
        return self.successful_requests / self.total_requests

    @property
    def average_latency_ms(self) -> float:
        """平均延迟（毫秒）"""
        if self.successful_requests == 0:
            return 0
        return self.total_latency_ms / self.successful_requests

    @property
    def is_healthy(self) -> bool:
        """是否健康"""
        # 连续失败3次以上视为不健康
        if self.consecutive_failures >= 3:
            return False
        # 最近1小时内失败率超过50%视为不健康
        if self.total_requests >= 5 and self.success_rate < 0.5:
            return False
        return True

    @property
    def health_score(self) -> float:
        """
        健康评分 (0-100)

        评分因素:
        - 成功率 (40分)
        - 延迟表现 (20分)
        - 连续成功/失败 (20分)
        - 最近活动 (20分)
        """
        score = 0

        # 成功率评分 (40分)
        score += self.success_rate * 40

        # 延迟评分 (20分) - 1秒以内满分，超过10秒0分
        if self.average_latency_ms > 0:
            latency_score = max(0, 20 - (self.average_latency_ms / 1000) * 2)
            score += latency_score
        else:
            score += 20

        # 连续表现评分 (20分)
        if self.consecutive_successes >= 5:
            score += 20
        elif self.consecutive_successes >= 3:
            score += 15
        elif self.consecutive_failures >= 5:
            score += 0
        elif self.consecutive_failures >= 3:
            score += 5
        else:
            score += 10

        # 最近活动评分 (20分)
        if self.last_success_time:
            hours_since_success = (datetime.now() - self.last_success_time).total_seconds() / 3600
            if hours_since_success < 1:
                score += 20
            elif hours_since_success < 6:
                score += 15
            elif hours_since_success < 24:
                score += 10
            else:
                score += 5
        else:
            score += 10  # 从未成功过，给个中间分

        return min(100, max(0, score))


@dataclass
class ProcessingRecord:
    """处理记录"""
    timestamp: datetime
    video_path: str
    routing_decision: str  # kaipai / local
    result: ProcessingResult
    latency_ms: float
    error_message: Optional[str] = None
    fallback_used: bool = False


class HealthMonitor:
    """健康监控器"""

    # 保留最近N条记录
    MAX_RECORDS = 100
    # 统计窗口（小时）
    STATS_WINDOW_HOURS = 24

    def __init__(self):
        self.kaipai_metrics = HealthMetrics()
        self.local_metrics = HealthMetrics()
        self.records: deque = deque(maxlen=self.MAX_RECORDS)
        self._lock = threading.Lock()

    def record_kaipai_result(self, success: bool, latency_ms: float,
                              error_message: Optional[str] = None):
        """记录开拍API结果"""
        with self._lock:
            self.kaipai_metrics.total_requests += 1

            if success:
                self.kaipai_metrics.successful_requests += 1
                self.kaipai_metrics.total_latency_ms += latency_ms
                self.kaipai_metrics.last_success_time = datetime.now()
                self.kaipai_metrics.consecutive_successes += 1
                self.kaipai_metrics.consecutive_failures = 0
            else:
                self.kaipai_metrics.failed_requests += 1
                self.kaipai_metrics.last_failure_time = datetime.now()
                self.kaipai_metrics.last_error_message = error_message
                self.kaipai_metrics.consecutive_failures += 1
                self.kaipai_metrics.consecutive_successes = 0

    def record_local_result(self, success: bool, latency_ms: float,
                             error_message: Optional[str] = None):
        """记录本地渲染结果"""
        with self._lock:
            self.local_metrics.total_requests += 1

            if success:
                self.local_metrics.successful_requests += 1
                self.local_metrics.total_latency_ms += latency_ms
                self.local_metrics.last_success_time = datetime.now()
                self.local_metrics.consecutive_successes += 1
                self.local_metrics.consecutive_failures = 0
            else:
                self.local_metrics.failed_requests += 1
                self.local_metrics.last_failure_time = datetime.now()
                self.local_metrics.last_error_message = error_message
                self.local_metrics.consecutive_failures += 1
                self.local_metrics.consecutive_successes = 0

    def record_degradation(self):
        """记录降级事件"""
        with self._lock:
            self.kaipai_metrics.degraded_requests += 1

    def add_processing_record(self, record: ProcessingRecord):
        """添加处理记录"""
        with self._lock:
            self.records.append(record)

    def get_kaipai_health(self) -> Dict[str, Any]:
        """获取开拍API健康状态"""
        with self._lock:
            return {
                "is_healthy": self.kaipai_metrics.is_healthy,
                "health_score": self.kaipai_metrics.health_score,
                "success_rate": self.kaipai_metrics.success_rate,
                "average_latency_ms": self.kaipai_metrics.average_latency_ms,
                "total_requests": self.kaipai_metrics.total_requests,
                "consecutive_failures": self.kaipai_metrics.consecutive_failures,
                "last_success": self.kaipai_metrics.last_success_time.isoformat() if self.kaipai_metrics.last_success_time else None,
                "last_failure": self.kaipai_metrics.last_failure_time.isoformat() if self.kaipai_metrics.last_failure_time else None,
                "last_error": self.kaipai_metrics.last_error_message
            }

    def get_local_health(self) -> Dict[str, Any]:
        """获取本地渲染健康状态"""
        with self._lock:
            return {
                "is_healthy": self.local_metrics.is_healthy,
                "health_score": self.local_metrics.health_score,
                "success_rate": self.local_metrics.success_rate,
                "average_latency_ms": self.local_metrics.average_latency_ms,
                "total_requests": self.local_metrics.total_requests
            }

    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        with self._lock:
            return {
                "kaipai": self.get_kaipai_health(),
                "local": self.get_local_health(),
                "degradation_count": self.kaipai_metrics.degraded_requests,
                "recent_records_count": len(self.records)
            }

    def should_use_kaipai(self, strategy: RoutingStrategy) -> bool:
        """根据策略决定是否使用开拍API"""
        if strategy == RoutingStrategy.KAIPAI_ONLY:
            return True
        elif strategy == RoutingStrategy.LOCAL_ONLY:
            return False
        elif strategy == RoutingStrategy.LOCAL_FIRST:
            return False
        elif strategy == RoutingStrategy.KAIPAI_FIRST:
            # "开拍优先" should always attempt Kaipai first and let the
            # fallback logic decide whether to degrade to local rendering.
            return True
        elif strategy == RoutingStrategy.SMART:
            # 智能选择：比较健康评分
            kaipai_score = self.kaipai_metrics.health_score
            local_score = self.local_metrics.health_score

            # 开拍评分高于本地且健康，使用开拍
            if kaipai_score > local_score and self.kaipai_metrics.is_healthy:
                return True
            # 开拍不健康但本地也不健康，还是尝试开拍
            elif not self.kaipai_metrics.is_healthy and not self.local_metrics.is_healthy:
                return True
            # 否则使用本地
            else:
                return False

        return True  # 默认使用开拍


class WangganSmartRouter:
    """网感效果智能路由器"""

    def __init__(self, strategy: RoutingStrategy = RoutingStrategy.KAIPAI_FIRST):
        self.strategy = strategy
        self.monitor = HealthMonitor()

    def set_strategy(self, strategy: RoutingStrategy):
        """设置路由策略"""
        self.strategy = strategy
        logger.info(f"路由策略已设置为: {strategy.value}")

    def process_video(self, video_path: str, output_path: str,
                       title_text: Optional[str] = None,
                       kaipai_processor: Optional[Callable] = None,
                       local_processor: Optional[Callable] = None,
                       **kwargs) -> Tuple[bool, str, str]:
        """
        处理视频 - 智能路由

        Args:
            video_path: 输入视频路径
            output_path: 输出视频路径
            title_text: 标题文字
            kaipai_processor: 开拍处理函数 (video_path, output_path, **kwargs) -> (success, message)
            local_processor: 本地处理函数 (video_path, output_path, title_text, **kwargs) -> (success, message)
            **kwargs: 额外参数

        Returns:
            (success, final_output_path, message)
        """
        start_time = time.time()
        use_kaipai = self.monitor.should_use_kaipai(self.strategy)

        logger.info(f"智能路由决策: {'开拍API' if use_kaipai else '本地渲染'}")
        logger.info(f"  策略: {self.strategy.value}")
        logger.info(f"  开拍健康评分: {self.monitor.kaipai_metrics.health_score:.1f}")
        logger.info(f"  本地健康评分: {self.monitor.local_metrics.health_score:.1f}")

        if use_kaipai and kaipai_processor:
            # 尝试开拍
            try:
                success, message = kaipai_processor(video_path, output_path, **kwargs)
                latency_ms = (time.time() - start_time) * 1000

                if success:
                    self.monitor.record_kaipai_result(True, latency_ms)
                    self._add_record(video_path, "kaipai", ProcessingResult.SUCCESS, latency_ms)
                    return True, output_path, f"[开拍] {message}"
                else:
                    self.monitor.record_kaipai_result(False, latency_ms, message)

                    # 尝试降级到本地
                    if self.strategy != RoutingStrategy.KAIPAI_ONLY and local_processor:
                        logger.info("开拍失败，降级到本地渲染...")
                        self.monitor.record_degradation()

                        local_start = time.time()
                        local_success, local_message = local_processor(
                            video_path, output_path, title_text, **kwargs
                        )
                        local_latency = (time.time() - local_start) * 1000

                        if local_success:
                            self.monitor.record_local_result(True, local_latency)
                            self._add_record(video_path, "local", ProcessingResult.DEGRADED,
                                            latency_ms + local_latency, fallback_used=True)
                            return True, output_path, f"[本地降级] 开拍失败({message})，本地渲染成功"
                        else:
                            self.monitor.record_local_result(False, local_latency, local_message)
                            self._add_record(video_path, "local", ProcessingResult.FAILED,
                                            latency_ms + local_latency, error_message=local_message)
                            return False, "", f"开拍失败({message})，本地也失败({local_message})"
                    else:
                        self._add_record(video_path, "kaipai", ProcessingResult.FAILED,
                                        latency_ms, error_message=message)
                        return False, "", f"[开拍] {message}"

            except Exception as e:
                latency_ms = (time.time() - start_time) * 1000
                self.monitor.record_kaipai_result(False, latency_ms, str(e))

                # 异常时也尝试降级
                if self.strategy != RoutingStrategy.KAIPAI_ONLY and local_processor:
                    logger.info(f"开拍异常({e})，降级到本地渲染...")
                    self.monitor.record_degradation()

                    try:
                        local_start = time.time()
                        local_success, local_message = local_processor(
                            video_path, output_path, title_text, **kwargs
                        )
                        local_latency = (time.time() - local_start) * 1000

                        if local_success:
                            self.monitor.record_local_result(True, local_latency)
                            self._add_record(video_path, "local", ProcessingResult.DEGRADED,
                                            latency_ms + local_latency, fallback_used=True)
                            return True, output_path, f"[本地降级] 开拍异常，本地渲染成功"
                        else:
                            self.monitor.record_local_result(False, local_latency, local_message)
                            return False, "", f"开拍异常，本地也失败({local_message})"
                    except Exception as le:
                        return False, "", f"开拍异常({e})，本地也异常({le})"

                return False, "", f"[开拍] 异常: {e}"

        elif local_processor:
            # 使用本地渲染
            try:
                success, message = local_processor(video_path, output_path, title_text, **kwargs)
                latency_ms = (time.time() - start_time) * 1000

                if success:
                    self.monitor.record_local_result(True, latency_ms)
                    self._add_record(video_path, "local", ProcessingResult.SUCCESS, latency_ms)
                    return True, output_path, f"[本地] {message}"
                else:
                    self.monitor.record_local_result(False, latency_ms, message)
                    self._add_record(video_path, "local", ProcessingResult.FAILED,
                                    latency_ms, error_message=message)
                    return False, "", f"[本地] {message}"

            except Exception as e:
                latency_ms = (time.time() - start_time) * 1000
                self.monitor.record_local_result(False, latency_ms, str(e))
                return False, "", f"[本地] 异常: {e}"

        else:
            return False, "", "没有可用的处理器"

    def _add_record(self, video_path: str, routing_decision: str,
                    result: ProcessingResult, latency_ms: float,
                    error_message: Optional[str] = None, fallback_used: bool = False):
        """添加处理记录"""
        record = ProcessingRecord(
            timestamp=datetime.now(),
            video_path=video_path,
            routing_decision=routing_decision,
            result=result,
            latency_ms=latency_ms,
            error_message=error_message,
            fallback_used=fallback_used
        )
        self.monitor.add_processing_record(record)

    def get_health_report(self) -> Dict[str, Any]:
        """获取健康报告"""
        stats = self.monitor.get_statistics()
        stats["current_strategy"] = self.strategy.value
        stats["recommended_strategy"] = self._get_recommended_strategy().value
        return stats

    def _get_recommended_strategy(self) -> RoutingStrategy:
        """根据当前健康状态推荐策略"""
        kaipai_score = self.monitor.kaipai_metrics.health_score
        local_score = self.monitor.local_metrics.health_score

        # 开拍评分很低时推荐本地优先
        if kaipai_score < 30:
            return RoutingStrategy.LOCAL_FIRST

        # 两者都健康时推荐开拍优先（效果更好）
        if kaipai_score > 70 and self.monitor.kaipai_metrics.is_healthy:
            return RoutingStrategy.KAIPAI_FIRST

        # 默认智能选择
        return RoutingStrategy.SMART


# 全局实例
_router = None


def get_smart_router() -> WangganSmartRouter:
    """获取智能路由器单例"""
    global _router
    if _router is None:
        _router = WangganSmartRouter()
    return _router


def set_routing_strategy(strategy: str):
    """设置路由策略"""
    try:
        s = RoutingStrategy(strategy)
        get_smart_router().set_strategy(s)
    except ValueError:
        logger.error(f"无效的路由策略: {strategy}")


def get_health_report() -> Dict[str, Any]:
    """获取健康报告"""
    return get_smart_router().get_health_report()


if __name__ == '__main__':
    # 测试代码
    import logging
    logging.basicConfig(level=logging.INFO)

    router = get_smart_router()

    print("智能路由器初始化完成")
    print(f"当前策略: {router.strategy.value}")
    print(f"健康报告: {json.dumps(router.get_health_report(), indent=2, default=str)}")

    # 模拟一些结果
    router.monitor.record_kaipai_result(True, 5000)
    router.monitor.record_kaipai_result(True, 4500)
    router.monitor.record_kaipai_result(False, 10000, "get audio fail")
    router.monitor.record_local_result(True, 8000)

    print(f"\n模拟后健康报告:")
    print(json.dumps(router.get_health_report(), indent=2, default=str))
