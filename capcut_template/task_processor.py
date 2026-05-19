# -*- coding: utf-8 -*-
"""
CapCut任务处理器
===============

处理CapCut模板任务的异步执行。

主要功能:
- 异步任务执行
- 从关联系统获取数据
- 占位符替换
- 状态更新
"""

import os
import json
from typing import Dict, Optional, Any
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from .draft_parser import DraftParser
from .placeholder_replacer import PlaceholderReplacer
from .template_manager import TemplateManager

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


# 线程池执行器
capcut_executor = ThreadPoolExecutor(
    max_workers=2,
    thread_name_prefix="capcut_task_"
)


def process_capcut_task(task_uuid: str) -> Dict[str, Any]:
    """
    处理CapCut模板任务

    工作流程:
    1. 获取任务配置
    2. 复制模板为新草稿
    3. 加载并解析草稿
    4. 从关联系统获取数据
    5. 执行占位符替换
    6. 保存并更新状态

    参数:
        task_uuid: 任务UUID

    返回:
        Dict: 处理结果
    """
    from database import get_db, CapCutTask, CapCutTemplate

    db = next(get_db())
    result = {
        "success": False,
        "task_uuid": task_uuid,
        "output_path": None,
        "error": None,
        "details": {}
    }

    try:
        # 1. 获取任务
        task = db.query(CapCutTask).filter(
            CapCutTask.task_uuid == task_uuid
        ).first()

        if not task:
            result["error"] = f"任务不存在: {task_uuid}"
            logger.error(f"[CapCut] {result['error']}")
            return result

        # 2. 更新状态为处理中
        task.status = 'processing'
        task.updated_time = datetime.now()
        db.commit()
        logger.info(f"[CapCut] 开始处理任务: {task.name} ({task_uuid})")

        # 3. 获取模板
        template = db.query(CapCutTemplate).filter(
            CapCutTemplate.template_uuid == task.template_uuid
        ).first()

        if not template:
            raise ValueError(f"模板不存在: {task.template_uuid}")

        if not os.path.exists(template.template_path):
            raise ValueError(f"模板路径不存在: {template.template_path}")

        # 4. 复制模板
        manager = TemplateManager()
        success, msg, new_draft_dir = manager.duplicate_template(
            template.template_path,
            task.name
        )

        if not success:
            raise ValueError(f"复制模板失败: {msg}")

        logger.info(f"[CapCut] 模板复制到: {new_draft_dir}")

        # 5. 加载草稿
        parser = DraftParser(new_draft_dir)
        if not parser.load():
            raise ValueError("无法加载草稿文件")

        # 6. 准备填充数据
        fill_data = {}
        if task.fill_data:
            try:
                fill_data = json.loads(task.fill_data)
            except json.JSONDecodeError:
                logger.warning("[CapCut] 无法解析fill_data JSON")

        # 7. 从关联系统补充数据
        fill_data = _enrich_fill_data(fill_data, task, db)
        logger.info(f"[CapCut] 填充数据: {list(fill_data.keys())}")

        # 8. 执行替换
        replacer = PlaceholderReplacer(parser)
        replace_result = replacer.replace_all(fill_data)

        result["details"]["text_replaced"] = replace_result["text_replaced"]
        result["details"]["text_not_found"] = replace_result["text_not_found"]
        result["details"]["video_replaced"] = replace_result["video_replaced"]
        result["details"]["video_not_found"] = replace_result["video_not_found"]
        result["details"]["bgm_replaced"] = replace_result["bgm_replaced"]

        # 9. 保存草稿
        parser.save()
        logger.info(f"[CapCut] 草稿保存完成")

        # 10. 更新任务状态
        task.output_draft_path = new_draft_dir
        task.status = 'completed'
        task.updated_time = datetime.now()
        db.commit()

        result["success"] = True
        result["output_path"] = new_draft_dir
        logger.info(f"[CapCut] 任务完成: {task.name}")

    except Exception as e:
        logger.error(f"[CapCut] 任务处理失败: {e}")
        result["error"] = str(e)

        # 更新任务状态为失败
        try:
            task = db.query(CapCutTask).filter(
                CapCutTask.task_uuid == task_uuid
            ).first()
            if task:
                task.status = 'failed'
                task.error_reason = str(e)
                task.updated_time = datetime.now()
                db.commit()
        except Exception:
            pass

    finally:
        db.close()

    return result


