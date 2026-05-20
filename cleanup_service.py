#!/usr/bin/env python3
"""
统一清理服务模块
提供缓存清理和历史数据清理功能
支持管理员清理所有数据，普通用户只能清理自己的数据
"""

import os
import shutil
import tempfile
import glob as glob_module
from datetime import datetime
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
import redis

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

from config_manager import get_temp_dir, get_result_dir, get_data_dir


@dataclass
class CleanupStats:
    """清理统计信息"""
    files_removed: int = 0
    directories_removed: int = 0
    db_records_removed: int = 0
    redis_keys_removed: int = 0
    space_freed: int = 0  # 字节
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "files_removed": self.files_removed,
            "directories_removed": self.directories_removed,
            "db_records_removed": self.db_records_removed,
            "redis_keys_removed": self.redis_keys_removed,
            "space_freed": self.space_freed,
            "space_freed_formatted": self.format_size(self.space_freed),
            "errors": self.errors
        }

    @staticmethod
    def format_size(size_bytes: int) -> str:
        """格式化文件大小"""
        if size_bytes == 0:
            return "0 B"
        size_names = ["B", "KB", "MB", "GB", "TB"]
        i = 0
        while size_bytes >= 1024 and i < len(size_names) - 1:
            size_bytes /= 1024.0
            i += 1
        return f"{size_bytes:.2f} {size_names[i]}"


@dataclass
class CleanupPreview:
    """清理预览信息"""
    temp_files: int = 0
    temp_size: int = 0
    moviepy_files: int = 0
    moviepy_size: int = 0
    segment_files: int = 0
    segment_size: int = 0
    result_files: int = 0
    result_size: int = 0
    log_files: int = 0
    log_size: int = 0

    # 数据库记录数
    task_records: int = 0
    grouped_task_records: int = 0
    grouped_mix_records: int = 0
    mix_video_records: int = 0
    batch_records: int = 0
    kaipai_task_records: int = 0
    # 新增：分组管理相关
    group_records: int = 0
    grouped_digital_human_records: int = 0
    grouped_material_records: int = 0

    # Redis keys
    redis_task_keys: int = 0
    redis_captcha_keys: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cache": {
                "temp": {"files": self.temp_files, "size": self.temp_size, "size_formatted": CleanupStats.format_size(self.temp_size)},
                "moviepy": {"files": self.moviepy_files, "size": self.moviepy_size, "size_formatted": CleanupStats.format_size(self.moviepy_size)},
                "segments": {"files": self.segment_files, "size": self.segment_size, "size_formatted": CleanupStats.format_size(self.segment_size)},
                "redis": {"task_keys": self.redis_task_keys, "captcha_keys": self.redis_captcha_keys}
            },
            "history": {
                "result": {"files": self.result_files, "size": self.result_size, "size_formatted": CleanupStats.format_size(self.result_size)},
                "log": {"files": self.log_files, "size": self.log_size, "size_formatted": CleanupStats.format_size(self.log_size)},
                "database": {
                    "tasks": self.task_records,
                    "grouped_tasks": self.grouped_task_records,
                    "grouped_mix_videos": self.grouped_mix_records,
                    "mix_videos": self.mix_video_records,
                    "batch_processes": self.batch_records,
                    "kaipai_tasks": self.kaipai_task_records,
                    "groups": self.group_records,
                    "grouped_digital_humans": self.grouped_digital_human_records,
                    "grouped_materials": self.grouped_material_records
                }
            },
            "total_size": self.temp_size + self.moviepy_size + self.segment_size + self.result_size + self.log_size,
            "total_size_formatted": CleanupStats.format_size(
                self.temp_size + self.moviepy_size + self.segment_size + self.result_size + self.log_size
            )
        }


