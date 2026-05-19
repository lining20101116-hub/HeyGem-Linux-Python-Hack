# -*- coding: utf-8 -*-
"""
人声分离API路由

提供人声分离功能的REST API接口
"""

import os
import shutil
from datetime import datetime
from typing import Optional, List
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import desc
from pydantic import BaseModel

from database import (
    get_db_session,
    User,
    VocalSeparationTask,
    UserVocalSeparationQuota
)
from auth import require_login
from vocal_separation_service import get_vocal_separation_service
from vocal_separation_processor import get_vocal_separation_processor

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


router = APIRouter(prefix="/api/vocal-separation", tags=["人声分离"])

def get_db():
    """获取数据库会话"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()


# ==================== Pydantic模型 ====================

class TaskCreateRequest(BaseModel):
    """创建任务请求"""
    task_name: str
    input_file_uuid: str
    separation_mode: str = '2stem'  # 2stem 或 4stem


class TaskResponse(BaseModel):
    """任务响应"""
    id: int
    task_uuid: str
    task_name: str
    separation_mode: str
    status: str
    progress: int
    input_file_size: int
    input_duration: Optional[float]
    output_vocals_path: Optional[str]
    output_accompaniment_path: Optional[str]
    output_drums_path: Optional[str]
    output_bass_path: Optional[str]
    output_other_path: Optional[str]
    error_reason: Optional[str]
    created_time: datetime
    started_time: Optional[datetime]
    completed_time: Optional[datetime]

    class Config:
        from_attributes = True


class QuotaResponse(BaseModel):
    """配额响应"""
    daily_limit: int
    daily_used: int
    daily_remaining: int
    monthly_limit: int
    monthly_used: int
    monthly_remaining: int
    is_unlimited: bool


# ==================== API端点 ====================

@router.post("/upload", summary="上传音频文件")
async def upload_audio_file(
    file: UploadFile = File(...),
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """
    上传音频文件用于人声分离

    - 支持格式: MP3, WAV, FLAC, OGG, M4A, AAC
    - 最大大小: 100MB
    - 返回: 文件UUID和元信息
    """
    service = get_vocal_separation_service()

    # 验证文件格式
    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in service.SUPPORTED_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"不支持的文件格式: {file_ext}，支持格式: {', '.join(service.SUPPORTED_FORMATS)}"
        )

    # 创建临时目录
    import uuid
    file_uuid = str(uuid.uuid4())
    temp_dir = service.base_temp_dir / str(current_user.id) / file_uuid
    temp_dir.mkdir(parents=True, exist_ok=True)

    # 保存文件
    file_path = temp_dir / file.filename
    try:
        with open(file_path, 'wb') as f:
            shutil.copyfileobj(file.file, f)

        # 验证文件
        is_valid, error_msg = service.validate_audio_file(str(file_path))
        if not is_valid:
            # 删除无效文件
            shutil.rmtree(temp_dir)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error_msg
            )

        # 获取文件信息
        file_size = file_path.stat().st_size

        # 获取音频时长
        from vocal_separation_core import DemucsSeparator
        separator = DemucsSeparator()
        duration = separator.get_audio_duration(str(file_path))

        logger.info(f"[VocalSeparation API] 文件上传成功: {file_uuid}, 用户: {current_user.id}")

        return {
            "success": True,
            "file_uuid": file_uuid,
            "filename": file.filename,
            "file_path": str(file_path),
            "file_size": file_size,
            "duration": duration,
            "format": file_ext[1:]  # 去掉点号
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[VocalSeparation API] 文件上传失败: {e}")
        # 清理文件
        if temp_dir.exists():
            shutil.rmtree(temp_dir)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"文件上传失败: {str(e)}"
        )


@router.post("/tasks", summary="创建人声分离任务")
async def create_separation_task(
    task_name: str = Form(...),
    input_file_path: str = Form(...),
    separation_mode: str = Form('2stem'),
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """
    创建人声分离任务

    - task_name: 任务名称
    - input_file_path: 上传的文件路径（来自upload接口）
    - separation_mode: 分离模式（2stem 或 4stem）
    """
    service = get_vocal_separation_service()
    processor = get_vocal_separation_processor()

    # 检查配额
    can_use, quota_msg, quota_info = service.check_user_quota(current_user.id, db)
    if not can_use:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=quota_msg
        )

    # 验证分离模式
    if separation_mode not in ['2stem', '4stem']:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="分离模式必须是 2stem 或 4stem"
        )

    # 创建任务
    task = service.create_task(
        user_id=current_user.id,
        task_name=task_name,
        input_file_path=input_file_path,
        separation_mode=separation_mode,
        db=db
    )

    if not task:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="任务创建失败"
        )

    # 提交到处理队列
    success = processor.submit_task(task.task_uuid)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="任务提交失败"
        )

    # 更新状态为queued
    service.update_task_status(task.task_uuid, 'queued', db)

    logger.info(f"[VocalSeparation API] 任务创建成功: {task.task_uuid}, 用户: {current_user.id}")

    return {
        "success": True,
        "task_uuid": task.task_uuid,
        "task_name": task.task_name,
        "status": "queued",
        "message": "任务已创建并提交到处理队列"
    }


@router.get("/tasks", response_model=List[TaskResponse], summary="获取任务列表")
async def list_tasks(
    skip: int = 0,
    limit: int = 20,
    status_filter: Optional[str] = None,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """
    获取用户的人声分离任务列表

    - skip: 跳过数量（分页）
    - limit: 返回数量（最大50）
    - status_filter: 状态过滤（new/queued/processing/completed/failed）
    """
    if limit > 50:
        limit = 50

    query = db.query(VocalSeparationTask).filter(
        VocalSeparationTask.user_id == current_user.id
    )

    if status_filter:
        query = query.filter(VocalSeparationTask.status == status_filter)

    tasks = query.order_by(desc(VocalSeparationTask.created_time)).offset(skip).limit(limit).all()

    return tasks


@router.get("/tasks/{task_uuid}", response_model=TaskResponse, summary="获取任务详情")
async def get_task_detail(
    task_uuid: str,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """获取任务详情（含实时进度）"""
    task = db.query(VocalSeparationTask).filter(
        VocalSeparationTask.task_uuid == task_uuid
    ).first()

    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不存在"
        )

    # 检查权限
    if task.user_id != current_user.id and current_user.user_type != 'admin':
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权访问此任务"
        )

    return task


@router.delete("/tasks/{task_uuid}", summary="删除任务")
async def delete_task(
    task_uuid: str,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """删除任务及相关文件"""
    service = get_vocal_separation_service()
    processor = get_vocal_separation_processor()

    task = db.query(VocalSeparationTask).filter(
        VocalSeparationTask.task_uuid == task_uuid
    ).first()

    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不存在"
        )

    # 检查权限
    if task.user_id != current_user.id and current_user.user_type != 'admin':
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权删除此任务"
        )

    # 如果任务正在处理，尝试取消
    if task.status in ['queued', 'processing']:
        processor.cancel_task(task_uuid)

    # 清理文件
    service.cleanup_task_files(task, keep_output=False)

    # 删除数据库记录
    db.delete(task)
    db.commit()

    logger.info(f"[VocalSeparation API] 任务已删除: {task_uuid}, 用户: {current_user.id}")

    return {
        "success": True,
        "message": "任务已删除"
    }


@router.get("/tasks/{task_uuid}/download/{file_type}", summary="下载分离结果")
async def download_result_file(
    task_uuid: str,
    file_type: str,  # vocals/accompaniment/drums/bass/other
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """
    下载分离结果文件

    - file_type: vocals（人声）, accompaniment（伴奏）, drums（鼓）, bass（贝斯）, other（其他）
    """
    task = db.query(VocalSeparationTask).filter(
        VocalSeparationTask.task_uuid == task_uuid
    ).first()

    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不存在"
        )

    # 检查权限
    if task.user_id != current_user.id and current_user.user_type != 'admin':
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权访问此任务"
        )

    # 检查任务状态
    if task.status != 'completed':
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"任务未完成，当前状态: {task.status}"
        )

    # 获取文件路径
    file_path_map = {
        'vocals': task.output_vocals_path,
        'accompaniment': task.output_accompaniment_path,
        'drums': task.output_drums_path,
        'bass': task.output_bass_path,
        'other': task.output_other_path
    }

    if file_type not in file_path_map:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"无效的文件类型: {file_type}"
        )

    file_path = file_path_map[file_type]
    if not file_path or not os.path.exists(file_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"文件不存在: {file_type}"
        )

    # 返回文件
    filename = Path(file_path).name
    return FileResponse(
        file_path,
        media_type='audio/wav',
        filename=filename
    )


@router.get("/quota", response_model=QuotaResponse, summary="获取用户配额")
async def get_user_quota(
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """获取当前用户的人声分离配额信息"""
    service = get_vocal_separation_service()

    can_use, quota_msg, quota_info = service.check_user_quota(current_user.id, db)

    if quota_info.get('is_unlimited'):
        return QuotaResponse(
            daily_limit=-1,
            daily_used=quota_info['daily_used'],
            daily_remaining=-1,
            monthly_limit=-1,
            monthly_used=quota_info['monthly_used'],
            monthly_remaining=-1,
            is_unlimited=True
        )

    return QuotaResponse(
        daily_limit=quota_info['daily_limit'],
        daily_used=quota_info['daily_used'],
        daily_remaining=quota_info['daily_remaining'],
        monthly_limit=quota_info['monthly_limit'],
        monthly_used=quota_info['monthly_used'],
        monthly_remaining=quota_info['monthly_remaining'],
        is_unlimited=False
    )


@router.get("/stats", summary="获取统计信息（管理员）")
async def get_stats(
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """获取人声分离统计信息（仅管理员）"""
    if current_user.user_type != 'admin':
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="需要管理员权限"
        )

    # 总任务数
    total_tasks = db.query(VocalSeparationTask).count()

    # 各状态任务数
    status_counts = {}
    for s in ['new', 'queued', 'processing', 'completed', 'failed']:
        count = db.query(VocalSeparationTask).filter(
            VocalSeparationTask.status == s
        ).count()
        status_counts[s] = count

    # 今日任务数
    from datetime import date
    today = date.today()
    today_tasks = db.query(VocalSeparationTask).filter(
        VocalSeparationTask.created_time >= datetime.combine(today, datetime.min.time())
    ).count()

    # 获取处理器状态
    processor = get_vocal_separation_processor()
    active_task_count = processor.get_active_task_count()

    return {
        "total_tasks": total_tasks,
        "status_counts": status_counts,
        "today_tasks": today_tasks,
        "active_task_count": active_task_count,
        "max_workers": processor.max_workers
    }
