import json
import time
import threading
import logging
import asyncio
import re
import os
from typing import Dict, Any, Optional, List, Tuple
from task_manager import BaseTaskManager
from y_utils.logger import logger


class GroupedTaskManager(BaseTaskManager):
    """
    分组任务管理器，专门处理分组任务的队列和状态管理
    """

    def __init__(self, redis_host: str = 'localhost', redis_port: int = 6379, redis_db: int = 0, redis_password: Optional[str] = None):
        """初始化分组任务管理器"""
        super().__init__(redis_host=redis_host, redis_port=redis_port, redis_db=redis_db, redis_password=redis_password, key_prefix='grouped_task')
        logger.info("分组任务管理器初始化完成")

    def _get_failed_title(self) -> str:
        """获取失败任务的标题"""
        return "分组任务合成失败"

    def add_task(self, grouped_task_uuid: str, content: str, model_uuid: str, group_uuid: str, 
                 digital_human_count: int, digital_human_order: str, custom_order: Optional[str] = None) -> Dict[str, Any]:
        """
        添加新的分组任务

        Args:
            grouped_task_uuid: 分组任务UUID
            content: 文案内容
            model_uuid: 声音模型UUID
            group_uuid: 分组UUID
            digital_human_count: 数字人个数
            digital_human_order: 数字人出镜顺序
            custom_order: 自定义顺序

        Returns:
            任务数据字典
        """
        with self.lock:
            current_time = int(time.time())

            task_data = {
                'task_id': grouped_task_uuid,
                'grouped_task_uuid': grouped_task_uuid,
                'content': content,
                'model_uuid': model_uuid,
                'group_uuid': group_uuid,
                'digital_human_count': digital_human_count,
                'digital_human_order': digital_human_order,
                'custom_order': custom_order,
                'status': 'queued',
                'created_at': current_time,
                'updated_at': current_time,
                'current_step': 'content_splitting',  # 当前处理步骤
                'segments': [],  # 拆分后的文案片段
                'audio_tasks': [],  # 音频生成任务列表
                'video_tasks': [],  # 视频生成任务列表
                'final_video_path': None,  # 最终合成的视频路径
                'progress': 0,  # 进度百分比
                'error_reason': None
            }

            # 保存到内存
            self.tasks[grouped_task_uuid] = task_data

            # 保存到Redis
            self._save_task(grouped_task_uuid, task_data)

            logger.info(f"分组任务 {grouped_task_uuid} 添加成功")
            return task_data

    def update_task_step(self, task_id: str, step: str, progress: int = None, 
                        segments: List[str] = None, audio_tasks: List[Dict] = None, 
                        video_tasks: List[Dict] = None) -> Optional[Dict[str, Any]]:
        """
        更新任务处理步骤

        Args:
            task_id: 任务ID
            step: 当前步骤
            progress: 进度百分比
            segments: 文案片段列表
            audio_tasks: 音频任务列表
            video_tasks: 视频任务列表

        Returns:
            更新后的任务数据
        """
        with self.lock:
            if task_id not in self.tasks:
                logger.warning(f"Task {task_id} not found")
                return None

            current_time = int(time.time())
            task_data = self.tasks[task_id]
            
            task_data['current_step'] = step
            task_data['updated_at'] = current_time
            
            if progress is not None:
                task_data['progress'] = progress
            
            if segments is not None:
                task_data['segments'] = segments
                
            if audio_tasks is not None:
                task_data['audio_tasks'] = audio_tasks
                
            if video_tasks is not None:
                task_data['video_tasks'] = video_tasks

            # 保存到Redis
            self._save_task(task_id, task_data)

            logger.info(f"任务 {task_id} 步骤更新为: {step}, 进度: {progress}%")
            return task_data

    def mark_task_completed(self, task_id: str, final_video_path: str, download_url: str = None) -> Optional[Dict[str, Any]]:
        """
        标记任务为完成状态

        Args:
            task_id: 任务ID
            final_video_path: 最终视频文件路径
            download_url: 下载URL

        Returns:
            更新后的任务数据
        """
        with self.lock:
            if task_id not in self.tasks:
                logger.warning(f"Task {task_id} not found")
                return None

            current_time = int(time.time())
            task_data = self.tasks[task_id]
            
            task_data['status'] = 'completed'
            task_data['current_step'] = 'completed'
            task_data['progress'] = 100
            task_data['final_video_path'] = final_video_path
            task_data['download_url'] = download_url
            task_data['updated_at'] = current_time

            # 保存到Redis
            self._save_task(task_id, task_data)

            logger.info(f"分组任务 {task_id} 标记为完成")
            return task_data

    def mark_task_failed(self, task_id: str, error_reason: str) -> Optional[Dict[str, Any]]:
        """
        标记任务为失败状态

        Args:
            task_id: 任务ID
            error_reason: 失败原因

        Returns:
            更新后的任务数据
        """
        with self.lock:
            if task_id not in self.tasks:
                logger.warning(f"Task {task_id} not found")
                return None

            current_time = int(time.time())
            task_data = self.tasks[task_id]
            
            task_data['status'] = 'failed'
            task_data['error_reason'] = error_reason
            task_data['updated_at'] = current_time

            # 保存到Redis
            self._save_task(task_id, task_data)

            logger.error(f"分组任务 {task_id} 标记为失败: {error_reason}")
            return task_data


# 全局分组任务管理器实例
grouped_task_manager = None

def get_grouped_task_manager() -> GroupedTaskManager:
    """获取分组任务管理器实例"""
    global grouped_task_manager
    if grouped_task_manager is None:
        # 从配置文件读取Redis配置
        try:
            from config_manager import get_redis_config
            redis_config = get_redis_config()
            grouped_task_manager = GroupedTaskManager(
                redis_host=redis_config.get('host', 'localhost'),
                redis_port=redis_config.get('port', 6379),
                redis_db=redis_config.get('db', 0),
                redis_password=redis_config.get('password')
            )
        except Exception as e:
            logger.warning(f"无法从配置文件读取Redis配置，使用默认配置: {str(e)}")
            grouped_task_manager = GroupedTaskManager()
    
    return grouped_task_manager 