def _enrich_fill_data(
    fill_data: Dict[str, str],
    task: Any,
    db: Any
) -> Dict[str, str]:
    """
    从关联系统获取填充数据

    集成:
    - 数字人视频 → VIDEO_1
    - 素材分组 → VIDEO_2, VIDEO_3...
    - BGM设置 → BGM_PATH

    参数:
        fill_data: 现有填充数据
        task: CapCutTask对象
        db: 数据库会话

    返回:
        Dict: 增强后的填充数据
    """
    from database import GroupedMixVideo, GroupedMaterial, Group

    # 1. 数字人视频
    if task.digital_human_task_uuid:
        video_candidates = [
            f"result/{task.digital_human_task_uuid}.mp4",
            os.path.join("result", f"{task.digital_human_task_uuid}.mp4"),
        ]

        for video_path in video_candidates:
            if os.path.exists(video_path):
                fill_data.setdefault("VIDEO_1", os.path.abspath(video_path))
                logger.debug(f"[CapCut] 数字人视频: {video_path}")
                break

        # 也检查GroupedMixVideo表
        if "VIDEO_1" not in fill_data:
            mix_video = db.query(GroupedMixVideo).filter(
                GroupedMixVideo.task_uuid == task.digital_human_task_uuid
            ).first()
            if mix_video and mix_video.output_path and os.path.exists(mix_video.output_path):
                fill_data.setdefault("VIDEO_1", os.path.abspath(mix_video.output_path))

    # 2. 素材分组中的视频
    if task.material_group_uuid:
        materials = db.query(GroupedMaterial).filter(
            GroupedMaterial.group_uuid == task.material_group_uuid,
            GroupedMaterial.material_type == 'video'
        ).order_by(GroupedMaterial.order_index).all()

        start_index = 2 if "VIDEO_1" in fill_data else 1
        for i, mat in enumerate(materials, start=start_index):
            if mat.file_path and os.path.exists(mat.file_path):
                fill_data.setdefault(f"VIDEO_{i}", os.path.abspath(mat.file_path))
                logger.debug(f"[CapCut] 素材视频 VIDEO_{i}: {mat.file_path}")

    # 3. BGM设置
    if task.bgm_enabled == 'true':
        bgm_path = None

        if task.bgm_source == 'custom' and task.bgm_custom_path:
            if os.path.exists(task.bgm_custom_path):
                bgm_path = os.path.abspath(task.bgm_custom_path)

        elif task.bgm_source == 'material_group' and task.bgm_material_group_uuid:
            # 从素材分组获取BGM
            bgm_materials = db.query(GroupedMaterial).filter(
                GroupedMaterial.group_uuid == task.bgm_material_group_uuid,
                GroupedMaterial.material_type == 'audio'
            ).first()
            if bgm_materials and bgm_materials.file_path:
                if os.path.exists(bgm_materials.file_path):
                    bgm_path = os.path.abspath(bgm_materials.file_path)

        if bgm_path:
            fill_data.setdefault("BGM_PATH", bgm_path)
            fill_data.setdefault("BGM", bgm_path)
            logger.debug(f"[CapCut] BGM: {bgm_path}")

    return fill_data


def submit_capcut_task(task_uuid: str) -> bool:
    """
    提交任务到线程池执行

    参数:
        task_uuid: 任务UUID

    返回:
        bool: 是否成功提交
    """
    try:
        future = capcut_executor.submit(process_capcut_task, task_uuid)
        logger.info(f"[CapCut] 任务已提交: {task_uuid}")
        return True
    except Exception as e:
        logger.error(f"[CapCut] 任务提交失败: {e}")
        return False


