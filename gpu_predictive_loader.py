"""
GPU模型预测性加载器
====================

功能：
- 检测用户打开页面时提前加载模型
- 减少用户等待时间
- 智能预测用户可能使用的模型

作者: HeyGem Team
版本: 1.0
"""

import time
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set
from collections import defaultdict, deque

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


class PredictiveLoader:
    """预测性加载器 - 提前加载用户可能使用的模型"""

    # 页面到模型的映射（基于实际路由路径）
    PAGE_MODEL_MAPPING = {
        # 任务创建页面（管理员和用户）- 使用 TTS 和数字人
        '/admin/tasks': ['index-tts-vllm', 'digital-human-worker'],
        '/user/tasks': ['index-tts-vllm', 'digital-human-worker'],

        # 分组任务页面（管理员和用户）- 使用 TTS 和数字人
        '/admin/grouped_tasks': ['index-tts-vllm', 'digital-human-worker'],
        '/user/grouped_tasks': ['index-tts-vllm', 'digital-human-worker'],

        # 分组数字人页面
        '/admin/grouped_digital_humans': ['digital-human-worker'],
        '/user/grouped_digital_humans': ['digital-human-worker'],

        # 分组混剪页面（管理员和用户）- 使用多个模型
        '/admin/grouped_mix_videos': ['index-tts-vllm', 'digital-human-worker', 'zm-srt-server'],
        '/user/grouped_mix_videos': ['index-tts-vllm', 'digital-human-worker', 'zm-srt-server'],

        # 混剪视频页面
        '/admin/mix_videos': ['index-tts-vllm', 'digital-human-worker'],
        '/user/mix_videos': ['index-tts-vllm', 'digital-human-worker'],

        # 人声分离页面（所有登录用户）
        '/vocal_separation': ['vocal-separation'],

        # 兼容旧路径（向后兼容）
        '/tts': ['index-tts-vllm'],
        '/digital': ['digital-human-worker'],
        '/srt': ['zm-srt-server'],
        '/vocal': ['vocal-separation'],
        '/grouped_mix': ['index-tts-vllm', 'digital-human-worker', 'zm-srt-server'],
    }

    def __init__(self, lifecycle_mgr, registry):
        """
        初始化预测性加载器

        Args:
            lifecycle_mgr: 生命周期管理器
            registry: 模型注册表
        """
        self.lifecycle_mgr = lifecycle_mgr
        self.registry = registry

        # 页面访问历史（用于学习用户行为）
        self.page_history = deque(maxlen=100)

        # 用户会话跟踪 (session_id -> 访问的页面列表)
        self.user_sessions: Dict[str, deque] = defaultdict(lambda: deque(maxlen=10))

        # 预加载队列
        self.preload_queue = deque(maxlen=50)

        # 已预加载的模型集合（避免重复加载）
        self.preloaded_models: Set[str] = set()

        # 预加载统计
        self.stats = {
            'total_predictions': 0,
            'successful_preloads': 0,
            'failed_preloads': 0,
            'cache_hits': 0  # 用户使用了预加载的模型
        }

        # 预加载工作线程
        self._stop_event = threading.Event()
        self._worker_thread = None
        self._is_running = False

        logger.info("[PredictiveLoader] 预测性加载器初始化完成")

    def start(self):
        """启动预加载工作线程"""
        if self._is_running:
            return

        self._stop_event.clear()
        self._worker_thread = threading.Thread(target=self._preload_worker, daemon=True)
        self._worker_thread.start()
        self._is_running = True

        logger.info("[PredictiveLoader] 预加载器已启动")

    def stop(self):
        """停止预加载工作线程"""
        if not self._is_running:
            return

        self._stop_event.set()
        if self._worker_thread:
            self._worker_thread.join(timeout=5)

        self._is_running = False
        logger.info("[PredictiveLoader] 预加载器已停止")

    def on_page_visit(self, page_path: str, session_id: Optional[str] = None):
        """
        用户访问页面时触发

        Args:
            page_path: 页面路径（如 /tts, /digital_human）
            session_id: 用户会话ID（可选）
        """
        logger.info(f"[PredictiveLoader] 检测到页面访问: {page_path}")

        # 记录访问历史
        self.page_history.append({
            'path': page_path,
            'session_id': session_id,
            'timestamp': datetime.now()
        })

        if session_id:
            self.user_sessions[session_id].append(page_path)

        # 预测需要加载的模型
        models_to_preload = self._predict_models(page_path, session_id)

        if models_to_preload:
            self._queue_preload(models_to_preload, page_path)

    def _predict_models(self, page_path: str, session_id: Optional[str] = None) -> List[str]:
        """
        预测需要加载的模型

        Args:
            page_path: 页面路径
            session_id: 用户会话ID

        Returns:
            需要预加载的模型列表
        """
        models = []

        # 1. 基于页面路径的直接映射
        for pattern, model_list in self.PAGE_MODEL_MAPPING.items():
            if pattern in page_path:
                models.extend(model_list)

        # 2. 基于用户历史行为的预测（可选增强）
        if session_id and session_id in self.user_sessions:
            session_pages = list(self.user_sessions[session_id])
            if len(session_pages) >= 2:
                # 如果用户访问了TTS页面，接下来可能访问数字人页面
                if '/tts' in session_pages[-2] and 'digital' not in page_path:
                    models.append('digital-human-worker')

        # 去重
        models = list(set(models))

        # 过滤掉已加载的模型
        models = [m for m in models if self.registry.get(m) and
                  self.registry.get(m).status.value != 'loaded']

        return models

    def _queue_preload(self, models: List[str], page_path: str):
        """将模型加入预加载队列"""
        for model_name in models:
            self.preload_queue.append({
                'model_name': model_name,
                'page_path': page_path,
                'queued_at': datetime.now()
            })
            self.stats['total_predictions'] += 1
            logger.info(f"[PredictiveLoader] 已加入预加载队列: {model_name} (触发页面: {page_path})")

    def _preload_worker(self):
        """预加载工作线程"""
        logger.info("[PredictiveLoader] 预加载工作线程已启动")

        while not self._stop_event.is_set():
            try:
                if self.preload_queue:
                    task = self.preload_queue.popleft()
                    self._execute_preload(task)
                else:
                    # 队列为空，等待
                    time.sleep(1)
            except Exception as e:
                logger.error(f"[PredictiveLoader] 预加载工作线程异常: {e}")
                time.sleep(1)

        logger.info("[PredictiveLoader] 预加载工作线程已停止")

    def _execute_preload(self, task: Dict):
        """
        执行预加载任务

        Args:
            task: 预加载任务 {model_name, page_path, queued_at}
        """
        model_name = task['model_name']
        page_path = task['page_path']

        # 检查模型是否已加载
        model = self.registry.get(model_name)
        if not model:
            logger.warning(f"[PredictiveLoader] 模型不存在: {model_name}")
            self.stats['failed_preloads'] += 1
            return

        if model.status.value == 'loaded':
            logger.info(f"[PredictiveLoader] 模型已加载，跳过: {model_name}")
            self.preloaded_models.add(model_name)
            return

        # 检查队列时间（如果超过5分钟，可能已过期）
        age = (datetime.now() - task['queued_at']).total_seconds()
        if age > 300:  # 5分钟
            logger.info(f"[PredictiveLoader] 预加载任务已过期: {model_name} ({age:.0f}秒)")
            self.stats['failed_preloads'] += 1
            return

        # 检查显存是否充足（预留20%显存）
        try:
            import subprocess
            result = subprocess.run(
                ['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                free_mb = int(result.stdout.strip())
                required_mb = model.expected_memory_mb

                # 需要预留至少20%显存或4GB
                reserve_mb = max(free_mb * 0.2, 4000)

                if free_mb - required_mb < reserve_mb:
                    logger.warning(f"[PredictiveLoader] 显存不足，取消预加载: {model_name} (需要{required_mb}MB, 可用{free_mb}MB)")
                    self.stats['failed_preloads'] += 1
                    return
        except:
            pass

        # 执行预加载
        logger.info(f"[PredictiveLoader] 开始预加载模型: {model_name} (页面: {page_path})")

        success = self.lifecycle_mgr.load_model(model_name, reason=f"predictive_preload:{page_path}")

        if success:
            self.preloaded_models.add(model_name)
            self.stats['successful_preloads'] += 1
            logger.info(f"[PredictiveLoader] 模型预加载成功: {model_name}")
        else:
            self.stats['failed_preloads'] += 1
            logger.error(f"[PredictiveLoader] 模型预加载失败: {model_name}")

    def on_model_used(self, model_name: str):
        """
        模型被使用时触发（用于统计预加载命中率）

        Args:
            model_name: 模型名称
        """
        if model_name in self.preloaded_models:
            self.stats['cache_hits'] += 1
            logger.info(f"[PredictiveLoader] 预加载命中: {model_name}")
            # 从已预加载集合中移除（下次使用需重新预加载）
            self.preloaded_models.discard(model_name)

    def get_stats(self) -> Dict:
        """获取预加载统计信息"""
        hit_rate = 0
        if self.stats['successful_preloads'] > 0:
            hit_rate = (self.stats['cache_hits'] / self.stats['successful_preloads']) * 100

        return {
            'total_predictions': self.stats['total_predictions'],
            'successful_preloads': self.stats['successful_preloads'],
            'failed_preloads': self.stats['failed_preloads'],
            'cache_hits': self.stats['cache_hits'],
            'hit_rate_percent': round(hit_rate, 2),
            'queue_length': len(self.preload_queue),
            'preloaded_models': list(self.preloaded_models)
        }

    def clear_preloaded(self):
        """清除预加载标记（用于测试）"""
        self.preloaded_models.clear()
        logger.info("[PredictiveLoader] 已清除预加载标记")


# 全局单例
_predictive_loader_instance: Optional[PredictiveLoader] = None


def get_predictive_loader():
    """获取预测性加载器单例"""
    return _predictive_loader_instance


def init_predictive_loader(lifecycle_mgr, registry):
    """初始化并启动预测性加载器"""
    global _predictive_loader_instance

    if _predictive_loader_instance is None:
        _predictive_loader_instance = PredictiveLoader(lifecycle_mgr, registry)
        _predictive_loader_instance.start()
        logger.info("[PredictiveLoader] 预测性加载器已启动")

    return _predictive_loader_instance


def shutdown_predictive_loader():
    """关闭预测性加载器"""
    global _predictive_loader_instance

    if _predictive_loader_instance:
        _predictive_loader_instance.stop()
        logger.info("[PredictiveLoader] 预测性加载器已关闭")


if __name__ == "__main__":
    # 测试代码
    print("=== 预测性加载器测试 ===\n")

    # 模拟创建加载器
    class MockLifecycleMgr:
        def load_model(self, name, reason):
            print(f"  [Mock] 加载模型: {name} (原因: {reason})")
            return True

    class MockModel:
        def __init__(self):
            self.status = type('obj', (object,), {'value': 'unloaded'})
            self.expected_memory_mb = 1000

    class MockRegistry:
        def get(self, name):
            return MockModel()

    loader = PredictiveLoader(MockLifecycleMgr(), MockRegistry())
    loader.start()

    # 模拟页面访问
    print("1. 用户访问TTS页面")
    loader.on_page_visit('/tts', session_id='user123')

    time.sleep(2)

    print("\n2. 用户访问数字人页面")
    loader.on_page_visit('/digital_human', session_id='user123')

    time.sleep(2)

    print("\n3. 获取统计信息")
    stats = loader.get_stats()
    print(f"  总预测: {stats['total_predictions']}")
    print(f"  成功预加载: {stats['successful_preloads']}")
    print(f"  命中率: {stats['hit_rate_percent']}%")

    loader.stop()
    print("\n测试完成")
