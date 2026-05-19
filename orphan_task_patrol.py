"""
孤儿任务巡检服务

定期检查并恢复因应用重启而中断的任务：
1. 检查 Redis 状态追踪器中的活跃任务
2. 验证视频文件是否已生成
3. 恢复已完成的任务并触发混剪
"""

import os
import json
import threading
import time
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


class OrphanTaskPatrolService:
    """
    孤儿任务巡检服务

    定期检查并恢复孤儿任务
    """

    def __init__(self, patrol_interval: int = 60):
        """
        初始化巡检服务

        Args:
            patrol_interval: 巡检间隔（秒），默认60秒
        """
        self.patrol_interval = patrol_interval
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._last_patrol_time: Optional[datetime] = None

    def start(self):
        """启动巡检服务"""
        if self._running:
            logger.warning("孤儿任务巡检服务已在运行")
            return

        self._running = True
        self._thread = threading.Thread(target=self._patrol_loop, daemon=True)
        self._thread.start()
        logger.info(f"孤儿任务巡检服务已启动，巡检间隔: {self.patrol_interval}秒")

    def stop(self):
        """停止巡检服务"""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("孤儿任务巡检服务已停止")

    def _patrol_loop(self):
        """巡检循环"""
        # 启动后等待30秒，让其他服务先初始化
        time.sleep(30)

        while self._running:
            try:
                self._do_patrol()
            except Exception as e:
                logger.error(f"巡检任务执行失败: {e}")
                import traceback
                traceback.print_exc()

            # 等待下一次巡检
            for _ in range(self.patrol_interval):
                if not self._running:
                    break
                time.sleep(1)

    def _do_patrol(self):
        """执行一次巡检"""
        self._last_patrol_time = datetime.now()
        logger.info("开始执行孤儿任务巡检...")

        try:
            from task_state_tracker import get_task_state_tracker
            state_tracker = get_task_state_tracker()
        except Exception as e:
            logger.warning(f"无法连接状态追踪器: {e}")
            return

        # 检查孤儿任务
        orphan_tasks = state_tracker.check_orphan_tasks()

        if not orphan_tasks:
            logger.info("巡检完成：未发现可恢复的孤儿任务")
            return

        logger.info(f"发现 {len(orphan_tasks)} 个可恢复的孤儿任务")

        # 恢复每个孤儿任务
        for orphan in orphan_tasks:
            try:
                self._recover_orphan_task(orphan, state_tracker)
            except Exception as e:
                logger.error(f"恢复孤儿任务失败: {e}")

    def _recover_orphan_task(self, orphan: Dict[str, Any], state_tracker) -> bool:
        """
        恢复单个孤儿任务

        Args:
            orphan: 孤儿任务信息
            state_tracker: 状态追踪器

        Returns:
            是否成功恢复
        """
        task_uuid = orphan.get("task_uuid")
        video_paths = orphan.get("video_paths", [])

        logger.info(f"开始恢复孤儿任务: {task_uuid}")

        if not video_paths:
            logger.warning(f"孤儿任务 {task_uuid} 没有视频文件")
            return False

        try:
            from database import get_db_session, GroupedTask, get_grouped_task_by_uuid

            db = get_db_session()
            try:
                task = get_grouped_task_by_uuid(db, task_uuid)

                if not task:
                    logger.warning(f"数据库中未找到任务 {task_uuid}")
                    state_tracker.remove_task(task_uuid)
                    return False

                # 如果任务已经是完成状态，跳过
                if task.status == 'completed':
                    logger.info(f"任务 {task_uuid} 已是完成状态，跳过恢复")
                    state_tracker.mark_task_completed(task_uuid)
                    return True

                # 合并视频
                final_video_path = self._merge_videos(task_uuid, video_paths)
                if not final_video_path:
                    logger.error(f"任务 {task_uuid} 视频合并失败")
                    return False

                # 更新数据库
                task.status = 'completed'
                task.download_url = f"/api/grouped_tasks/{task_uuid}/download"
                task.error_reason = None
                task.updated_time = datetime.now()

                ext_json = {
                    'recovered': True,
                    'recovered_at': datetime.now().isoformat(),
                    'recovered_by': 'orphan_patrol',
                    'video_paths': video_paths,
                    'final_video_path': final_video_path,
                    'total_segments': len(video_paths)
                }
                task.ext_json = json.dumps(ext_json, ensure_ascii=False)

                db.commit()

                # 更新状态追踪器
                state_tracker.mark_task_completed(task_uuid, final_video_path)

                logger.info(f"孤儿任务 {task_uuid} 恢复成功")

                # 触发关联的混剪
                self._trigger_pending_mix_videos(task_uuid)

                return True

            finally:
                db.close()

        except Exception as e:
            logger.error(f"恢复孤儿任务 {task_uuid} 时发生错误: {e}")
            import traceback
            traceback.print_exc()
            return False

    def _merge_videos(self, task_uuid: str, video_paths: List[str]) -> Optional[str]:
        """
        合并视频片段

        Args:
            task_uuid: 任务 UUID
            video_paths: 视频文件路径列表

        Returns:
            合并后的视频路径，失败返回 None
        """
        import subprocess

        output_dir = f"data/grouped_tasks/{task_uuid}"
        os.makedirs(output_dir, exist_ok=True)

        video_list_file = os.path.join(output_dir, "video_list.txt")
        final_video_path = os.path.join(output_dir, f"{task_uuid}_final.mp4")

        # 如果最终视频已存在，直接返回
        if os.path.exists(final_video_path):
            logger.info(f"任务 {task_uuid} 最终视频已存在")
            return final_video_path

        try:
            # 创建视频列表文件
            with open(video_list_file, 'w', encoding='utf-8') as f:
                for video_path in video_paths:
                    abs_path = os.path.abspath(video_path)
                    f.write(f"file '{abs_path}'\n")

            # 使用ffmpeg合并视频
            cmd = [
                'ffmpeg', '-y', '-f', 'concat', '-safe', '0',
                '-i', video_list_file,
                '-c', 'copy',
                final_video_path
            ]

            logger.info(f"合并视频: {' '.join(cmd)}")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

            if result.returncode != 0:
                logger.error(f"ffmpeg合并失败: {result.stderr}")
                return None

            # 清理临时文件
            try:
                os.remove(video_list_file)
            except:
                pass

            if os.path.exists(final_video_path):
                return final_video_path

            return None

        except Exception as e:
            logger.error(f"合并视频失败: {e}")
            return None

    def _trigger_pending_mix_videos(self, grouped_task_uuid: str):
        """
        触发关联的待处理分组混剪

        Args:
            grouped_task_uuid: 分组任务UUID
        """
        try:
            from database import get_db_session, get_pending_mix_videos_by_task
            from grouped_mix_management import grouped_mix_executor, process_grouped_mix_video

            db = get_db_session()
            try:
                pending_mixes = get_pending_mix_videos_by_task(db, grouped_task_uuid)

                if pending_mixes:
                    logger.info(f"恢复的任务 {grouped_task_uuid} 发现 {len(pending_mixes)} 个待处理的分组混剪")

                    for mix_video in pending_mixes:
                        logger.info(f"自动触发分组混剪: {mix_video.grouped_mix_uuid} ({mix_video.name})")
                        grouped_mix_executor.submit(process_grouped_mix_video, mix_video.grouped_mix_uuid)
                else:
                    logger.info(f"恢复的任务 {grouped_task_uuid} 没有待处理的分组混剪")

            finally:
                db.close()

        except Exception as e:
            logger.error(f"触发分组混剪失败: {e}")
            import traceback
            traceback.print_exc()

    def patrol_now(self) -> Dict[str, Any]:
        """
        立即执行一次巡检（供API调用）

        Returns:
            巡检结果
        """
        result = {
            "patrol_time": datetime.now().isoformat(),
            "orphan_tasks_found": 0,
            "tasks_recovered": [],
            "tasks_failed": []
        }

        try:
            from task_state_tracker import get_task_state_tracker
            state_tracker = get_task_state_tracker()
        except Exception as e:
            result["error"] = f"无法连接状态追踪器: {e}"
            return result

        orphan_tasks = state_tracker.check_orphan_tasks()
        result["orphan_tasks_found"] = len(orphan_tasks)

        for orphan in orphan_tasks:
            task_uuid = orphan.get("task_uuid")
            try:
                success = self._recover_orphan_task(orphan, state_tracker)
                if success:
                    result["tasks_recovered"].append(task_uuid)
                else:
                    result["tasks_failed"].append(task_uuid)
            except Exception as e:
                result["tasks_failed"].append(f"{task_uuid}: {str(e)}")

        return result

    def get_status(self) -> Dict[str, Any]:
        """
        获取巡检服务状态

        Returns:
            服务状态信息
        """
        return {
            "running": self._running,
            "patrol_interval": self.patrol_interval,
            "last_patrol_time": self._last_patrol_time.isoformat() if self._last_patrol_time else None
        }


# 全局单例
_orphan_patrol_service: Optional[OrphanTaskPatrolService] = None


def get_orphan_patrol_service() -> OrphanTaskPatrolService:
    """获取孤儿任务巡检服务单例"""
    global _orphan_patrol_service
    if _orphan_patrol_service is None:
        _orphan_patrol_service = OrphanTaskPatrolService(patrol_interval=60)
    return _orphan_patrol_service


def start_orphan_patrol_service():
    """启动孤儿任务巡检服务"""
    service = get_orphan_patrol_service()
    service.start()
    return service
