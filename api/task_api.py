"""
任务管理API模块
包含任务的增删改查功能
"""

import os
import shutil
import functools
import time
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel

from database import (
    get_db_session, User, Task, Model,
    get_tasks_by_user, get_all_tasks, get_tasks_count_by_user, get_all_tasks_count,
    create_task, get_video_model_by_uuid
)
from auth import require_login, check_task_permission
from config_manager import get_download_url_prefix

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(prefix="/api", tags=["任务管理"])

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()


# Simple cache for performance optimization
_cache = {}
_cache_timestamps = {}
CACHE_TTL = 30  # 30 seconds cache TTL

def simple_cache(ttl=CACHE_TTL):
    """Simple in-memory cache decorator"""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            # Create cache key from function name and arguments
            cache_key = f"{func.__name__}:{hash(str(args) + str(sorted(kwargs.items())))}"
            current_time = time.time()

            # Check if cached result exists and is still valid
            if (cache_key in _cache and
                cache_key in _cache_timestamps and
                    current_time - _cache_timestamps[cache_key] < ttl):
                return _cache[cache_key]

            # Execute function and cache result
            result = func(*args, **kwargs)
            _cache[cache_key] = result
            _cache_timestamps[cache_key] = current_time

            # Clean old cache entries (simple cleanup)
            if len(_cache) > 100:  # Limit cache size
                old_keys = [k for k, t in _cache_timestamps.items()
                            if current_time - t > ttl * 2]
                for k in old_keys:
                    _cache.pop(k, None)
                    _cache_timestamps.pop(k, None)

            return result
        return wrapper
    return decorator

class TaskCreateRequest(BaseModel):
    task_name: str
    content: Optional[str] = None
    model_uuid: Optional[str] = None
    video_model_uuid: Optional[str] = None
    subtitle_option: Optional[str] = '无'  # 字幕选项：无、白、黑

def _get_tasks_data_direct(user_id: int, is_admin: bool, skip: int, limit: int, db: Session):
    """Direct function to get tasks data without cache"""
    if is_admin:
        tasks = get_all_tasks(db, skip, limit)
        total = get_all_tasks_count(db)
        task_data = []
        for task in tasks:
            task_info = {
                "id": task.id,
                "task_name": task.task_name,
                "task_uuid": task.task_uuid,
                "content": task.content,
                "model_uuid": task.model_uuid,
                "video_model_uuid": task.video_model_uuid,
                "subtitle_option": task.subtitle_option,
                "task_status": task.task_status,
                # 动态生成完整的下载URL
                "download_url": f"{get_download_url_prefix()}/video/{task.task_uuid}" if task.task_status == 'completed' else None,
                "error_reason": task.error_reason,
                "created_time": task.created_time.isoformat(),
                "updated_time": task.updated_time.isoformat(),
                "owner": task.owner.nickname if hasattr(task, 'owner') and task.owner else None
            }
            task_data.append(task_info)
    else:
        tasks = get_tasks_by_user(db, user_id, skip, limit)
        total = get_tasks_count_by_user(db, user_id)
        task_data = [
            {
                "id": task.id,
                "task_name": task.task_name,
                "task_uuid": task.task_uuid,
                "content": task.content,
                "model_uuid": task.model_uuid,
                "video_model_uuid": task.video_model_uuid,
                "subtitle_option": task.subtitle_option,
                "task_status": task.task_status,
                # 动态生成完整的下载URL
                "download_url": f"{get_download_url_prefix()}/video/{task.task_uuid}" if task.task_status == 'completed' else None,
                "error_reason": task.error_reason,
                "created_time": task.created_time.isoformat(),
                "updated_time": task.updated_time.isoformat()
            }
            for task in tasks
        ]

    return {
        "tasks": task_data,
        "total": total,
        "skip": skip,
        "limit": limit
    }

