# -*- coding: utf-8 -*-
"""
CapCut模板管理API模块
====================

提供CapCut模板和任务的CRUD操作API。
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import json
import os
import uuid as uuid_lib

from database import (
    get_db_session, User,
    CapCutTemplate, CapCutTask,
    Group, GroupedMixVideo, GroupedMaterial
)
from auth import require_login, require_admin

from capcut_template import (
    TemplateManager, DraftParser, PlaceholderReplacer,
    submit_capcut_task, process_capcut_task
)
from capcut_template.task_processor import (
    get_task_status, cancel_task, retry_failed_task
)

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


router = APIRouter(prefix="/api/capcut", tags=["CapCut模板"])


def get_db_with_pool():
    """获取数据库会话"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()


# ==================== 请求模型 ====================

class TemplateCreateRequest(BaseModel):
    name: str = Field(..., description="模板名称")
    description: Optional[str] = Field(None, description="模板描述")
    template_path: str = Field(..., description="CapCut草稿目录路径")


class TemplateUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, description="模板名称")
    description: Optional[str] = Field(None, description="模板描述")
    status: Optional[str] = Field(None, description="状态：active、inactive")


class TaskCreateRequest(BaseModel):
    name: str = Field(..., description="任务名称")
    template_uuid: str = Field(..., description="模板UUID")
    fill_data: Optional[Dict[str, str]] = Field(None, description="占位符填充数据")
    digital_human_task_uuid: Optional[str] = Field(None, description="数字人任务UUID")
    material_group_uuid: Optional[str] = Field(None, description="素材分组UUID")
    bgm_enabled: Optional[str] = Field('false', description="是否启用BGM")
    bgm_source: Optional[str] = Field(None, description="BGM来源：material_group、custom")
    bgm_material_group_uuid: Optional[str] = Field(None, description="BGM素材分组UUID")
    bgm_custom_path: Optional[str] = Field(None, description="自定义BGM路径")
    bgm_volume: Optional[float] = Field(0.5, description="BGM音量0-1")


class TaskUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, description="任务名称")
    fill_data: Optional[Dict[str, str]] = Field(None, description="占位符填充数据")
    bgm_enabled: Optional[str] = Field(None, description="是否启用BGM")
    bgm_source: Optional[str] = Field(None, description="BGM来源")
    bgm_custom_path: Optional[str] = Field(None, description="自定义BGM路径")
    bgm_volume: Optional[float] = Field(None, description="BGM音量")


class ValidateTemplateRequest(BaseModel):
    template_path: str = Field(..., description="CapCut草稿目录路径")


# ==================== 模板管理API ====================