class CleanupService:
    """统一清理服务"""

    def __init__(self):
        self.temp_dir = get_temp_dir()
        self.result_dir = get_result_dir()
        self.data_dir = get_data_dir()
        self.log_dir = "./log"

        # Redis 连接
        self._redis_db0: Optional[redis.Redis] = None
        self._redis_db1: Optional[redis.Redis] = None

    def _get_redis_db0(self) -> Optional[redis.Redis]:
        """获取 Redis db=0 连接（任务缓存、验证码）"""
        if self._redis_db0 is None:
            try:
                self._redis_db0 = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True)
                self._redis_db0.ping()
            except Exception as e:
                logger.warning(f"无法连接 Redis db=0: {e}")
                self._redis_db0 = None
        return self._redis_db0

    def _get_redis_db1(self) -> Optional[redis.Redis]:
        """获取 Redis db=1 连接（任务状态追踪）"""
        if self._redis_db1 is None:
            try:
                self._redis_db1 = redis.Redis(host='localhost', port=6379, db=1, decode_responses=True)
                self._redis_db1.ping()
            except Exception as e:
                logger.warning(f"无法连接 Redis db=1: {e}")
                self._redis_db1 = None
        return self._redis_db1

    def _get_directory_size(self, path: str) -> int:
        """获取目录大小（字节）"""
        total_size = 0
        try:
            if os.path.isfile(path):
                return os.path.getsize(path)
            for dirpath, dirnames, filenames in os.walk(path):
                for filename in filenames:
                    filepath = os.path.join(dirpath, filename)
                    if os.path.exists(filepath):
                        total_size += os.path.getsize(filepath)
        except Exception as e:
            logger.warning(f"计算目录大小失败 {path}: {e}")
        return total_size

    def _count_files(self, path: str) -> int:
        """统计目录中的文件数"""
        count = 0
        try:
            if os.path.isfile(path):
                return 1
            for dirpath, dirnames, filenames in os.walk(path):
                count += len(filenames)
        except Exception as e:
            logger.warning(f"统计文件数失败 {path}: {e}")
        return count

    def _remove_directory(self, path: str, stats: CleanupStats) -> bool:
        """安全删除目录"""
        try:
            if os.path.isfile(path):
                size = os.path.getsize(path)
                os.remove(path)
                stats.files_removed += 1
                stats.space_freed += size
                return True
            elif os.path.isdir(path):
                size = self._get_directory_size(path)
                file_count = self._count_files(path)
                shutil.rmtree(path)
                stats.files_removed += file_count
                stats.directories_removed += 1
                stats.space_freed += size
                return True
        except Exception as e:
            stats.errors.append(f"删除失败 {path}: {str(e)}")
            logger.error(f"删除失败 {path}: {e}")
        return False

    # ==================== 预览功能 ====================

    def preview_cleanup(self, user_id: Optional[int] = None, is_admin: bool = False) -> CleanupPreview:
        """
        预览要清理的数据量

        Args:
            user_id: 用户ID（普通用户只能查看自己的数据）
            is_admin: 是否为管理员

        Returns:
            CleanupPreview 对象
        """
        preview = CleanupPreview()

        # 1. 统计 temp 目录
        if os.path.exists(self.temp_dir):
            preview.temp_files = self._count_files(self.temp_dir)
            preview.temp_size = self._get_directory_size(self.temp_dir)

        # 2. 统计 MoviePy 临时文件
        moviepy_patterns = ["*TEMP_MPY*.mp4", "*TEMP_MPY*.m4a", "*TEMP_MPY*.wav"]
        temp_locations = [tempfile.gettempdir(), "/tmp", self.temp_dir]
        for temp_loc in temp_locations:
            if os.path.exists(temp_loc):
                for pattern in moviepy_patterns:
                    for f in glob_module.glob(os.path.join(temp_loc, pattern)):
                        preview.moviepy_files += 1
                        preview.moviepy_size += os.path.getsize(f) if os.path.exists(f) else 0

        # 3. 统计 segments 文件
        segments_base = os.path.join(self.data_dir, "grouped_mix")
        if os.path.exists(segments_base):
            for task_dir in os.listdir(segments_base):
                segments_dir = os.path.join(segments_base, task_dir, "segments")
                if os.path.exists(segments_dir):
                    preview.segment_files += self._count_files(segments_dir)
                    preview.segment_size += self._get_directory_size(segments_dir)

        # 4. 统计 result 目录
        if os.path.exists(self.result_dir):
            preview.result_files = self._count_files(self.result_dir)
            preview.result_size = self._get_directory_size(self.result_dir)

        # 5. 统计 log 目录
        if os.path.exists(self.log_dir):
            preview.log_files = self._count_files(self.log_dir)
            preview.log_size = self._get_directory_size(self.log_dir)

        # 6. 统计数据库记录
        try:
            from database import (SessionLocal, Task, GroupedTask, GroupedMixVideo, MixVideo,
                                  BatchProcess, GroupedMixKaipaiTask, Group, GroupedDigitalHuman, GroupedMaterial)
            db = SessionLocal()
            try:
                if is_admin:
                    preview.task_records = db.query(Task).count()
                    preview.grouped_task_records = db.query(GroupedTask).count()
                    preview.grouped_mix_records = db.query(GroupedMixVideo).count()
                    preview.mix_video_records = db.query(MixVideo).count()
                    preview.batch_records = db.query(BatchProcess).count()
                    preview.kaipai_task_records = db.query(GroupedMixKaipaiTask).count()
                    # 新增：分组管理相关
                    preview.group_records = db.query(Group).count()
                    preview.grouped_digital_human_records = db.query(GroupedDigitalHuman).count()
                    preview.grouped_material_records = db.query(GroupedMaterial).count()
                elif user_id:
                    preview.task_records = db.query(Task).filter(Task.user_id == user_id).count()
                    preview.grouped_task_records = db.query(GroupedTask).filter(GroupedTask.user_id == user_id).count()
                    preview.grouped_mix_records = db.query(GroupedMixVideo).filter(GroupedMixVideo.user_id == user_id).count()
                    preview.mix_video_records = db.query(MixVideo).filter(MixVideo.user_id == user_id).count()
                    preview.batch_records = db.query(BatchProcess).filter(BatchProcess.user_id == user_id).count()
                    # 新增：分组管理相关（按用户过滤）
                    preview.group_records = db.query(Group).filter(Group.user_id == user_id).count()
                    preview.grouped_digital_human_records = db.query(GroupedDigitalHuman).filter(GroupedDigitalHuman.user_id == user_id).count()
                    preview.grouped_material_records = db.query(GroupedMaterial).filter(GroupedMaterial.user_id == user_id).count()
                    # kaipai_tasks 没有 user_id，跳过
            finally:
                db.close()
        except Exception as e:
            logger.error(f"统计数据库记录失败: {e}")

        # 7. 统计 Redis keys
        redis_db0 = self._get_redis_db0()
        redis_db1 = self._get_redis_db1()

        if redis_db0:
            try:
                preview.redis_captcha_keys = len(redis_db0.keys("captcha:*"))
                preview.redis_task_keys += len(redis_db0.keys("task:*"))
            except Exception as e:
                logger.warning(f"统计 Redis db0 keys 失败: {e}")

        if redis_db1:
            try:
                preview.redis_task_keys += len(redis_db1.keys("grouped_task_state:*"))
            except Exception as e:
                logger.warning(f"统计 Redis db1 keys 失败: {e}")

        return preview

    # ==================== 缓存清理 ====================

    def cleanup_temp_directory(self, stats: CleanupStats) -> None:
        """清理 temp 目录"""
        if not os.path.exists(self.temp_dir):
            return

        logger.info(f"开始清理 temp 目录: {self.temp_dir}")

        for item in os.listdir(self.temp_dir):
            item_path = os.path.join(self.temp_dir, item)
            self._remove_directory(item_path, stats)

        logger.info(f"temp 目录清理完成")

    def cleanup_moviepy_temp(self, stats: CleanupStats) -> None:
        """清理 MoviePy 临时文件"""
        logger.info("开始清理 MoviePy 临时文件")

        moviepy_patterns = ["*TEMP_MPY*.mp4", "*TEMP_MPY*.m4a", "*TEMP_MPY*.wav"]
        temp_locations = [tempfile.gettempdir(), "/tmp", self.temp_dir]

        for temp_loc in temp_locations:
            if not os.path.exists(temp_loc):
                continue
            for pattern in moviepy_patterns:
                for f in glob_module.glob(os.path.join(temp_loc, pattern)):
                    self._remove_directory(f, stats)

        logger.info("MoviePy 临时文件清理完成")

    def cleanup_segments(self, stats: CleanupStats) -> None:
        """清理视频片段缓存"""
        segments_base = os.path.join(self.data_dir, "grouped_mix")
        if not os.path.exists(segments_base):
            return

        logger.info(f"开始清理 segments 目录: {segments_base}")

        for task_dir in os.listdir(segments_base):
            segments_dir = os.path.join(segments_base, task_dir, "segments")
            if os.path.exists(segments_dir):
                self._remove_directory(segments_dir, stats)

        logger.info("segments 目录清理完成")

    def cleanup_redis_cache(self, stats: CleanupStats) -> None:
        """清理 Redis 缓存"""
        logger.info("开始清理 Redis 缓存")

        # 清理 db=0（任务缓存、验证码）
        redis_db0 = self._get_redis_db0()
        if redis_db0:
            try:
                # 清理验证码
                captcha_keys = redis_db0.keys("captcha:*")
                if captcha_keys:
                    redis_db0.delete(*captcha_keys)
                    stats.redis_keys_removed += len(captcha_keys)

                # 清理任务缓存
                task_keys = redis_db0.keys("task:*")
                if task_keys:
                    redis_db0.delete(*task_keys)
                    stats.redis_keys_removed += len(task_keys)

                # 清理锁
                lock_keys = redis_db0.keys("*_lock")
                if lock_keys:
                    redis_db0.delete(*lock_keys)
                    stats.redis_keys_removed += len(lock_keys)

            except Exception as e:
                stats.errors.append(f"清理 Redis db0 失败: {str(e)}")
                logger.error(f"清理 Redis db0 失败: {e}")

        # 清理 db=1（任务状态追踪）
        redis_db1 = self._get_redis_db1()
        if redis_db1:
            try:
                state_keys = redis_db1.keys("grouped_task_state:*")
                if state_keys:
                    redis_db1.delete(*state_keys)
                    stats.redis_keys_removed += len(state_keys)
            except Exception as e:
                stats.errors.append(f"清理 Redis db1 失败: {str(e)}")
                logger.error(f"清理 Redis db1 失败: {e}")

        logger.info(f"Redis 缓存清理完成，删除 {stats.redis_keys_removed} 个键")

    def cleanup_all_cache(self) -> CleanupStats:
        """清理所有缓存"""
        stats = CleanupStats()

        self.cleanup_temp_directory(stats)
        self.cleanup_moviepy_temp(stats)
        self.cleanup_segments(stats)
        self.cleanup_redis_cache(stats)

        logger.info(f"缓存清理完成: {stats.to_dict()}")
        return stats

    # ==================== 历史数据清理 ====================

    def cleanup_result_directory(self, stats: CleanupStats, user_id: Optional[int] = None,
                                   is_admin: bool = False, protect_running: bool = True) -> None:
        """
        清理 result 目录

        Args:
            stats: 清理统计对象
            user_id: 用户ID（普通用户只能清理自己的数据）
            is_admin: 是否为管理员
            protect_running: 是否保护运行中的任务（默认True）
        """
        if not os.path.exists(self.result_dir):
            return

        logger.info(f"开始清理 result 目录: {self.result_dir} (protect_running={protect_running})")

        # 需要保护的状态
        protected_statuses = ['pending', 'processing', 'running', 'queued'] if protect_running else []

        if is_admin:
            # 管理员清理所有（但保护运行中的任务）
            try:
                from database import SessionLocal, Task, GroupedTask, GroupedMixVideo
                db = SessionLocal()
                try:
                    # 获取运行中的任务 UUID
                    protected_uuids = set()
                    if protect_running:
                        for task in db.query(Task).filter(Task.status.in_(protected_statuses)).all():
                            protected_uuids.add(task.task_uuid)
                        for task in db.query(GroupedTask).filter(GroupedTask.status.in_(protected_statuses)).all():
                            protected_uuids.add(task.grouped_task_uuid)
                        for mix in db.query(GroupedMixVideo).filter(GroupedMixVideo.status.in_(protected_statuses)).all():
                            protected_uuids.add(mix.grouped_mix_uuid)

                    # 删除非保护的目录
                    for item in os.listdir(self.result_dir):
                        if item not in protected_uuids:
                            item_path = os.path.join(self.result_dir, item)
                            self._remove_directory(item_path, stats)
                finally:
                    db.close()
            except Exception as e:
                stats.errors.append(f"清理 result 目录失败: {str(e)}")
                logger.error(f"清理 result 目录失败: {e}")
        elif user_id:
            # 普通用户只清理自己的任务文件（排除运行中的）
            try:
                from database import SessionLocal, Task, GroupedTask, GroupedMixVideo
                db = SessionLocal()
                try:
                    # 获取用户的任务 UUID（排除运行中的）
                    user_task_uuids = set()

                    task_query = db.query(Task).filter(Task.user_id == user_id)
                    if protect_running:
                        task_query = task_query.filter(~Task.status.in_(protected_statuses))
                    for task in task_query.all():
                        user_task_uuids.add(task.task_uuid)

                    gt_query = db.query(GroupedTask).filter(GroupedTask.user_id == user_id)
                    if protect_running:
                        gt_query = gt_query.filter(~GroupedTask.status.in_(protected_statuses))
                    for task in gt_query.all():
                        user_task_uuids.add(task.grouped_task_uuid)

                    gmv_query = db.query(GroupedMixVideo).filter(GroupedMixVideo.user_id == user_id)
                    if protect_running:
                        gmv_query = gmv_query.filter(~GroupedMixVideo.status.in_(protected_statuses))
                    for mix in gmv_query.all():
                        user_task_uuids.add(mix.grouped_mix_uuid)

                    # 删除对应目录
                    for item in os.listdir(self.result_dir):
                        if item in user_task_uuids:
                            item_path = os.path.join(self.result_dir, item)
                            self._remove_directory(item_path, stats)
                finally:
                    db.close()
            except Exception as e:
                stats.errors.append(f"查询用户任务失败: {str(e)}")
                logger.error(f"查询用户任务失败: {e}")

        logger.info("result 目录清理完成")

    def cleanup_log_directory(self, stats: CleanupStats) -> None:
        """清理 log 目录（仅管理员）"""
        if not os.path.exists(self.log_dir):
            return

        logger.info(f"开始清理 log 目录: {self.log_dir}")

        for item in os.listdir(self.log_dir):
            item_path = os.path.join(self.log_dir, item)
            self._remove_directory(item_path, stats)

        logger.info("log 目录清理完成")

    def cleanup_database_records(self, stats: CleanupStats, user_id: Optional[int] = None,
                                   is_admin: bool = False, protect_running: bool = True) -> None:
        """
        清理数据库记录

        Args:
            stats: 清理统计对象
            user_id: 用户ID（普通用户只能清理自己的数据）
            is_admin: 是否为管理员
            protect_running: 是否保护运行中的任务（默认True）
        """
        logger.info(f"开始清理数据库记录 (protect_running={protect_running})")

        # 需要保护的状态（运行中的任务）
        protected_statuses = ['pending', 'processing', 'running', 'queued'] if protect_running else []

        try:
            from database import (SessionLocal, Task, GroupedTask, GroupedMixVideo, MixVideo,
                                  BatchProcess, GroupedMixKaipaiTask, Group, GroupedDigitalHuman, GroupedMaterial)
            db = SessionLocal()
            try:
                if is_admin:
                    # 先获取要清理的 grouped_mix_uuid 列表（排除运行中的）
                    if protect_running:
                        deletable_mix_uuids = [m.grouped_mix_uuid for m in
                            db.query(GroupedMixVideo).filter(
                                ~GroupedMixVideo.status.in_(protected_statuses)
                            ).all()]
                    else:
                        deletable_mix_uuids = [m.grouped_mix_uuid for m in db.query(GroupedMixVideo).all()]

                    # 删除关联的 kaipai 任务
                    if deletable_mix_uuids:
                        count = db.query(GroupedMixKaipaiTask).filter(
                            GroupedMixKaipaiTask.grouped_mix_uuid.in_(deletable_mix_uuids)
                        ).delete(synchronize_session=False)
                        stats.db_records_removed += count

                    count = db.query(MixVideo).filter(
                        ~MixVideo.status.in_(protected_statuses) if protect_running else True
                    ).delete(synchronize_session=False)
                    stats.db_records_removed += count

                    count = db.query(GroupedMixVideo).filter(
                        ~GroupedMixVideo.status.in_(protected_statuses) if protect_running else True
                    ).delete(synchronize_session=False)
                    stats.db_records_removed += count

                    count = db.query(GroupedTask).filter(
                        ~GroupedTask.status.in_(protected_statuses) if protect_running else True
                    ).delete(synchronize_session=False)
                    stats.db_records_removed += count

                    count = db.query(Task).filter(
                        ~Task.status.in_(protected_statuses) if protect_running else True
                    ).delete(synchronize_session=False)
                    stats.db_records_removed += count

                    count = db.query(BatchProcess).filter(
                        ~BatchProcess.status.in_(protected_statuses) if protect_running else True
                    ).delete(synchronize_session=False)
                    stats.db_records_removed += count

                    # 新增：清理分组数字人
                    count = db.query(GroupedDigitalHuman).delete(synchronize_session=False)
                    stats.db_records_removed += count

                    # 新增：清理分组素材
                    count = db.query(GroupedMaterial).delete(synchronize_session=False)
                    stats.db_records_removed += count

                    # 新增：清理分组管理（最后删除，因为是父表）
                    count = db.query(Group).delete(synchronize_session=False)
                    stats.db_records_removed += count

                elif user_id:
                    # 普通用户只删除自己的记录（排除运行中的任务）
                    # 先获取用户的 grouped_mix_uuid 列表（排除运行中的）
                    mix_query = db.query(GroupedMixVideo).filter(GroupedMixVideo.user_id == user_id)
                    if protect_running:
                        mix_query = mix_query.filter(~GroupedMixVideo.status.in_(protected_statuses))
                    user_grouped_mix_uuids = [m.grouped_mix_uuid for m in mix_query.all()]

                    # 删除关联的 kaipai 任务
                    if user_grouped_mix_uuids:
                        count = db.query(GroupedMixKaipaiTask).filter(
                            GroupedMixKaipaiTask.grouped_mix_uuid.in_(user_grouped_mix_uuids)
                        ).delete(synchronize_session=False)
                        stats.db_records_removed += count

                    # 删除 MixVideo（排除运行中的）
                    mix_video_query = db.query(MixVideo).filter(MixVideo.user_id == user_id)
                    if protect_running:
                        mix_video_query = mix_video_query.filter(~MixVideo.status.in_(protected_statuses))
                    count = mix_video_query.delete(synchronize_session=False)
                    stats.db_records_removed += count

                    # 删除 GroupedMixVideo（排除运行中的）
                    gmv_query = db.query(GroupedMixVideo).filter(GroupedMixVideo.user_id == user_id)
                    if protect_running:
                        gmv_query = gmv_query.filter(~GroupedMixVideo.status.in_(protected_statuses))
                    count = gmv_query.delete(synchronize_session=False)
                    stats.db_records_removed += count

                    # 删除 GroupedTask（排除运行中的）
                    gt_query = db.query(GroupedTask).filter(GroupedTask.user_id == user_id)
                    if protect_running:
                        gt_query = gt_query.filter(~GroupedTask.status.in_(protected_statuses))
                    count = gt_query.delete(synchronize_session=False)
                    stats.db_records_removed += count

                    # 删除 Task（排除运行中的）
                    task_query = db.query(Task).filter(Task.user_id == user_id)
                    if protect_running:
                        task_query = task_query.filter(~Task.status.in_(protected_statuses))
                    count = task_query.delete(synchronize_session=False)
                    stats.db_records_removed += count

                    # 删除 BatchProcess（排除运行中的）
                    batch_query = db.query(BatchProcess).filter(BatchProcess.user_id == user_id)
                    if protect_running:
                        batch_query = batch_query.filter(~BatchProcess.status.in_(protected_statuses))
                    count = batch_query.delete(synchronize_session=False)
                    stats.db_records_removed += count

                    # 新增：清理分组数字人
                    count = db.query(GroupedDigitalHuman).filter(GroupedDigitalHuman.user_id == user_id).delete(synchronize_session=False)
                    stats.db_records_removed += count

                    # 新增：清理分组素材
                    count = db.query(GroupedMaterial).filter(GroupedMaterial.user_id == user_id).delete(synchronize_session=False)
                    stats.db_records_removed += count

                    # 新增：清理分组管理（最后删除，因为是父表）
                    count = db.query(Group).filter(Group.user_id == user_id).delete(synchronize_session=False)
                    stats.db_records_removed += count

                db.commit()
            except Exception as e:
                db.rollback()
                raise e
            finally:
                db.close()
        except Exception as e:
            stats.errors.append(f"清理数据库记录失败: {str(e)}")
            logger.error(f"清理数据库记录失败: {e}")

        logger.info(f"数据库记录清理完成，删除 {stats.db_records_removed} 条记录")

    def cleanup_all_history(self, user_id: Optional[int] = None, is_admin: bool = False,
                            protect_running: bool = True) -> CleanupStats:
        """
        清理所有历史数据

        Args:
            user_id: 用户ID（普通用户只能清理自己的数据）
            is_admin: 是否为管理员
            protect_running: 是否保护运行中的任务（默认True）

        Returns:
            清理统计对象
        """
        stats = CleanupStats()

        self.cleanup_result_directory(stats, user_id, is_admin, protect_running)

        if is_admin:
            self.cleanup_log_directory(stats)

        self.cleanup_database_records(stats, user_id, is_admin, protect_running)

        logger.info(f"历史数据清理完成: {stats.to_dict()}")
        return stats

    def cleanup_grouped_tasks_only(self, stats: CleanupStats, user_id: Optional[int] = None,
                                    is_admin: bool = False, protect_running: bool = True) -> int:
        """
        仅清理分组任务（数据库记录和视频文件）

        Args:
            stats: 清理统计对象
            user_id: 用户ID（普通用户只能清理自己的数据）
            is_admin: 是否为管理员
            protect_running: 是否保护运行中的任务

        Returns:
            清理的记录数
        """
        logger.info(f"开始清理分组任务 (user_id={user_id}, is_admin={is_admin}, protect_running={protect_running})")
        cleaned_count = 0
        protected_statuses = ['pending', 'processing', 'running', 'queued'] if protect_running else []

        try:
            from database import SessionLocal, GroupedTask
            db = SessionLocal()
            try:
                # 构建查询
                query = db.query(GroupedTask)
                if not is_admin and user_id:
                    query = query.filter(GroupedTask.user_id == user_id)
                if protect_running:
                    query = query.filter(~GroupedTask.status.in_(protected_statuses))

                tasks_to_delete = query.all()

                for task in tasks_to_delete:
                    try:
                        # 删除输出文件目录（修复：使用grouped_task_uuid构建路径）
                        output_dir = os.path.join("data", "grouped_tasks", task.grouped_task_uuid)
                        if os.path.exists(output_dir):
                            self._remove_directory(output_dir, stats)

                        # 删除数据库记录
                        db.delete(task)
                        cleaned_count += 1
                        stats.db_records_removed += 1

                    except Exception as e:
                        stats.errors.append(f"清理分组任务 {task.grouped_task_uuid} 失败: {str(e)}")
                        logger.error(f"清理分组任务 {task.grouped_task_uuid} 失败: {e}")

                db.commit()
                logger.info(f"分组任务清理完成，共清理 {cleaned_count} 条记录")

            except Exception as e:
                db.rollback()
                raise e
            finally:
                db.close()

        except Exception as e:
            stats.errors.append(f"清理分组任务失败: {str(e)}")
            logger.error(f"清理分组任务失败: {e}")

        return cleaned_count

    def cleanup_grouped_mix_only(self, stats: CleanupStats, user_id: Optional[int] = None,
                                  is_admin: bool = False, protect_running: bool = True) -> int:
        """
        仅清理分组混剪（数据库记录和视频文件）

        Args:
            stats: 清理统计对象
            user_id: 用户ID（普通用户只能清理自己的数据）
            is_admin: 是否为管理员
            protect_running: 是否保护运行中的任务

        Returns:
            清理的记录数
        """
        logger.info(f"开始清理分组混剪 (user_id={user_id}, is_admin={is_admin}, protect_running={protect_running})")
        cleaned_count = 0
        protected_statuses = ['pending', 'processing', 'running', 'queued'] if protect_running else []

        try:
            from database import SessionLocal, GroupedMixVideo, GroupedMixKaipaiTask
            db = SessionLocal()
            try:
                # 构建查询
                query = db.query(GroupedMixVideo)
                if not is_admin and user_id:
                    query = query.filter(GroupedMixVideo.user_id == user_id)
                if protect_running:
                    query = query.filter(~GroupedMixVideo.status.in_(protected_statuses))

                mixes_to_delete = query.all()

                for mix in mixes_to_delete:
                    try:
                        # 删除输出文件目录（修复：使用grouped_mix_uuid构建路径）
                        output_dir = os.path.join("result", "grouped_mix", mix.grouped_mix_uuid)
                        if os.path.exists(output_dir):
                            self._remove_directory(output_dir, stats)

                        # 删除关联的开拍任务
                        db.query(GroupedMixKaipaiTask).filter(
                            GroupedMixKaipaiTask.grouped_mix_uuid == mix.grouped_mix_uuid
                        ).delete(synchronize_session=False)

                        # 删除数据库记录
                        db.delete(mix)
                        cleaned_count += 1
                        stats.db_records_removed += 1

                    except Exception as e:
                        stats.errors.append(f"清理分组混剪 {mix.grouped_mix_uuid} 失败: {str(e)}")
                        logger.error(f"清理分组混剪 {mix.grouped_mix_uuid} 失败: {e}")

                db.commit()
                logger.info(f"分组混剪清理完成，共清理 {cleaned_count} 条记录")

            except Exception as e:
                db.rollback()
                raise e
            finally:
                db.close()

        except Exception as e:
            stats.errors.append(f"清理分组混剪失败: {str(e)}")
            logger.error(f"清理分组混剪失败: {e}")

        return cleaned_count

    def cleanup_batch_processes_only(self, stats: CleanupStats, user_id: Optional[int] = None,
                                      is_admin: bool = False, protect_running: bool = True) -> int:
        """
        仅清理批处理任务（数据库记录和关联文件）

        Args:
            stats: 清理统计对象
            user_id: 用户ID（普通用户只能清理自己的数据）
            is_admin: 是否为管理员
            protect_running: 是否保护运行中的任务

        Returns:
            清理的记录数
        """
        logger.info(f"开始清理批处理任务 (user_id={user_id}, is_admin={is_admin}, protect_running={protect_running})")
        cleaned_count = 0
        protected_statuses = ['pending', 'processing', 'running', 'queued'] if protect_running else []

        try:
            from database import SessionLocal, BatchProcess
            db = SessionLocal()
            try:
                # 构建查询
                query = db.query(BatchProcess)
                if not is_admin and user_id:
                    query = query.filter(BatchProcess.user_id == user_id)
                if protect_running:
                    query = query.filter(~BatchProcess.status.in_(protected_statuses))

                batches_to_delete = query.all()

                for batch in batches_to_delete:
                    try:
                        # 删除关联的结果目录（如果存在）
                        result_dir = os.path.join(self.result_dir, batch.batch_id)
                        if os.path.exists(result_dir):
                            self._remove_directory(result_dir, stats)

                        # 删除数据库记录
                        db.delete(batch)
                        cleaned_count += 1
                        stats.db_records_removed += 1

                    except Exception as e:
                        stats.errors.append(f"清理批处理任务 {batch.batch_id} 失败: {str(e)}")
                        logger.error(f"清理批处理任务 {batch.batch_id} 失败: {e}")

                db.commit()
                logger.info(f"批处理任务清理完成，共清理 {cleaned_count} 条记录")

            except Exception as e:
                db.rollback()
                raise e
            finally:
                db.close()

        except Exception as e:
            stats.errors.append(f"清理批处理任务失败: {str(e)}")
            logger.error(f"清理批处理任务失败: {e}")

        return cleaned_count

    def cleanup_group_management_only(self, stats: CleanupStats, user_id: Optional[int] = None,
                                       is_admin: bool = False, protect_running: bool = True) -> int:
        """
        仅清理分组管理（Group、GroupedDigitalHuman、GroupedMaterial）

        Args:
            stats: 清理统计对象
            user_id: 用户ID（普通用户只能清理自己的数据）
            is_admin: 是否为管理员
            protect_running: 是否保护运行中的任务（保护有关联任务的分组）

        Returns:
            清理的记录数
        """
        logger.info(f"开始清理分组管理 (user_id={user_id}, is_admin={is_admin}, protect_running={protect_running})")
        cleaned_count = 0

        try:
            from database import SessionLocal, Group, GroupedDigitalHuman, GroupedMaterial, GroupedTask, GroupedMixVideo
            db = SessionLocal()
            try:
                # 获取需要保护的分组UUID（有运行中任务的分组）
                protected_group_uuids = set()
                if protect_running:
                    protected_statuses = ['pending', 'processing', 'running', 'queued']

                    # 获取运行中任务关联的分组
                    running_grouped_tasks = db.query(GroupedTask).filter(
                        GroupedTask.status.in_(protected_statuses)
                    ).all()
                    for task in running_grouped_tasks:
                        protected_group_uuids.add(task.group_uuid)

                    running_grouped_mixes = db.query(GroupedMixVideo).filter(
                        GroupedMixVideo.status.in_(protected_statuses)
                    ).all()
                    for mix in running_grouped_mixes:
                        protected_group_uuids.add(mix.group_uuid)

                # 构建分组查询
                query = db.query(Group)
                if not is_admin and user_id:
                    query = query.filter(Group.user_id == user_id)

                groups_to_delete = query.all()

                for group in groups_to_delete:
                    try:
                        # 保护有运行中任务的分组
                        if protect_running and group.group_uuid in protected_group_uuids:
                            logger.debug(f"分组 {group.group_uuid} 有运行中任务，跳过清理")
                            continue

                        # 删除关联的分组数字人
                        deleted_dh = db.query(GroupedDigitalHuman).filter(
                            GroupedDigitalHuman.group_uuid == group.group_uuid
                        ).delete(synchronize_session=False)
                        stats.db_records_removed += deleted_dh

                        # 删除关联的分组素材
                        deleted_mat = db.query(GroupedMaterial).filter(
                            GroupedMaterial.group_uuid == group.group_uuid
                        ).delete(synchronize_session=False)
                        stats.db_records_removed += deleted_mat

                        # 删除分组记录
                        db.delete(group)
                        cleaned_count += 1
                        stats.db_records_removed += 1

                        logger.debug(f"已清理分组 {group.group_uuid} (数字人: {deleted_dh}, 素材: {deleted_mat})")

                    except Exception as e:
                        stats.errors.append(f"清理分组 {group.group_uuid} 失败: {str(e)}")
                        logger.error(f"清理分组 {group.group_uuid} 失败: {e}")

                db.commit()
                logger.info(f"分组管理清理完成，共清理 {cleaned_count} 个分组")

            except Exception as e:
                db.rollback()
                raise e
            finally:
                db.close()

        except Exception as e:
            stats.errors.append(f"清理分组管理失败: {str(e)}")
            logger.error(f"清理分组管理失败: {e}")

        return cleaned_count

    def get_user_video_files_stats(self, user_id: int) -> Dict[str, Any]:
        """
        获取用户生成的视频文件统计

        Args:
            user_id: 用户ID

        Returns:
            视频文件统计信息
        """
        stats = {
            "total_files": 0,
            "total_size": 0,
            "total_size_formatted": "0 B",
            "cleanable_files": 0,  # 可清理的文件数（非运行中任务）
            "cleanable_size": 0,
            "cleanable_size_formatted": "0 B",
            "running_files": 0,  # 运行中任务的文件数（受保护）
            "running_size": 0,
            "running_size_formatted": "0 B",
            "by_type": {
                "grouped_mix": {"count": 0, "size": 0},
                "grouped_task": {"count": 0, "size": 0},
                "task": {"count": 0, "size": 0}
            }
        }

        protected_statuses = ['pending', 'processing', 'running', 'queued']

        try:
            from database import SessionLocal, Task, GroupedTask, GroupedMixVideo
            db = SessionLocal()
            try:
                # 获取用户的 GroupedMixVideo 文件
                for mix in db.query(GroupedMixVideo).filter(GroupedMixVideo.user_id == user_id).all():
                    output_dir = os.path.join("result", "grouped_mix", mix.grouped_mix_uuid)
                    if os.path.exists(output_dir):
                        file_size = self._get_directory_size(output_dir)
                        stats["total_files"] += 1
                        stats["total_size"] += file_size
                        stats["by_type"]["grouped_mix"]["count"] += 1
                        stats["by_type"]["grouped_mix"]["size"] += file_size

                        if mix.status in protected_statuses:
                            stats["running_files"] += 1
                            stats["running_size"] += file_size
                        else:
                            stats["cleanable_files"] += 1
                            stats["cleanable_size"] += file_size

                # 获取用户的 GroupedTask 文件
                for task in db.query(GroupedTask).filter(GroupedTask.user_id == user_id).all():
                    output_dir = os.path.join("data", "grouped_tasks", task.grouped_task_uuid)
                    if os.path.exists(output_dir):
                        file_size = self._get_directory_size(output_dir)
                        stats["total_files"] += 1
                        stats["total_size"] += file_size
                        stats["by_type"]["grouped_task"]["count"] += 1
                        stats["by_type"]["grouped_task"]["size"] += file_size

                        if task.status in protected_statuses:
                            stats["running_files"] += 1
                            stats["running_size"] += file_size
                        else:
                            stats["cleanable_files"] += 1
                            stats["cleanable_size"] += file_size

                # 获取用户的 Task 文件
                for task in db.query(Task).filter(Task.user_id == user_id).all():
                    if task.result_file_path and os.path.exists(task.result_file_path):
                        file_size = self._get_directory_size(task.result_file_path)
                        stats["total_files"] += 1
                        stats["total_size"] += file_size
                        stats["by_type"]["task"]["count"] += 1
                        stats["by_type"]["task"]["size"] += file_size

                        if task.status in protected_statuses:
                            stats["running_files"] += 1
                            stats["running_size"] += file_size
                        else:
                            stats["cleanable_files"] += 1
                            stats["cleanable_size"] += file_size

            finally:
                db.close()

            # 格式化大小
            stats["total_size_formatted"] = CleanupStats.format_size(stats["total_size"])
            stats["cleanable_size_formatted"] = CleanupStats.format_size(stats["cleanable_size"])
            stats["running_size_formatted"] = CleanupStats.format_size(stats["running_size"])

            for key in stats["by_type"]:
                stats["by_type"][key]["size_formatted"] = CleanupStats.format_size(stats["by_type"][key]["size"])

        except Exception as e:
            logger.error(f"获取用户视频文件统计失败: {e}")
            stats["error"] = str(e)

        return stats

    def get_running_tasks_count(self, user_id: Optional[int] = None) -> Dict[str, int]:
        """
        获取运行中的任务数量

        Args:
            user_id: 用户ID（如果为None则返回所有运行中任务）

        Returns:
            运行中任务数量统计
        """
        counts = {
            "tasks": 0,
            "grouped_tasks": 0,
            "grouped_mix_videos": 0,
            "mix_videos": 0,
            "batch_processes": 0,
            "total": 0
        }

        protected_statuses = ['pending', 'processing', 'running', 'queued']

        try:
            from database import SessionLocal, Task, GroupedTask, GroupedMixVideo, MixVideo, BatchProcess
            db = SessionLocal()
            try:
                if user_id:
                    counts["tasks"] = db.query(Task).filter(
                        Task.user_id == user_id,
                        Task.status.in_(protected_statuses)
                    ).count()
                    counts["grouped_tasks"] = db.query(GroupedTask).filter(
                        GroupedTask.user_id == user_id,
                        GroupedTask.status.in_(protected_statuses)
                    ).count()
                    counts["grouped_mix_videos"] = db.query(GroupedMixVideo).filter(
                        GroupedMixVideo.user_id == user_id,
                        GroupedMixVideo.status.in_(protected_statuses)
                    ).count()
                    counts["mix_videos"] = db.query(MixVideo).filter(
                        MixVideo.user_id == user_id,
                        MixVideo.status.in_(protected_statuses)
                    ).count()
                    counts["batch_processes"] = db.query(BatchProcess).filter(
                        BatchProcess.user_id == user_id,
                        BatchProcess.status.in_(protected_statuses)
                    ).count()
                else:
                    counts["tasks"] = db.query(Task).filter(Task.status.in_(protected_statuses)).count()
                    counts["grouped_tasks"] = db.query(GroupedTask).filter(GroupedTask.status.in_(protected_statuses)).count()
                    counts["grouped_mix_videos"] = db.query(GroupedMixVideo).filter(GroupedMixVideo.status.in_(protected_statuses)).count()
                    counts["mix_videos"] = db.query(MixVideo).filter(MixVideo.status.in_(protected_statuses)).count()
                    counts["batch_processes"] = db.query(BatchProcess).filter(BatchProcess.status.in_(protected_statuses)).count()

                counts["total"] = sum([counts["tasks"], counts["grouped_tasks"],
                                      counts["grouped_mix_videos"], counts["mix_videos"],
                                      counts["batch_processes"]])
            finally:
                db.close()
        except Exception as e:
            logger.error(f"获取运行中任务数量失败: {e}")

        return counts

    def cleanup_all(self, user_id: Optional[int] = None, is_admin: bool = False) -> Dict[str, CleanupStats]:
        """清理所有（缓存 + 历史数据）"""
        logger.info(f"开始全面清理，user_id={user_id}, is_admin={is_admin}")

        cache_stats = self.cleanup_all_cache()
        history_stats = self.cleanup_all_history(user_id, is_admin)

        return {
            "cache": cache_stats,
            "history": history_stats
        }

    # ==================== 定时清理功能 ====================

    def cleanup_expired_grouped_tasks(self, stats: CleanupStats, hours: int = 24) -> int:
        """
        清理超过指定时间的分组任务

        Args:
            stats: 清理统计对象
            hours: 过期时间（小时），默认24小时

        Returns:
            清理的记录数
        """
        from datetime import timedelta

        logger.info(f"开始清理超过 {hours} 小时的分组任务...")
        cleaned_count = 0

        try:
            from database import SessionLocal, GroupedTask, Task
            db = SessionLocal()
            try:
                cutoff_time = datetime.now() - timedelta(hours=hours)

                # 查找过期且已完成/失败的分组任务
                expired_tasks = db.query(GroupedTask).filter(
                    GroupedTask.updated_time < cutoff_time,
                    GroupedTask.status.in_(['completed', 'failed'])
                ).all()

                for task in expired_tasks:
                    try:
                        # 删除关联的输出文件目录（修复：使用grouped_task_uuid构建路径）
                        output_dir = os.path.join("data", "grouped_tasks", task.grouped_task_uuid)
                        if os.path.exists(output_dir):
                            self._remove_directory(output_dir, stats)

                        # 删除关联的 Task 记录
                        related_tasks = db.query(Task).filter(
                            Task.task_uuid.in_([task.grouped_task_uuid])
                        ).all()
                        for rt in related_tasks:
                            if rt.result_file_path and os.path.exists(rt.result_file_path):
                                self._remove_directory(rt.result_file_path, stats)
                            db.delete(rt)
                            cleaned_count += 1

                        # 删除分组任务记录
                        db.delete(task)
                        cleaned_count += 1
                        stats.db_records_removed += 1

                        logger.debug(f"已清理分组任务: {task.grouped_task_uuid}")

                    except Exception as e:
                        stats.errors.append(f"清理分组任务 {task.grouped_task_uuid} 失败: {str(e)}")
                        logger.error(f"清理分组任务 {task.grouped_task_uuid} 失败: {e}")

                db.commit()
                logger.info(f"分组任务清理完成，共清理 {cleaned_count} 条记录")

            except Exception as e:
                db.rollback()
                raise e
            finally:
                db.close()

        except Exception as e:
            stats.errors.append(f"清理分组任务失败: {str(e)}")
            logger.error(f"清理分组任务失败: {e}")

        return cleaned_count

    def cleanup_expired_grouped_mix_videos(self, stats: CleanupStats, hours: int = 24) -> int:
        """
        清理超过指定时间的分组混剪

        Args:
            stats: 清理统计对象
            hours: 过期时间（小时），默认24小时

        Returns:
            清理的记录数
        """
        from datetime import timedelta

        logger.info(f"开始清理超过 {hours} 小时的分组混剪...")
        cleaned_count = 0

        try:
            from database import SessionLocal, GroupedMixVideo, GroupedMixKaipaiTask
            db = SessionLocal()
            try:
                cutoff_time = datetime.now() - timedelta(hours=hours)

                # 查找过期且已完成/失败的分组混剪
                expired_mixes = db.query(GroupedMixVideo).filter(
                    GroupedMixVideo.updated_time < cutoff_time,
                    GroupedMixVideo.status.in_(['completed', 'failed'])
                ).all()

                for mix in expired_mixes:
                    try:
                        # 删除输出文件目录（修复：使用grouped_mix_uuid构建路径）
                        output_dir = os.path.join("result", "grouped_mix", mix.grouped_mix_uuid)
                        if os.path.exists(output_dir):
                            self._remove_directory(output_dir, stats)

                        # 删除关联的开拍任务
                        db.query(GroupedMixKaipaiTask).filter(
                            GroupedMixKaipaiTask.grouped_mix_uuid == mix.grouped_mix_uuid
                        ).delete(synchronize_session=False)

                        # 删除分组混剪记录
                        db.delete(mix)
                        cleaned_count += 1
                        stats.db_records_removed += 1

                        logger.debug(f"已清理分组混剪: {mix.grouped_mix_uuid}")

                    except Exception as e:
                        stats.errors.append(f"清理分组混剪 {mix.grouped_mix_uuid} 失败: {str(e)}")
                        logger.error(f"清理分组混剪 {mix.grouped_mix_uuid} 失败: {e}")

                db.commit()
                logger.info(f"分组混剪清理完成，共清理 {cleaned_count} 条记录")

            except Exception as e:
                db.rollback()
                raise e
            finally:
                db.close()

        except Exception as e:
            stats.errors.append(f"清理分组混剪失败: {str(e)}")
            logger.error(f"清理分组混剪失败: {e}")

        return cleaned_count

    def cleanup_expired_tasks(self, stats: CleanupStats, hours: int = 24) -> int:
        """
        清理超过指定时间的普通任务

        Args:
            stats: 清理统计对象
            hours: 过期时间（小时），默认24小时

        Returns:
            清理的记录数
        """
        from datetime import timedelta

        logger.info(f"开始清理超过 {hours} 小时的普通任务...")
        cleaned_count = 0

        try:
            from database import SessionLocal, Task
            db = SessionLocal()
            try:
                cutoff_time = datetime.now() - timedelta(hours=hours)

                # 查找过期且已完成/失败的任务
                expired_tasks = db.query(Task).filter(
                    Task.updated_time < cutoff_time,
                    Task.status.in_(['completed', 'failed'])
                ).all()

                for task in expired_tasks:
                    try:
                        # 删除结果文件
                        if task.result_file_path and os.path.exists(task.result_file_path):
                            self._remove_directory(task.result_file_path, stats)

                        # 删除任务记录
                        db.delete(task)
                        cleaned_count += 1
                        stats.db_records_removed += 1

                        logger.debug(f"已清理任务: {task.task_uuid}")

                    except Exception as e:
                        stats.errors.append(f"清理任务 {task.task_uuid} 失败: {str(e)}")
                        logger.error(f"清理任务 {task.task_uuid} 失败: {e}")

                db.commit()
                logger.info(f"普通任务清理完成，共清理 {cleaned_count} 条记录")

            except Exception as e:
                db.rollback()
                raise e
            finally:
                db.close()

        except Exception as e:
            stats.errors.append(f"清理普通任务失败: {str(e)}")
            logger.error(f"清理普通任务失败: {e}")

        return cleaned_count

    def scheduled_cleanup(self, hours: int = 24) -> Dict[str, Any]:
        """
        定时清理入口方法
        清理超过指定时间的已完成/失败任务及相关文件

        Args:
            hours: 过期时间（小时），默认24小时

        Returns:
            清理结果统计
        """
        logger.info(f"========== 开始定时清理（过期时间: {hours}小时）==========")
        start_time = datetime.now()

        stats = CleanupStats()
        results = {
            "start_time": start_time.isoformat(),
            "hours_threshold": hours,
            "grouped_tasks_cleaned": 0,
            "grouped_mix_videos_cleaned": 0,
            "tasks_cleaned": 0,
            "temp_cleaned": False,
            "redis_cleaned": False
        }

        try:
            # 1. 清理过期的分组任务
            results["grouped_tasks_cleaned"] = self.cleanup_expired_grouped_tasks(stats, hours)

            # 2. 清理过期的分组混剪
            results["grouped_mix_videos_cleaned"] = self.cleanup_expired_grouped_mix_videos(stats, hours)

            # 3. 清理过期的普通任务
            results["tasks_cleaned"] = self.cleanup_expired_tasks(stats, hours)

            # 4. 清理临时文件（MoviePy、segments等）
            self.cleanup_moviepy_temp(stats)
            self.cleanup_segments(stats)
            results["temp_cleaned"] = True

            # 5. 清理过期的 Redis 缓存
            self.cleanup_redis_cache(stats)
            results["redis_cleaned"] = True

        except Exception as e:
            stats.errors.append(f"定时清理过程出错: {str(e)}")
            logger.error(f"定时清理过程出错: {e}")

        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()

        results["end_time"] = end_time.isoformat()
        results["duration_seconds"] = duration
        results["stats"] = stats.to_dict()

        logger.info(f"========== 定时清理完成，耗时 {duration:.2f} 秒 ==========")
        logger.info(f"清理结果: 分组任务={results['grouped_tasks_cleaned']}, "
                   f"分组混剪={results['grouped_mix_videos_cleaned']}, "
                   f"普通任务={results['tasks_cleaned']}, "
                   f"释放空间={stats.format_size(stats.space_freed)}")

        return results

    def get_cleanup_preview_by_time(self, hours: int = 24) -> Dict[str, Any]:
        """
        预览将要清理的过期数据

        Args:
            hours: 过期时间（小时），默认24小时

        Returns:
            预览信息
        """
        from datetime import timedelta

        preview = {
            "hours_threshold": hours,
            "cutoff_time": (datetime.now() - timedelta(hours=hours)).isoformat(),
            "grouped_tasks": {"count": 0, "items": []},
            "grouped_mix_videos": {"count": 0, "items": []},
            "tasks": {"count": 0, "items": []}
        }

        try:
            from database import SessionLocal, GroupedTask, GroupedMixVideo, Task
            db = SessionLocal()
            try:
                cutoff_time = datetime.now() - timedelta(hours=hours)

                # 预览分组任务
                expired_grouped_tasks = db.query(GroupedTask).filter(
                    GroupedTask.updated_time < cutoff_time,
                    GroupedTask.status.in_(['completed', 'failed'])
                ).all()
                preview["grouped_tasks"]["count"] = len(expired_grouped_tasks)
                preview["grouped_tasks"]["items"] = [
                    {"uuid": t.grouped_task_uuid, "name": t.name, "status": t.status,
                     "updated_time": t.updated_time.isoformat()}
                    for t in expired_grouped_tasks[:10]  # 只返回前10个
                ]

                # 预览分组混剪
                expired_mix_videos = db.query(GroupedMixVideo).filter(
                    GroupedMixVideo.updated_time < cutoff_time,
                    GroupedMixVideo.status.in_(['completed', 'failed'])
                ).all()
                preview["grouped_mix_videos"]["count"] = len(expired_mix_videos)
                preview["grouped_mix_videos"]["items"] = [
                    {"uuid": m.grouped_mix_uuid, "name": m.name, "status": m.status,
                     "updated_time": m.updated_time.isoformat()}
                    for m in expired_mix_videos[:10]
                ]

                # 预览普通任务
                expired_tasks = db.query(Task).filter(
                    Task.updated_time < cutoff_time,
                    Task.status.in_(['completed', 'failed'])
                ).all()
                preview["tasks"]["count"] = len(expired_tasks)
                preview["tasks"]["items"] = [
                    {"uuid": t.task_uuid, "status": t.status,
                     "updated_time": t.updated_time.isoformat()}
                    for t in expired_tasks[:10]
                ]

            finally:
                db.close()

        except Exception as e:
            logger.error(f"预览过期数据失败: {e}")
            preview["error"] = str(e)

        return preview


# 全局单例
_cleanup_service: Optional[CleanupService] = None

def get_cleanup_service() -> CleanupService:
    """获取清理服务单例"""
    global _cleanup_service
    if _cleanup_service is None:
        _cleanup_service = CleanupService()
    return _cleanup_service