@router.get("/tasks")
async def get_tasks(
    skip: int = 0,
    limit: int = 50,  # 增加默认限制，减少分页请求
    no_cache: bool = False,  # 添加禁用缓存参数
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取任务列表"""

    # 直接查询数据库，不使用缓存
    result = _get_tasks_data_direct(
        current_user.id,
        current_user.is_admin(),
        skip,
        limit,
        db
    )

    return {
        "code": 200,
        "data": result["tasks"],
        "pagination": {
            "total": result["total"],
            "skip": result["skip"],
            "limit": result["limit"],
            "has_more": result["skip"] + result["limit"] < result["total"]
        }
    }

@router.post("/tasks")
async def create_task_api(
    request: TaskCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """创建任务"""
    # Validate model if provided
    if request.model_uuid:
        model = db.query(Model).filter(
            Model.model_uuid == request.model_uuid).first()
        if not model:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定的模型不存在"
            )

        # Check if user has permission to use this model
        if not current_user.is_admin() and model.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="无权限使用此模型"
            )

        # Check if model is completed
        if model.train_status != 'completed':
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="只能选择训练完成的模型"
            )

    # Validate video model if provided
    if request.video_model_uuid:
        video_model = get_video_model_by_uuid(db, request.video_model_uuid)
        if not video_model:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定的视频形象不存在"
            )

        # Check if user has permission to use this video model
        if not current_user.is_admin() and video_model.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="无权限使用此视频形象"
            )

        # Check if video model is completed
        if video_model.train_status != 'completed':
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="只能选择训练完成的视频形象"
            )

    # Check for uniqueness constraints
    existing_tasks = get_tasks_by_user(db, current_user.id)
    
    # Check task name uniqueness
    existing_task_names = {task.task_name for task in existing_tasks}
    if request.task_name in existing_task_names:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="任务名称已存在，请使用不同的名称"
        )
    
    # Create regular task
    task = create_task(db, current_user.id, request.task_name,
                       request.content, request.model_uuid, request.video_model_uuid, request.subtitle_option)

    return {
        "code": 200,
        "msg": "任务创建成功",
        "data": {
            "id": task.id,
            "task_name": task.task_name,
            "task_uuid": task.task_uuid,
            "task_status": task.task_status,
            "model_uuid": task.model_uuid
        }
    }

@router.put("/tasks/{task_id}")
async def update_task(
    task_id: int,
    request: TaskCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """更新任务"""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不存在"
        )

    if not check_task_permission(current_user, task.user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权限操作此任务"
        )

    # Check task name uniqueness (exclude current task)
    existing_tasks = get_tasks_by_user(db, current_user.id)
    existing_task_names = {t.task_name for t in existing_tasks if t.id != task_id}
    if request.task_name in existing_task_names:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="任务名称已存在，请使用不同的名称"
        )

    task.task_name = request.task_name
    if request.content is not None:
        task.content = request.content
    if request.model_uuid is not None:
        task.model_uuid = request.model_uuid
    if request.video_model_uuid is not None:
        task.video_model_uuid = request.video_model_uuid
    if request.subtitle_option is not None:
        task.subtitle_option = request.subtitle_option
    task.updated_time = datetime.now()
    db.commit()

    return {"code": 200, "msg": "任务更新成功"}

@router.delete("/tasks/{task_id}")
async def delete_task(
    task_id: int,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """删除任务"""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不存在"
        )

    if not check_task_permission(current_user, task.user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权限操作此任务"
        )

    # Delete task files
    task_dir = os.path.join("result", task.task_uuid)
    if os.path.exists(task_dir):
        shutil.rmtree(task_dir)

    db.delete(task)
    db.commit()

    return {"code": 200, "msg": "任务删除成功"}

@router.get("/tasks/count")
async def get_tasks_count(
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取任务数量（轻量级API）"""
    try:
        if current_user.is_admin():
            total = get_all_tasks_count(db)
        else:
            total = get_tasks_count_by_user(db, current_user.id)

        return {
            "code": 200,
            "data": {
                "total": total
            }
        }
    except Exception as e:
        logger.error(f"Error getting tasks count: {str(e)}")
        return {
            "code": 500,
            "msg": "获取任务数量失败"
        }