# -*- coding: utf-8 -*-
"""
人声分离业务逻辑服务层

处理配额管理、任务创建、OSS上传等业务逻辑
"""

import os
import shutil
from datetime import datetime, timedelta
from typing import Optional, Dict, Tuple
from pathlib import Path

from sqlalchemy.orm import Session
from database import (
    VocalSeparationTask,
    UserVocalSeparationQuota,
    User,
    get_db_session
)

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


class VocalSeparationService:
    """人声分离业务服务"""

    # 文件大小限制（100MB）
    MAX_FILE_SIZE = 100 * 1024 * 1024

    # 支持的音频格式
    SUPPORTED_FORMATS = {'.wav', '.mp3', '.flac', '.ogg', '.m4a', '.aac'}

    # 默认配额
    DEFAULT_DAILY_LIMIT = 10
    DEFAULT_MONTHLY_LIMIT = 100

    def __init__(self):
        self.base_output_dir = Path('result/vocal_separation')
        self.base_temp_dir = Path('temp/vocal_separation')
        self.base_output_dir.mkdir(parents=True, exist_ok=True)
        self.base_temp_dir.mkdir(parents=True, exist_ok=True)

    def check_user_quota(self, user_id: int, db: Session) -> Tuple[bool, str, Dict]:
        """
        检查用户配额

        Returns:
            (可以使用, 消息, 配额信息字典)
        """
        # 获取或创建用户配额记录
        quota = db.query(UserVocalSeparationQuota).filter(
            UserVocalSeparationQuota.user_id == user_id
        ).first()

        if not quota:
            # 首次使用，创建配额记录
            quota = UserVocalSeparationQuota(
                user_id=user_id,
                daily_limit=self.DEFAULT_DAILY_LIMIT,
                monthly_limit=self.DEFAULT_MONTHLY_LIMIT,
                daily_used=0,
                monthly_used=0,
                is_unlimited=0
            )
            db.add(quota)
            db.commit()
            db.refresh(quota)

        # 检查是否无限额（管理员）
        if quota.is_unlimited == 1:
            return True, "无限额用户", {
                'daily_limit': -1,
                'daily_used': quota.daily_used,
                'monthly_limit': -1,
                'monthly_used': quota.monthly_used,
                'is_unlimited': True
            }

        # 检查是否需要重置每日配额
        today = datetime.now().date()
        last_reset = quota.last_reset_date.date() if quota.last_reset_date else today
        if today > last_reset:
            quota.daily_used = 0
            quota.last_reset_date = datetime.now()
            db.commit()
            logger.info(f"[VocalSeparation] 用户{user_id}每日配额已重置")

        # 检查是否需要重置每月配额
        if quota.last_monthly_reset:
            days_since_monthly_reset = (datetime.now() - quota.last_monthly_reset).days
            if days_since_monthly_reset >= 30:
                quota.monthly_used = 0
                quota.last_monthly_reset = datetime.now()
                db.commit()
                logger.info(f"[VocalSeparation] 用户{user_id}每月配额已重置")

        # 检查每日限额
        if quota.daily_used >= quota.daily_limit:
            return False, f"已达每日限额({quota.daily_limit}次)", {
                'daily_limit': quota.daily_limit,
                'daily_used': quota.daily_used,
                'monthly_limit': quota.monthly_limit,
                'monthly_used': quota.monthly_used,
                'is_unlimited': False
            }

        # 检查每月限额
        if quota.monthly_used >= quota.monthly_limit:
            return False, f"已达每月限额({quota.monthly_limit}次)", {
                'daily_limit': quota.daily_limit,
                'daily_used': quota.daily_used,
                'monthly_limit': quota.monthly_limit,
                'monthly_used': quota.monthly_used,
                'is_unlimited': False
            }

        return True, "配额充足", {
            'daily_limit': quota.daily_limit,
            'daily_used': quota.daily_used,
            'daily_remaining': quota.daily_limit - quota.daily_used,
            'monthly_limit': quota.monthly_limit,
            'monthly_used': quota.monthly_used,
            'monthly_remaining': quota.monthly_limit - quota.monthly_used,
            'is_unlimited': False
        }

    def increment_user_quota(self, user_id: int, db: Session):
        """增加用户配额使用计数"""
        quota = db.query(UserVocalSeparationQuota).filter(
            UserVocalSeparationQuota.user_id == user_id
        ).first()

        if quota and quota.is_unlimited == 0:
            quota.daily_used += 1
            quota.monthly_used += 1
            db.commit()
            logger.info(f"[VocalSeparation] 用户{user_id}配额已使用: 日{quota.daily_used}/{quota.daily_limit}, 月{quota.monthly_used}/{quota.monthly_limit}")

    def validate_audio_file(self, file_path: str) -> Tuple[bool, str]:
        """
        验证音频文件

        Returns:
            (是否有效, 错误消息)
        """
        path = Path(file_path)

        # 检查文件是否存在
        if not path.exists():
            return False, "文件不存在"

        # 检查文件格式
        if path.suffix.lower() not in self.SUPPORTED_FORMATS:
            return False, f"不支持的文件格式: {path.suffix}，支持格式: {', '.join(self.SUPPORTED_FORMATS)}"

        # 检查文件大小
        file_size = path.stat().st_size
        if file_size > self.MAX_FILE_SIZE:
            size_mb = file_size / (1024 * 1024)
            max_mb = self.MAX_FILE_SIZE / (1024 * 1024)
            return False, f"文件过大: {size_mb:.1f}MB，最大限制: {max_mb:.0f}MB"

        if file_size == 0:
            return False, "文件为空"

        return True, ""

    def create_task(
        self,
        user_id: int,
        task_name: str,
        input_file_path: str,
        separation_mode: str,
        db: Session
    ) -> Optional[VocalSeparationTask]:
        """
        创建人声分离任务

        Returns:
            任务对象，失败返回None
        """
        # 验证文件
        is_valid, error_msg = self.validate_audio_file(input_file_path)
        if not is_valid:
            logger.error(f"[VocalSeparation] 文件验证失败: {error_msg}")
            return None

        # 获取文件信息
        file_path = Path(input_file_path)
        file_size = file_path.stat().st_size

        # 获取音频时长
        from vocal_separation_core import DemucsSeparator
        separator = DemucsSeparator()
        duration = separator.get_audio_duration(str(file_path))

        # 创建任务记录
        task = VocalSeparationTask(
            user_id=user_id,
            task_name=task_name,
            input_file_path=str(file_path),
            input_file_size=file_size,
            input_duration=duration,
            separation_mode=separation_mode,
            status='new',
            progress=0
        )

        db.add(task)
        db.commit()
        db.refresh(task)

        logger.info(f"[VocalSeparation] 任务创建成功: {task.task_uuid}, 用户: {user_id}")
        return task

    def get_task_output_dir(self, task: VocalSeparationTask) -> Path:
        """获取任务输出目录"""
        output_dir = self.base_output_dir / str(task.user_id) / task.task_uuid
        output_dir.mkdir(parents=True, exist_ok=True)
        return output_dir

    def update_task_status(
        self,
        task_uuid: str,
        status: str,
        db: Session,
        progress: Optional[int] = None,
        error_reason: Optional[str] = None,
        **output_paths
    ):
        """
        更新任务状态

        Args:
            task_uuid: 任务UUID
            status: 新状态
            db: 数据库会话
            progress: 进度(0-100)
            error_reason: 错误原因
            **output_paths: 输出文件路径（vocals_path, accompaniment_path等）
        """
        task = db.query(VocalSeparationTask).filter(
            VocalSeparationTask.task_uuid == task_uuid
        ).first()

        if not task:
            logger.error(f"[VocalSeparation] 任务不存在: {task_uuid}")
            return

        task.status = status

        if progress is not None:
            task.progress = progress

        if error_reason:
            task.error_reason = error_reason

        if status == 'processing' and not task.started_time:
            task.started_time = datetime.now()

        if status in ['completed', 'failed']:
            task.completed_time = datetime.now()

        # 更新输出文件路径
        if 'vocals_path' in output_paths:
            task.output_vocals_path = output_paths['vocals_path']
        if 'accompaniment_path' in output_paths:
            task.output_accompaniment_path = output_paths['accompaniment_path']
        if 'drums_path' in output_paths:
            task.output_drums_path = output_paths['drums_path']
        if 'bass_path' in output_paths:
            task.output_bass_path = output_paths['bass_path']
        if 'other_path' in output_paths:
            task.output_other_path = output_paths['other_path']

        db.commit()
        logger.info(f"[VocalSeparation] 任务状态更新: {task_uuid} -> {status}")

    def cleanup_task_files(self, task: VocalSeparationTask, keep_output: bool = True):
        """
        清理任务文件

        Args:
            task: 任务对象
            keep_output: 是否保留输出文件
        """
        try:
            # 删除输入文件
            if task.input_file_path and os.path.exists(task.input_file_path):
                os.remove(task.input_file_path)
                logger.info(f"[VocalSeparation] 已删除输入文件: {task.input_file_path}")

            # 删除输出文件（如果需要）
            if not keep_output:
                output_dir = self.base_output_dir / str(task.user_id) / task.task_uuid
                if output_dir.exists():
                    shutil.rmtree(output_dir)
                    logger.info(f"[VocalSeparation] 已删除输出目录: {output_dir}")

        except Exception as e:
            logger.warning(f"[VocalSeparation] 清理文件失败: {e}")

    def set_admin_unlimited_quota(self, user_id: int, db: Session):
        """设置管理员无限配额"""
        quota = db.query(UserVocalSeparationQuota).filter(
            UserVocalSeparationQuota.user_id == user_id
        ).first()

        if not quota:
            quota = UserVocalSeparationQuota(user_id=user_id)
            db.add(quota)

        quota.is_unlimited = 1
        db.commit()
        logger.info(f"[VocalSeparation] 用户{user_id}已设置为无限配额")


# 全局服务实例
_service_instance = None

def get_vocal_separation_service() -> VocalSeparationService:
    """获取人声分离服务单例"""
    global _service_instance
    if _service_instance is None:
        _service_instance = VocalSeparationService()
    return _service_instance