@router.get("/templates")
async def list_templates(
    page: int = 1,
    page_size: int = 20,
    status: Optional[str] = None,
    user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取模板列表"""
    try:
        query = db.query(CapCutTemplate).filter(
            CapCutTemplate.user_id == user.id
        )

        if status:
            query = query.filter(CapCutTemplate.status == status)

        total = query.count()
        templates = query.order_by(CapCutTemplate.created_time.desc()) \
            .offset((page - 1) * page_size) \
            .limit(page_size) \
            .all()

        return {
            "code": 200,
            "data": {
                "total": total,
                "page": page,
                "page_size": page_size,
                "items": [
                    {
                        "template_uuid": t.template_uuid,
                        "name": t.name,
                        "description": t.description,
                        "template_path": t.template_path,
                        "placeholders": json.loads(t.placeholders) if t.placeholders else {},
                        "status": t.status,
                        "created_time": t.created_time.isoformat() if t.created_time else None,
                        "updated_time": t.updated_time.isoformat() if t.updated_time else None,
                    }
                    for t in templates
                ]
            }
        }
    except Exception as e:
        logger.error(f"[CapCut API] 获取模板列表失败: {e}")
        raise HTTPException(500, f"获取模板列表失败: {str(e)}")


@router.post("/templates")
async def create_template(
    req: TemplateCreateRequest,
    user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """创建模板"""
    try:
        # 验证模板路径
        manager = TemplateManager()
        valid, msg, placeholders = manager.validate_template(req.template_path)

        if not valid:
            raise HTTPException(400, f"模板验证失败: {msg}")

        # 创建模板记录
        template = CapCutTemplate(
            template_uuid=str(uuid_lib.uuid4()),
            user_id=user.id,
            name=req.name,
            description=req.description,
            template_path=req.template_path,
            placeholders=json.dumps(placeholders.get("summary", {}), ensure_ascii=False),
            status='active'
        )

        db.add(template)
        db.commit()
        db.refresh(template)

        logger.info(f"[CapCut API] 创建模板成功: {template.template_uuid}")

        return {
            "code": 200,
            "data": {
                "template_uuid": template.template_uuid,
                "name": template.name,
                "placeholders": placeholders.get("summary", {}),
                "draft_info": placeholders.get("draft_info", {})
            },
            "message": msg
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CapCut API] 创建模板失败: {e}")
        db.rollback()
        raise HTTPException(500, f"创建模板失败: {str(e)}")


@router.get("/templates/{template_uuid}")
async def get_template(
    template_uuid: str,
    user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取模板详情"""
    template = db.query(CapCutTemplate).filter(
        CapCutTemplate.template_uuid == template_uuid,
        CapCutTemplate.user_id == user.id
    ).first()

    if not template:
        raise HTTPException(404, "模板不存在")

    return {
        "code": 200,
        "data": {
            "template_uuid": template.template_uuid,
            "name": template.name,
            "description": template.description,
            "template_path": template.template_path,
            "placeholders": json.loads(template.placeholders) if template.placeholders else {},
            "status": template.status,
            "created_time": template.created_time.isoformat() if template.created_time else None,
            "updated_time": template.updated_time.isoformat() if template.updated_time else None,
        }
    }


@router.put("/templates/{template_uuid}")
async def update_template(
    template_uuid: str,
    req: TemplateUpdateRequest,
    user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """更新模板"""
    template = db.query(CapCutTemplate).filter(
        CapCutTemplate.template_uuid == template_uuid,
        CapCutTemplate.user_id == user.id
    ).first()

    if not template:
        raise HTTPException(404, "模板不存在")

    try:
        if req.name is not None:
            template.name = req.name
        if req.description is not None:
            template.description = req.description
        if req.status is not None:
            template.status = req.status

        db.commit()

        return {"code": 200, "message": "更新成功"}

    except Exception as e:
        db.rollback()
        raise HTTPException(500, f"更新失败: {str(e)}")


@router.delete("/templates/{template_uuid}")
async def delete_template(
    template_uuid: str,
    user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """删除模板"""
    template = db.query(CapCutTemplate).filter(
        CapCutTemplate.template_uuid == template_uuid,
        CapCutTemplate.user_id == user.id
    ).first()

    if not template:
        raise HTTPException(404, "模板不存在")

    try:
        # 检查是否有关联任务
        task_count = db.query(CapCutTask).filter(
            CapCutTask.template_uuid == template_uuid
        ).count()

        if task_count > 0:
            raise HTTPException(400, f"模板有 {task_count} 个关联任务，无法删除")

        db.delete(template)
        db.commit()

        logger.info(f"[CapCut API] 删除模板: {template_uuid}")
        return {"code": 200, "message": "删除成功"}

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(500, f"删除失败: {str(e)}")


@router.post("/templates/validate")
async def validate_template(
    req: ValidateTemplateRequest,
    user: User = Depends(require_login)
):
    """验证模板有效性"""
    manager = TemplateManager()
    valid, msg, placeholders = manager.validate_template(req.template_path)

    return {
        "code": 200,
        "data": {
            "valid": valid,
            "message": msg,
            "placeholders": placeholders.get("summary", {}) if valid else {},
            "draft_info": placeholders.get("draft_info", {}) if valid else {}
        }
    }


@router.post("/templates/{template_uuid}/refresh")
async def refresh_template_placeholders(
    template_uuid: str,
    user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """刷新模板占位符"""
    template = db.query(CapCutTemplate).filter(
        CapCutTemplate.template_uuid == template_uuid,
        CapCutTemplate.user_id == user.id
    ).first()

    if not template:
        raise HTTPException(404, "模板不存在")

    manager = TemplateManager()
    valid, msg, placeholders = manager.validate_template(template.template_path)

    if not valid:
        raise HTTPException(400, f"模板验证失败: {msg}")

    template.placeholders = json.dumps(placeholders.get("summary", {}), ensure_ascii=False)
    db.commit()

    return {
        "code": 200,
        "data": {
            "placeholders": placeholders.get("summary", {})
        },
        "message": "刷新成功"
    }


# ==================== 任务管理API ====================

@router.get("/tasks")
async def list_tasks(
    page: int = 1,
    page_size: int = 20,
    status: Optional[str] = None,
    template_uuid: Optional[str] = None,
    user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取任务列表"""
    try:
        query = db.query(CapCutTask).filter(
            CapCutTask.user_id == user.id
        )

        if status:
            query = query.filter(CapCutTask.status == status)
        if template_uuid:
            query = query.filter(CapCutTask.template_uuid == template_uuid)

        total = query.count()
        tasks = query.order_by(CapCutTask.created_time.desc()) \
            .offset((page - 1) * page_size) \
            .limit(page_size) \
            .all()

        return {
            "code": 200,
            "data": {
                "total": total,
                "page": page,
                "page_size": page_size,
                "items": [
                    {
                        "task_uuid": t.task_uuid,
                        "name": t.name,
                        "template_uuid": t.template_uuid,
                        "status": t.status,
                        "output_draft_path": t.output_draft_path,
                        "error_reason": t.error_reason,
                        "bgm_enabled": t.bgm_enabled,
                        "created_time": t.created_time.isoformat() if t.created_time else None,
                        "updated_time": t.updated_time.isoformat() if t.updated_time else None,
                    }
                    for t in tasks
                ]
            }
        }
    except Exception as e:
        logger.error(f"[CapCut API] 获取任务列表失败: {e}")
        raise HTTPException(500, f"获取任务列表失败: {str(e)}")


@router.post("/tasks")
async def create_task(
    req: TaskCreateRequest,
    user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """创建任务"""
    try:
        # 验证模板存在
        template = db.query(CapCutTemplate).filter(
            CapCutTemplate.template_uuid == req.template_uuid
        ).first()

        if not template:
            raise HTTPException(404, "模板不存在")

        # 创建任务
        task = CapCutTask(
            task_uuid=str(uuid_lib.uuid4()),
            user_id=user.id,
            template_uuid=req.template_uuid,
            name=req.name,
            fill_data=json.dumps(req.fill_data, ensure_ascii=False) if req.fill_data else None,
            digital_human_task_uuid=req.digital_human_task_uuid,
            material_group_uuid=req.material_group_uuid,
            bgm_enabled=req.bgm_enabled or 'false',
            bgm_source=req.bgm_source,
            bgm_material_group_uuid=req.bgm_material_group_uuid,
            bgm_custom_path=req.bgm_custom_path,
            bgm_volume=req.bgm_volume or 0.5,
            status='new'
        )

        db.add(task)
        db.commit()
        db.refresh(task)

        logger.info(f"[CapCut API] 创建任务成功: {task.task_uuid}")

        return {
            "code": 200,
            "data": {
                "task_uuid": task.task_uuid,
                "name": task.name,
                "status": task.status
            },
            "message": "任务创建成功"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CapCut API] 创建任务失败: {e}")
        db.rollback()
        raise HTTPException(500, f"创建任务失败: {str(e)}")


@router.get("/tasks/{task_uuid}")
async def get_task(
    task_uuid: str,
    user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取任务详情"""
    task = db.query(CapCutTask).filter(
        CapCutTask.task_uuid == task_uuid,
        CapCutTask.user_id == user.id
    ).first()

    if not task:
        raise HTTPException(404, "任务不存在")

    return {
        "code": 200,
        "data": {
            "task_uuid": task.task_uuid,
            "name": task.name,
            "template_uuid": task.template_uuid,
            "fill_data": json.loads(task.fill_data) if task.fill_data else {},
            "digital_human_task_uuid": task.digital_human_task_uuid,
            "material_group_uuid": task.material_group_uuid,
            "bgm_enabled": task.bgm_enabled,
            "bgm_source": task.bgm_source,
            "bgm_material_group_uuid": task.bgm_material_group_uuid,
            "bgm_custom_path": task.bgm_custom_path,
            "bgm_volume": task.bgm_volume,
            "output_draft_path": task.output_draft_path,
            "status": task.status,
            "error_reason": task.error_reason,
            "created_time": task.created_time.isoformat() if task.created_time else None,
            "updated_time": task.updated_time.isoformat() if task.updated_time else None,
        }
    }


@router.put("/tasks/{task_uuid}")
async def update_task(
    task_uuid: str,
    req: TaskUpdateRequest,
    user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """更新任务"""
    task = db.query(CapCutTask).filter(
        CapCutTask.task_uuid == task_uuid,
        CapCutTask.user_id == user.id
    ).first()

    if not task:
        raise HTTPException(404, "任务不存在")

    if task.status not in ['new', 'failed']:
        raise HTTPException(400, "只能修改新建或失败的任务")

    try:
        if req.name is not None:
            task.name = req.name
        if req.fill_data is not None:
            task.fill_data = json.dumps(req.fill_data, ensure_ascii=False)
        if req.bgm_enabled is not None:
            task.bgm_enabled = req.bgm_enabled
        if req.bgm_source is not None:
            task.bgm_source = req.bgm_source
        if req.bgm_custom_path is not None:
            task.bgm_custom_path = req.bgm_custom_path
        if req.bgm_volume is not None:
            task.bgm_volume = req.bgm_volume

        db.commit()

        return {"code": 200, "message": "更新成功"}

    except Exception as e:
        db.rollback()
        raise HTTPException(500, f"更新失败: {str(e)}")


@router.delete("/tasks/{task_uuid}")
async def delete_task(
    task_uuid: str,
    user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """删除任务"""
    task = db.query(CapCutTask).filter(
        CapCutTask.task_uuid == task_uuid,
        CapCutTask.user_id == user.id
    ).first()

    if not task:
        raise HTTPException(404, "任务不存在")

    if task.status == 'processing':
        raise HTTPException(400, "处理中的任务无法删除")

    try:
        db.delete(task)
        db.commit()

        logger.info(f"[CapCut API] 删除任务: {task_uuid}")
        return {"code": 200, "message": "删除成功"}

    except Exception as e:
        db.rollback()
        raise HTTPException(500, f"删除失败: {str(e)}")


@router.post("/tasks/{task_uuid}/generate")
async def generate_task(
    task_uuid: str,
    user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """生成草稿（异步执行）"""
    task = db.query(CapCutTask).filter(
        CapCutTask.task_uuid == task_uuid,
        CapCutTask.user_id == user.id
    ).first()

    if not task:
        raise HTTPException(404, "任务不存在")

    if task.status not in ['new', 'failed']:
        raise HTTPException(400, f"任务状态不允许生成: {task.status}")

    # 提交到线程池
    success = submit_capcut_task(task_uuid)

    if success:
        return {
            "code": 200,
            "message": "任务已提交，正在生成草稿",
            "data": {"task_uuid": task_uuid}
        }
    else:
        raise HTTPException(500, "任务提交失败")


@router.get("/tasks/{task_uuid}/status")
async def get_task_status_api(
    task_uuid: str,
    user: User = Depends(require_login)
):
    """获取任务状态"""
    status_info = get_task_status(task_uuid)

    if status_info.get("error"):
        raise HTTPException(404, status_info["error"])

    return {
        "code": 200,
        "data": status_info
    }


@router.post("/tasks/{task_uuid}/cancel")
async def cancel_task_api(
    task_uuid: str,
    user: User = Depends(require_login)
):
    """取消任务"""
    success = cancel_task(task_uuid)

    if success:
        return {"code": 200, "message": "任务已取消"}
    else:
        raise HTTPException(400, "无法取消任务（可能已开始处理）")


@router.post("/tasks/{task_uuid}/retry")
async def retry_task(
    task_uuid: str,
    user: User = Depends(require_login)
):
    """重试失败的任务"""
    success = retry_failed_task(task_uuid)

    if success:
        return {"code": 200, "message": "任务已重新提交"}
    else:
        raise HTTPException(400, "无法重试任务（状态不是失败）")


# ==================== 辅助API ====================

@router.get("/digital-human-videos")
async def list_digital_human_videos(
    user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取可用的数字人视频列表（用于关联）"""
    try:
        videos = db.query(GroupedMixVideo).filter(
            GroupedMixVideo.user_id == user.id,
            GroupedMixVideo.status == 'completed'
        ).order_by(GroupedMixVideo.created_time.desc()).limit(100).all()

        return {
            "code": 200,
            "data": [
                {
                    "task_uuid": v.task_uuid,
                    "name": v.name or f"视频_{v.id}",
                    "output_path": v.output_path,
                    "created_time": v.created_time.isoformat() if v.created_time else None
                }
                for v in videos
            ]
        }
    except Exception as e:
        logger.error(f"[CapCut API] 获取数字人视频失败: {e}")
        raise HTTPException(500, f"获取失败: {str(e)}")


@router.get("/material-groups")
async def list_material_groups(
    category: Optional[str] = None,
    user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取素材分组列表（用于关联）"""
    try:
        query = db.query(Group).filter(
            Group.user_id == user.id
        )

        if category:
            query = query.filter(Group.category == category)

        groups = query.order_by(Group.created_time.desc()).all()

        return {
            "code": 200,
            "data": [
                {
                    "group_uuid": g.group_uuid,
                    "name": g.name,
                    "category": g.category,
                    "created_time": g.created_time.isoformat() if g.created_time else None
                }
                for g in groups
            ]
        }
    except Exception as e:
        logger.error(f"[CapCut API] 获取素材分组失败: {e}")
        raise HTTPException(500, f"获取失败: {str(e)}")


@router.get("/capcut-drafts")
async def list_capcut_drafts(
    user: User = Depends(require_login)
):
    """列出本地CapCut草稿"""
    try:
        manager = TemplateManager()
        drafts = manager.list_available_drafts()

        return {
            "code": 200,
            "data": drafts
        }
    except Exception as e:
        logger.error(f"[CapCut API] 获取草稿列表失败: {e}")
        raise HTTPException(500, f"获取失败: {str(e)}")


@router.post("/open-folder")
async def open_folder(
    path: str,
    user: User = Depends(require_login)
):
    """打开文件夹（返回路径，前端处理）"""
    if not os.path.exists(path):
        raise HTTPException(404, "路径不存在")

    return {
        "code": 200,
        "data": {
            "path": os.path.abspath(path),
            "exists": True
        }
    }
