"""
任务状态持久化追踪模块

使用 Redis 持久化记录分组任务的详细状态，支持：
1. 每个视频片段的合成进度追踪
2. 应用重启后的任务恢复
3. 孤儿任务的自动检测和恢复
"""

import json
import os
import time
import threading
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import redis

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


class TaskStateTracker:
    """
    分组任务状态追踪器

    使用 Redis Hash 结构存储任务状态：
    - grouped_task:{uuid} - 任务整体状态
    - grouped_task:{uuid}:segments - 各片段状态
    """

    # Redis key 前缀
    KEY_PREFIX = "grouped_task_state:"
    SEGMENT_KEY_SUFFIX = ":segments"
    ACTIVE_TASKS_KEY = "grouped_task_state:active_tasks"

    # 任务状态
    STATE_PENDING = "pending"
    STATE_AUDIO_GENERATING = "audio_generating"
    STATE_VIDEO_GENERATING = "video_generating"
    STATE_MERGING = "merging"
    STATE_COMPLETED = "completed"
    STATE_FAILED = "failed"

    # 片段状态
    SEGMENT_PENDING = "pending"
    SEGMENT_AUDIO_DONE = "audio_done"
    SEGMENT_VIDEO_PROCESSING = "video_processing"
    SEGMENT_VIDEO_DONE = "video_done"
    SEGMENT_FAILED = "failed"

    def __init__(self, redis_host: str = 'localhost', redis_port: int = 6379, redis_db: int = 1):
        """
        初始化任务状态追踪器

        Args:
            redis_host: Redis 主机地址
            redis_port: Redis 端口
            redis_db: Redis 数据库编号（使用 db=1 避免与其他服务冲突）
        """
        self.redis_client = redis.Redis(
            host=redis_host,
            port=redis_port,
            db=redis_db,
            decode_responses=True
        )
        self._lock = threading.Lock()

        try:
            self.redis_client.ping()
            logger.info(f"任务状态追踪器已连接到 Redis {redis_host}:{redis_port} db={redis_db}")
        except redis.ConnectionError as e:
            logger.error(f"无法连接到 Redis: {e}")
            raise

    def _get_task_key(self, task_uuid: str) -> str:
        """获取任务的 Redis key"""
        return f"{self.KEY_PREFIX}{task_uuid}"

    def _get_segments_key(self, task_uuid: str) -> str:
        """获取任务片段的 Redis key"""
        return f"{self.KEY_PREFIX}{task_uuid}{self.SEGMENT_KEY_SUFFIX}"

    def start_task(self, task_uuid: str, total_segments: int, content: str, group_uuid: str) -> None:
        """
        开始追踪一个任务

        Args:
            task_uuid: 任务 UUID
            total_segments: 总片段数
            content: 任务内容
            group_uuid: 分组 UUID
        """
        with self._lock:
            task_key = self._get_task_key(task_uuid)
            segments_key = self._get_segments_key(task_uuid)

            # 记录任务整体状态
            task_state = {
                "task_uuid": task_uuid,
                "group_uuid": group_uuid,
                "total_segments": total_segments,
                "completed_segments": 0,
                "state": self.STATE_PENDING,
                "start_time": datetime.now().isoformat(),
                "last_update": datetime.now().isoformat(),
                "content_preview": content[:100] if content else "",
                "error_reason": ""
            }
            self.redis_client.hset(task_key, mapping=task_state)

            # 初始化各片段状态
            for i in range(total_segments):
                segment_state = {
                    "index": i,
                    "state": self.SEGMENT_PENDING,
                    "audio_path": "",
                    "video_path": "",
                    "start_time": "",
                    "end_time": "",
                    "error": ""
                }
                self.redis_client.hset(segments_key, str(i), json.dumps(segment_state))

            # 添加到活跃任务集合
            self.redis_client.sadd(self.ACTIVE_TASKS_KEY, task_uuid)

            # 设置过期时间（7天）
            self.redis_client.expire(task_key, 7 * 24 * 3600)
            self.redis_client.expire(segments_key, 7 * 24 * 3600)

            logger.info(f"开始追踪任务 {task_uuid}，总片段数: {total_segments}")

    def update_task_state(self, task_uuid: str, state: str, error_reason: str = "") -> None:
        """
        更新任务整体状态

        Args:
            task_uuid: 任务 UUID
            state: 新状态
            error_reason: 错误原因（如果失败）
        """
        with self._lock:
            task_key = self._get_task_key(task_uuid)
            updates = {
                "state": state,
                "last_update": datetime.now().isoformat()
            }
            if error_reason:
                updates["error_reason"] = error_reason

            self.redis_client.hset(task_key, mapping=updates)

            # 如果任务完成或失败，从活跃任务中移除
            if state in [self.STATE_COMPLETED, self.STATE_FAILED]:
                self.redis_client.srem(self.ACTIVE_TASKS_KEY, task_uuid)

            logger.debug(f"任务 {task_uuid} 状态更新为: {state}")

    def update_segment_audio_done(self, task_uuid: str, segment_index: int, audio_path: str) -> None:
        """
        标记片段音频生成完成

        Args:
            task_uuid: 任务 UUID
            segment_index: 片段索引
            audio_path: 音频文件路径
        """
        with self._lock:
            segments_key = self._get_segments_key(task_uuid)
            segment_data = self.redis_client.hget(segments_key, str(segment_index))

            if segment_data:
                segment_state = json.loads(segment_data)
                segment_state["state"] = self.SEGMENT_AUDIO_DONE
                segment_state["audio_path"] = audio_path
                self.redis_client.hset(segments_key, str(segment_index), json.dumps(segment_state))

            # 更新任务最后更新时间
            task_key = self._get_task_key(task_uuid)
            self.redis_client.hset(task_key, "last_update", datetime.now().isoformat())
            self.redis_client.hset(task_key, "state", self.STATE_AUDIO_GENERATING)

    def update_segment_video_start(self, task_uuid: str, segment_index: int) -> None:
        """
        标记片段视频开始生成

        Args:
            task_uuid: 任务 UUID
            segment_index: 片段索引
        """
        with self._lock:
            segments_key = self._get_segments_key(task_uuid)
            segment_data = self.redis_client.hget(segments_key, str(segment_index))

            if segment_data:
                segment_state = json.loads(segment_data)
                segment_state["state"] = self.SEGMENT_VIDEO_PROCESSING
                segment_state["start_time"] = datetime.now().isoformat()
                self.redis_client.hset(segments_key, str(segment_index), json.dumps(segment_state))

            # 更新任务状态
            task_key = self._get_task_key(task_uuid)
            self.redis_client.hset(task_key, "last_update", datetime.now().isoformat())
            self.redis_client.hset(task_key, "state", self.STATE_VIDEO_GENERATING)

    def update_segment_video_done(self, task_uuid: str, segment_index: int, video_path: str) -> None:
        """
        标记片段视频生成完成

        Args:
            task_uuid: 任务 UUID
            segment_index: 片段索引
            video_path: 视频文件路径
        """
        with self._lock:
            task_key = self._get_task_key(task_uuid)
            segments_key = self._get_segments_key(task_uuid)

            segment_data = self.redis_client.hget(segments_key, str(segment_index))
            if segment_data:
                segment_state = json.loads(segment_data)
                segment_state["state"] = self.SEGMENT_VIDEO_DONE
                segment_state["video_path"] = video_path
                segment_state["end_time"] = datetime.now().isoformat()
                self.redis_client.hset(segments_key, str(segment_index), json.dumps(segment_state))

            # 更新已完成片段数
            completed = self.redis_client.hincrby(task_key, "completed_segments", 1)
            self.redis_client.hset(task_key, "last_update", datetime.now().isoformat())

            logger.info(f"任务 {task_uuid} 片段 {segment_index} 视频完成，已完成: {completed}")

    def update_segment_failed(self, task_uuid: str, segment_index: int, error: str) -> None:
        """
        标记片段处理失败

        Args:
            task_uuid: 任务 UUID
            segment_index: 片段索引
            error: 错误信息
        """
        with self._lock:
            segments_key = self._get_segments_key(task_uuid)
            segment_data = self.redis_client.hget(segments_key, str(segment_index))

            if segment_data:
                segment_state = json.loads(segment_data)
                segment_state["state"] = self.SEGMENT_FAILED
                segment_state["error"] = error
                segment_state["end_time"] = datetime.now().isoformat()
                self.redis_client.hset(segments_key, str(segment_index), json.dumps(segment_state))

    def get_task_state(self, task_uuid: str) -> Optional[Dict[str, Any]]:
        """
        获取任务状态

        Args:
            task_uuid: 任务 UUID

        Returns:
            任务状态字典，如果不存在返回 None
        """
        task_key = self._get_task_key(task_uuid)
        task_data = self.redis_client.hgetall(task_key)

        if not task_data:
            return None

        # 转换类型
        if "total_segments" in task_data:
            task_data["total_segments"] = int(task_data["total_segments"])
        if "completed_segments" in task_data:
            task_data["completed_segments"] = int(task_data["completed_segments"])

        return task_data

    def get_segments_state(self, task_uuid: str) -> Dict[int, Dict[str, Any]]:
        """
        获取所有片段状态

        Args:
            task_uuid: 任务 UUID

        Returns:
            片段状态字典，key 为片段索引
        """
        segments_key = self._get_segments_key(task_uuid)
        segments_data = self.redis_client.hgetall(segments_key)

        result = {}
        for key, value in segments_data.items():
            result[int(key)] = json.loads(value)

        return result

    def get_active_tasks(self) -> List[str]:
        """
        获取所有活跃任务的 UUID

        Returns:
            活跃任务 UUID 列表
        """
        return list(self.redis_client.smembers(self.ACTIVE_TASKS_KEY))

    def check_orphan_tasks(self) -> List[Dict[str, Any]]:
        """
        检查孤儿任务（应用重启后可能恢复的任务）

        返回那些：
        1. 在活跃任务列表中
        2. 状态为 video_generating
        3. 所有片段的视频文件都已存在

        Returns:
            可恢复的任务列表
        """
        recoverable_tasks = []
        active_tasks = self.get_active_tasks()

        for task_uuid in active_tasks:
            task_state = self.get_task_state(task_uuid)
            if not task_state:
                continue

            # 检查是否是视频生成阶段的任务
            if task_state.get("state") not in [self.STATE_VIDEO_GENERATING, self.STATE_AUDIO_GENERATING]:
                continue

            segments = self.get_segments_state(task_uuid)
            total_segments = task_state.get("total_segments", 0)

            if not segments or total_segments == 0:
                continue

            # 检查所有片段的视频是否都已完成
            all_videos_exist = True
            completed_videos = []

            for i in range(total_segments):
                segment = segments.get(i, {})
                video_path = segment.get("video_path", "")

                # 如果片段状态是 video_done 并且有视频路径
                if segment.get("state") == self.SEGMENT_VIDEO_DONE and video_path:
                    if os.path.exists(video_path):
                        completed_videos.append(video_path)
                    else:
                        all_videos_exist = False
                        break
                # 如果片段还在处理中，检查 result 目录
                elif segment.get("state") == self.SEGMENT_VIDEO_PROCESSING:
                    expected_path = f"./result/{task_uuid}_video_seg_{i}.mp4"
                    if os.path.exists(expected_path):
                        completed_videos.append(expected_path)
                        # 更新片段状态
                        self.update_segment_video_done(task_uuid, i, expected_path)
                    else:
                        all_videos_exist = False
                        break
                else:
                    all_videos_exist = False
                    break

            if all_videos_exist and len(completed_videos) == total_segments:
                recoverable_tasks.append({
                    "task_uuid": task_uuid,
                    "task_state": task_state,
                    "video_paths": completed_videos,
                    "segments": segments
                })
                logger.info(f"发现可恢复的孤儿任务: {task_uuid}，所有 {total_segments} 个视频片段已完成")

        return recoverable_tasks

    def mark_task_completed(self, task_uuid: str, final_video_path: str = "") -> None:
        """
        标记任务完成

        Args:
            task_uuid: 任务 UUID
            final_video_path: 最终视频路径
        """
        with self._lock:
            task_key = self._get_task_key(task_uuid)
            self.redis_client.hset(task_key, mapping={
                "state": self.STATE_COMPLETED,
                "last_update": datetime.now().isoformat(),
                "final_video_path": final_video_path
            })
            self.redis_client.srem(self.ACTIVE_TASKS_KEY, task_uuid)
            logger.info(f"任务 {task_uuid} 标记为完成")

    def remove_task(self, task_uuid: str) -> None:
        """
        移除任务追踪数据

        Args:
            task_uuid: 任务 UUID
        """
        with self._lock:
            task_key = self._get_task_key(task_uuid)
            segments_key = self._get_segments_key(task_uuid)

            self.redis_client.delete(task_key)
            self.redis_client.delete(segments_key)
            self.redis_client.srem(self.ACTIVE_TASKS_KEY, task_uuid)

            logger.info(f"任务 {task_uuid} 追踪数据已移除")


# 全局单例
_task_state_tracker: Optional[TaskStateTracker] = None

def get_task_state_tracker() -> TaskStateTracker:
    """获取任务状态追踪器单例"""
    global _task_state_tracker
    if _task_state_tracker is None:
        _task_state_tracker = TaskStateTracker()
    return _task_state_tracker
