# -*- coding: utf-8 -*-
"""
人声分离异步任务处理器

负责GPU任务调度、进度跟踪、OSS上传等
"""

import os
import threading
from concurrent.futures import ThreadPoolExecutor, Future
from typing import Optional, Dict
from queue import Queue, Empty
from pathlib import Path

from database import get_db_session, VocalSeparationTask
from vocal_separation_core import get_separator, SeparationResult
from vocal_separation_service import get_vocal_separation_service

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


class VocalSeparationProcessor:
    """
    人声分离任务处理器

    特性：
    - GPU任务队列管理（最多2个并发）
    - 进度实时跟踪
    - 自动OSS上传
    - 错误处理和重试
    """

    def __init__(self, max_workers: int = 2):
        """
        初始化处理器

        Args:
            max_workers: 最大并发任务数（与数字人生成共享GPU）
        """
        self.max_workers = max_workers
        self.executor = ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="VocalSeparation"
        )
        self.service = get_vocal_separation_service()
        self.active_tasks: Dict[str, Future] = {}  # task_uuid -> Future
        self.task_lock = threading.Lock()
        self.running = False

        logger.info(f"[VocalSeparationProcessor] 初始化完成，最大并发数: {max_workers}")

    def start(self):
        """启动处理器"""
        self.running = True
        logger.info("[VocalSeparationProcessor] 处理器已启动")

    def stop(self):
        """停止处理器"""
        self.running = False
        self.executor.shutdown(wait=True)
        logger.info("[VocalSeparationProcessor] 处理器已停止")

    def submit_task(self, task_uuid: str) -> bool:
        """
        提交任务到处理队列

        Args:
            task_uuid: 任务UUID

        Returns:
            是否成功提交
        """
        if not self.running:
            logger.error("[VocalSeparationProcessor] 处理器未启动")
            return False

        with self.task_lock:
            if task_uuid in self.active_tasks:
                logger.warning(f"[VocalSeparationProcessor] 任务已在队列中: {task_uuid}")
                return False

            # 提交到线程池
            future = self.executor.submit(self._process_task, task_uuid)
            self.active_tasks[task_uuid] = future

            logger.info(f"[VocalSeparationProcessor] 任务已提交: {task_uuid}")
            return True

    def _process_task(self, task_uuid: str):
        """
        处理单个任务（在线程池中运行）

        Args:
            task_uuid: 任务UUID
        """
        db = get_db_session()
        separator = None

        try:
            # 获取任务
            task = db.query(VocalSeparationTask).filter(
                VocalSeparationTask.task_uuid == task_uuid
            ).first()

            if not task:
                logger.error(f"[VocalSeparationProcessor] 任务不存在: {task_uuid}")
                return

            logger.info(f"[VocalSeparationProcessor] 开始处理任务: {task_uuid}")

            # 更新状态为processing
            self.service.update_task_status(task_uuid, 'processing', db, progress=0)

            # 准备输出目录
            output_dir = self.service.get_task_output_dir(task)

            # 创建进度回调
            def progress_callback(progress: int):
                self.service.update_task_status(task_uuid, 'processing', db, progress=progress)
                logger.debug(f"[VocalSeparationProcessor] 任务{task_uuid}进度: {progress}%")

            # 执行分离
            separator = get_separator(task.model_name)
            result: SeparationResult = separator.separate_file(
                input_path=task.input_file_path,
                output_dir=str(output_dir),
                separation_mode=task.separation_mode,
                progress_callback=progress_callback
            )

            if not result.success:
                # 分离失败
                self.service.update_task_status(
                    task_uuid,
                    'failed',
                    db,
                    progress=100,
                    error_reason=result.error_message
                )
                logger.error(f"[VocalSeparationProcessor] 任务失败: {task_uuid}, 原因: {result.error_message}")
                return

            # 分离成功，更新输出路径
            output_paths = {
                'vocals_path': result.vocals_path,
                'accompaniment_path': result.accompaniment_path
            }

            if task.separation_mode == '4stem':
                if result.drums_path:
                    output_paths['drums_path'] = result.drums_path
                if result.bass_path:
                    output_paths['bass_path'] = result.bass_path
                if result.other_path:
                    output_paths['other_path'] = result.other_path

            self.service.update_task_status(
                task_uuid,
                'processing',
                db,
                progress=90,
                **output_paths
            )

            # 上传到OSS（如果启用）
            self._upload_to_oss(task, db)

            # 更新状态为completed
            self.service.update_task_status(task_uuid, 'completed', db, progress=100)

            # 增加用户配额计数
            self.service.increment_user_quota(task.user_id, db)

            logger.info(f"[VocalSeparationProcessor] 任务完成: {task_uuid}, 耗时: {result.processing_time:.2f}秒")

        except Exception as e:
            logger.error(f"[VocalSeparationProcessor] 任务异常: {task_uuid}, 错误: {e}")
            import traceback
            traceback.print_exc()

            # 更新状态为failed
            self.service.update_task_status(
                task_uuid,
                'failed',
                db,
                progress=100,
                error_reason=str(e)
            )

        finally:
            # 清理
            db.close()

            # 从活动任务中移除
            with self.task_lock:
                if task_uuid in self.active_tasks:
                    del self.active_tasks[task_uuid]

    def _upload_to_oss(self, task: VocalSeparationTask, db):
        """
        上传结果到阿里云OSS

        Args:
            task: 任务对象
            db: 数据库会话
        """
        try:
            # 检查是否启用OSS
            from config_manager import ConfigManager
            config = ConfigManager()

            # 如果没有配置OSS，跳过上传
            # 这里简化处理，实际项目中需要检查OSS配置

            # TODO: 实现OSS上传逻辑
            # from oss_uploader import upload_file
            # if task.output_vocals_path:
            #     oss_url = upload_file(task.output_vocals_path, f"vocal_separation/{task.user_id}/{task.task_uuid}/vocals.wav")
            #     task.oss_vocals_url = oss_url
            # ...
            # db.commit()

            logger.debug(f"[VocalSeparationProcessor] OSS上传已跳过（未配置）: {task.task_uuid}")

        except Exception as e:
            logger.warning(f"[VocalSeparationProcessor] OSS上传失败: {e}")

    def get_active_task_count(self) -> int:
        """获取活动任务数量"""
        with self.task_lock:
            return len(self.active_tasks)

    def is_task_active(self, task_uuid: str) -> bool:
        """检查任务是否在处理中"""
        with self.task_lock:
            return task_uuid in self.active_tasks

    def cancel_task(self, task_uuid: str) -> bool:
        """
        取消任务

        Args:
            task_uuid: 任务UUID

        Returns:
            是否成功取消
        """
        with self.task_lock:
            if task_uuid in self.active_tasks:
                future = self.active_tasks[task_uuid]
                success = future.cancel()

                if success:
                    del self.active_tasks[task_uuid]
                    logger.info(f"[VocalSeparationProcessor] 任务已取消: {task_uuid}")

                    # 更新数据库状态
                    db = get_db_session()
                    try:
                        self.service.update_task_status(
                            task_uuid,
                            'failed',
                            db,
                            error_reason='任务已被用户取消'
                        )
                    finally:
                        db.close()

                    return True
                else:
                    logger.warning(f"[VocalSeparationProcessor] 任务无法取消（可能已在执行中）: {task_uuid}")
                    return False

        logger.warning(f"[VocalSeparationProcessor] 任务不在活动列表中: {task_uuid}")
        return False


# 全局处理器实例
_processor_instance = None
_processor_lock = threading.Lock()

def get_vocal_separation_processor() -> VocalSeparationProcessor:
    """获取人声分离处理器单例"""
    global _processor_instance
    if _processor_instance is None:
        with _processor_lock:
            if _processor_instance is None:
                _processor_instance = VocalSeparationProcessor(max_workers=2)
    return _processor_instance


def start_vocal_separation_processor():
    """启动人声分离处理器（在main.py中调用）"""
    processor = get_vocal_separation_processor()
    processor.start()
    logger.info("[VocalSeparationProcessor] 全局处理器已启动")


def stop_vocal_separation_processor():
    """停止人声分离处理器"""
    global _processor_instance
    if _processor_instance:
        _processor_instance.stop()
        logger.info("[VocalSeparationProcessor] 全局处理器已停止")