def get_task_status(task_uuid: str) -> Dict[str, Any]:
    """
    获取任务状态

    参数:
        task_uuid: 任务UUID

    返回:
        Dict: 任务状态信息
    """
    from database import get_db, CapCutTask

    db = next(get_db())
    try:
        task = db.query(CapCutTask).filter(
            CapCutTask.task_uuid == task_uuid
        ).first()

        if not task:
            return {"error": "任务不存在", "status": None}

        return {
            "task_uuid": task.task_uuid,
            "name": task.name,
            "status": task.status,
            "output_draft_path": task.output_draft_path,
            "error_reason": task.error_reason,
            "created_time": task.created_time.isoformat() if task.created_time else None,
            "updated_time": task.updated_time.isoformat() if task.updated_time else None,
        }
    finally:
        db.close()


def cancel_task(task_uuid: str) -> bool:
    """
    取消任务（仅限未开始的任务）

    参数:
        task_uuid: 任务UUID

    返回:
        bool: 是否成功取消
    """
    from database import get_db, CapCutTask

    db = next(get_db())
    try:
        task = db.query(CapCutTask).filter(
            CapCutTask.task_uuid == task_uuid
        ).first()

        if not task:
            return False

        if task.status in ['new']:
            task.status = 'failed'
            task.error_reason = "用户取消"
            task.updated_time = datetime.now()
            db.commit()
            logger.info(f"[CapCut] 任务已取消: {task_uuid}")
            return True

        return False
    finally:
        db.close()


def retry_failed_task(task_uuid: str) -> bool:
    """
    重试失败的任务

    参数:
        task_uuid: 任务UUID

    返回:
        bool: 是否成功重试
    """
    from database import get_db, CapCutTask

    db = next(get_db())
    try:
        task = db.query(CapCutTask).filter(
            CapCutTask.task_uuid == task_uuid
        ).first()

        if not task:
            return False

        if task.status == 'failed':
            task.status = 'new'
            task.error_reason = None
            task.output_draft_path = None
            task.updated_time = datetime.now()
            db.commit()

            # 重新提交
            return submit_capcut_task(task_uuid)

        return False
    finally:
        db.close()


def process_batch_tasks(task_uuids: list) -> Dict[str, Any]:
    """
    批量处理任务

    参数:
        task_uuids: 任务UUID列表

    返回:
        Dict: 批量处理结果
    """
    results = {
        "submitted": 0,
        "failed": 0,
        "errors": []
    }

    for task_uuid in task_uuids:
        try:
            if submit_capcut_task(task_uuid):
                results["submitted"] += 1
            else:
                results["failed"] += 1
                results["errors"].append(f"{task_uuid}: 提交失败")
        except Exception as e:
            results["failed"] += 1
            results["errors"].append(f"{task_uuid}: {str(e)}")

    logger.info(f"[CapCut] 批量任务提交: 成功 {results['submitted']}, 失败 {results['failed']}")
    return results


def cleanup_completed_tasks(days_old: int = 30) -> int:
    """
    清理旧的已完成任务

    参数:
        days_old: 清理多少天前的任务

    返回:
        int: 清理的任务数
    """
    from database import get_db, CapCutTask
    from datetime import timedelta

    db = next(get_db())
    try:
        cutoff_date = datetime.now() - timedelta(days=days_old)

        tasks = db.query(CapCutTask).filter(
            CapCutTask.status == 'completed',
            CapCutTask.updated_time < cutoff_date
        ).all()

        count = len(tasks)
        for task in tasks:
            db.delete(task)

        db.commit()
        logger.info(f"[CapCut] 清理了 {count} 个旧任务")
        return count
    finally:
        db.close()
