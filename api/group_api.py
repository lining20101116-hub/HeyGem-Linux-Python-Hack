"""
分组管理API模块
包含分组及相关功能的增删改查
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional
import json
import os

from database import (
    get_db_session, User,
    get_groups_by_user, get_all_groups, get_groups_count_by_user, get_all_groups_count,
    create_group, get_group_by_uuid, update_group, delete_group,
    get_grouped_digital_humans_by_user, get_all_grouped_digital_humans, get_grouped_digital_humans_count_by_user, get_all_grouped_digital_humans_count,
    create_grouped_digital_human, get_grouped_digital_human_by_uuid, update_grouped_digital_human_order, delete_grouped_digital_human,
    get_grouped_tasks_by_user, get_all_grouped_tasks, get_grouped_tasks_count_by_user, get_all_grouped_tasks_count,
    create_grouped_task, get_grouped_task_by_uuid, update_grouped_task, update_grouped_task_status, delete_grouped_task,
    get_grouped_materials_by_user, get_all_grouped_materials, get_grouped_materials_count_by_user, get_all_grouped_materials_count,
    create_grouped_material, get_grouped_material_by_uuid, update_grouped_material, delete_grouped_material,
    get_grouped_mix_videos_by_user, get_all_grouped_mix_videos, get_grouped_mix_videos_count_by_user, get_all_grouped_mix_videos_count,
    create_grouped_mix_video, get_grouped_mix_video_by_uuid, update_grouped_mix_video_status, delete_grouped_mix_video,
    get_model_by_uuid, get_video_model_by_uuid  # 添加两个模型查询函数
)
from auth import require_login, require_admin

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(prefix="/api", tags=["分组管理"])

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()

class GroupCreateRequest(BaseModel):
    name: str = Field(..., description="分组名称")
    category: str = Field(..., description="分组类别：digital_human、material")

class GroupUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, description="分组名称")
    category: Optional[str] = Field(None, description="分组类别：digital_human、material")

class GroupedDigitalHumanCreateRequest(BaseModel):
    name: str = Field(..., description="数字人名称")
    group_uuid: str = Field(..., description="分组UUID")
    video_model_uuid: str = Field(..., description="视频形象UUID")
    order_index: int = Field(default=0, description="排序索引")

class GroupedDigitalHumanUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, description="数字人名称")
    order_index: Optional[int] = Field(None, description="排序索引")

class GroupedDigitalHumanUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, description="数字人名称")
    order_index: Optional[int] = Field(None, description="排序索引")

class GroupedTaskCreateRequest(BaseModel):
    name: str = Field(..., description="任务名称")  # 修改为name，与前端一致
    group_uuid: str = Field(..., description="分组UUID")
    model_uuid: Optional[str] = Field(None, description="声音模型UUID")  # 修改为model_uuid，与前端一致
    content: Optional[str] = Field(None, description="任务内容")
    digital_human_count: int = Field(1, description="数字人数量")  # 添加数字人数量字段
    digital_human_order: str = Field("sequential", description="数字人出镜顺序：sequential、reverse、random、custom")  # 添加顺序字段
    custom_order: Optional[str] = Field(None, description="自定义顺序，如'1,3,2'")  # 添加自定义顺序字段

class GroupedTaskUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, description="任务名称")
    group_uuid: Optional[str] = Field(None, description="分组UUID")
    model_uuid: Optional[str] = Field(None, description="声音模型UUID")
    content: Optional[str] = Field(None, description="任务内容")
    digital_human_count: Optional[int] = Field(None, description="数字人数量")
    digital_human_order: Optional[str] = Field(None, description="数字人出镜顺序")
    custom_order: Optional[str] = Field(None, description="自定义顺序")

class GroupedMaterialCreateRequest(BaseModel):
    name: str = Field(..., description="分组素材名称")
    group_uuid: str = Field(..., description="分组UUID")
    material_uuid: str = Field(..., description="素材UUID")
    order_index: int = Field(default=0, description="排序索引")

class GroupedMaterialUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, description="分组素材名称")
    order_index: Optional[int] = Field(None, description="排序索引")

class GroupedMixVideoCreateRequest(BaseModel):
    name: str = Field(..., description="分组混剪名称")
    grouped_task_uuid: str = Field(..., description="分组任务UUID")
    material_group_uuid: str = Field(..., description="素材分组UUID")
    material_order: str = Field(..., description="素材合成顺序：random、sequential、reverse、custom")
    custom_material_order: Optional[str] = Field(None, description="自定义素材顺序")
    material_ratio: str = Field(..., description="素材占用比例，0-1之间的一位小数")
    wanggan_template: Optional[str] = Field(None, description="网感模板")
    use_kaipai: Optional[str] = Field('false', description="是否使用开拍模板：true、false")
    kaipai_recipe_id: Optional[str] = Field(None, description="开拍模板ID")

class GroupedMixVideoUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, description="分组混剪名称")
    grouped_task_uuid: Optional[str] = Field(None, description="分组任务UUID")
    material_group_uuid: Optional[str] = Field(None, description="素材分组UUID")
    material_order: Optional[str] = Field(None, description="素材合成顺序：random、sequential、reverse、custom")
    custom_material_order: Optional[str] = Field(None, description="自定义素材顺序")
    material_ratio: Optional[str] = Field(None, description="素材占用比例，0-1之间的一位小数")
    wanggan_template: Optional[str] = Field(None, description="网感模板")
    use_kaipai: Optional[str] = Field(None, description="是否使用开拍模板：true、false")
    kaipai_recipe_id: Optional[str] = Field(None, description="开拍模板ID")

# 分组管理API
@router.get("/groups")
async def get_groups_api(
    skip: int = 0,
    limit: int = 50,
    category: Optional[str] = None,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取分组列表"""
    if current_user.is_admin():
        groups = get_all_groups(db, category, skip, limit)
        total = get_all_groups_count(db, category)
    else:
        groups = get_groups_by_user(db, current_user.id, category, skip, limit)
        total = get_groups_count_by_user(db, current_user.id, category)

    return {
        "code": 200,
        "data": [
            {
                "id": group.id,
                "name": group.name,
                "group_uuid": group.group_uuid,
                "category": group.category,
                "created_time": group.created_time.isoformat(),
                "updated_time": group.updated_time.isoformat(),
                "owner": group.owner.nickname if current_user.is_admin() else None
            }
            for group in groups
        ],
        "pagination": {
            "total": total,
            "skip": skip,
            "limit": limit,
            "has_more": skip + limit < total
        }
    }

@router.post("/groups")
async def create_group_api(
    request: GroupCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """创建分组"""
    try:
        group = create_group(db, current_user.id, request.name, request.category)
        return {
            "code": 200,
            "msg": "分组创建成功",
            "data": {
                "id": group.id,
                "name": group.name,
                "group_uuid": group.group_uuid,
                "category": group.category
            }
        }
    except ValueError as e:
        # 处理重复名称错误
        logger.warning(f"创建分组失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"创建分组失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建失败: {str(e)}"
        )

@router.put("/groups/{group_uuid}")
async def update_group_api(
    group_uuid: str,
    request: GroupUpdateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """更新分组"""
    try:
        group = get_group_by_uuid(db, group_uuid)
        if not group:
            raise HTTPException(status_code=404, detail="分组不存在")

        # 检查权限
        if not current_user.is_admin() and group.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此分组")

        updated_group = update_group(db, group_uuid, request.name)
        if not updated_group:
            raise HTTPException(status_code=404, detail="分组不存在")

        return {
            "code": 200,
            "msg": "分组更新成功",
            "data": {
                "id": updated_group.id,
                "name": updated_group.name,
                "group_uuid": updated_group.group_uuid,
                "category": updated_group.category
            }
        }
    except ValueError as e:
        # 处理重复名称错误
        logger.warning(f"更新分组失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新分组失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新失败: {str(e)}"
        )

@router.delete("/groups/{group_uuid}")
async def delete_group_api(
    group_uuid: str,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """删除分组"""
    try:
        group = get_group_by_uuid(db, group_uuid)
        if not group:
            raise HTTPException(status_code=404, detail="分组不存在")

        # 检查权限
        if not current_user.is_admin() and group.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此分组")

        success = delete_group(db, group_uuid)
        if not success:
            raise HTTPException(status_code=404, detail="分组不存在")

        return {
            "code": 200,
            "msg": "分组删除成功"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除分组失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除失败: {str(e)}"
        )

# 分组数字人管理API
@router.get("/grouped_digital_humans")
async def get_grouped_digital_humans_api(
    skip: int = 0,
    limit: int = 50,
    group_uuid: str = None,  # 添加group_uuid参数
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取分组数字人列表"""
    if current_user.is_admin():
        grouped_humans = get_all_grouped_digital_humans(db, group_uuid=group_uuid, skip=skip, limit=limit)
        total = get_all_grouped_digital_humans_count(db, group_uuid=group_uuid)
    else:
        grouped_humans = get_grouped_digital_humans_by_user(db, current_user.id, group_uuid=group_uuid, skip=skip, limit=limit)
        total = get_grouped_digital_humans_count_by_user(db, current_user.id, group_uuid=group_uuid)

    return {
        "code": 200,
        "data": [
            {
                "id": gh.id,
                "name": gh.name,
                "grouped_human_uuid": gh.grouped_human_uuid,
                "group_name": gh.group.name if gh.group else None,
                "video_model_name": gh.video_model.model_name if gh.video_model else None,
                "order_index": gh.order_index,
                "created_time": gh.created_time.isoformat(),
                "owner": gh.group.owner.nickname if current_user.is_admin() and gh.group and gh.group.owner else None
            }
            for gh in grouped_humans
        ],
        "pagination": {
            "total": total,
            "skip": skip,
            "limit": limit,
            "has_more": skip + limit < total
        }
    }

@router.post("/grouped_digital_humans")
async def create_grouped_digital_human_api(
    request: GroupedDigitalHumanCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """创建分组数字人"""
    try:
        # 检查分组是否存在
        group = get_group_by_uuid(db, request.group_uuid)
        if not group:
            raise HTTPException(status_code=404, detail="分组不存在")
        
        # 权限检查
        if not current_user.is_admin() and group.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限在此分组添加数字人")
        
        # 检查视频形象是否存在
        video_model = get_video_model_by_uuid(db, request.video_model_uuid)
        if not video_model:
            raise HTTPException(status_code=404, detail="视频形象不存在")
        
        # 检查视频形象权限
        if not current_user.is_admin() and video_model.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限使用此视频形象")
        
        grouped_human = create_grouped_digital_human(
            db, current_user.id, request.name, request.group_uuid, request.video_model_uuid
        )
        return {
            "code": 200,
            "msg": "分组数字人创建成功",
            "data": {
                "id": grouped_human.id,
                "name": grouped_human.name,
                "grouped_human_uuid": grouped_human.grouped_human_uuid,
                "order_index": grouped_human.order_index
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建分组数字人失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建失败: {str(e)}"
        )

@router.put("/grouped_digital_humans/{grouped_human_uuid}")
async def update_grouped_digital_human_api(
    grouped_human_uuid: str,
    request: GroupedDigitalHumanUpdateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """更新分组数字人排序"""
    try:
        grouped_human = get_grouped_digital_human_by_uuid(db, grouped_human_uuid)
        if not grouped_human:
            raise HTTPException(status_code=404, detail="分组数字人不存在")

        # 检查权限
        if not current_user.is_admin() and grouped_human.group.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此分组数字人")

        updated_grouped_human = update_grouped_digital_human_order(db, grouped_human_uuid, request.order_index)
        if not updated_grouped_human:
            raise HTTPException(status_code=404, detail="分组数字人不存在")

        return {
            "code": 200,
            "msg": "分组数字人更新成功"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新分组数字人失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新失败: {str(e)}"
        )

@router.delete("/grouped_digital_humans/{grouped_human_uuid}")
async def delete_grouped_digital_human_api(
    grouped_human_uuid: str,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """删除分组数字人"""
    try:
        grouped_human = get_grouped_digital_human_by_uuid(db, grouped_human_uuid)
        if not grouped_human:
            raise HTTPException(status_code=404, detail="分组数字人不存在")

        # 检查权限
        if not current_user.is_admin() and grouped_human.group.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此分组数字人")

        success = delete_grouped_digital_human(db, grouped_human_uuid)
        if not success:
            raise HTTPException(status_code=404, detail="分组数字人不存在")

        return {
            "code": 200,
            "msg": "分组数字人删除成功"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除分组数字人失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除失败: {str(e)}"
        )

# 分组任务管理API
@router.get("/grouped_tasks")
async def get_grouped_tasks_api(
    skip: int = 0,
    limit: int = 50,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取分组任务列表"""
    if current_user.is_admin():
        grouped_tasks = get_all_grouped_tasks(db, group_uuid=None, skip=skip, limit=limit)
        total = get_all_grouped_tasks_count(db, group_uuid=None)
    else:
        grouped_tasks = get_grouped_tasks_by_user(db, current_user.id, group_uuid=None, skip=skip, limit=limit)
        total = get_grouped_tasks_count_by_user(db, current_user.id, group_uuid=None)

    return {
        "code": 200,
        "data": [
            {
                "id": gt.id,
                "grouped_task_uuid": gt.grouped_task_uuid,
                "name": gt.name,  # 统一使用name
                "task_name": gt.name,  # 保持向后兼容
                "content": gt.content,
                "status": gt.status,  # 统一使用status
                "task_status": gt.status,  # 保持向后兼容
                "digital_human_count": gt.digital_human_count,  # 添加数字人数量
                "digital_human_order": gt.digital_human_order,  # 添加出镜顺序
                "custom_order": gt.custom_order,  # 添加自定义顺序
                "group_name": gt.group.name if gt.group else None,
                "group_uuid": gt.group_uuid,  # 添加分组UUID
                "model_name": gt.model.model_name if gt.model else None,
                "model_uuid": gt.model_uuid,  # 添加模型UUID
                "download_url": gt.download_url,  # 添加下载链接
                "error_reason": gt.error_reason,  # 添加错误原因
                "created_time": gt.created_time.isoformat(),
                "updated_time": gt.updated_time.isoformat(),
                "owner": gt.group.owner.nickname if current_user.is_admin() and gt.group and gt.group.owner else None
            }
            for gt in grouped_tasks
        ],
        "pagination": {
            "total": total,
            "skip": skip,
            "limit": limit,
            "has_more": skip + limit < total
        }
    }

@router.post("/grouped_tasks")
async def create_grouped_task_api(
    request: GroupedTaskCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """创建分组任务"""
    try:
        # 规范化空字符串为 None，避免外键约束报错
        if request.model_uuid is not None and isinstance(request.model_uuid, str):
            if request.model_uuid.strip() == "":
                request.model_uuid = None

        # 检查分组是否存在
        group = get_group_by_uuid(db, request.group_uuid)
        if not group:
            raise HTTPException(status_code=404, detail="分组不存在")
        
        # 权限检查
        if not current_user.is_admin() and group.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限在此分组创建任务")
        
        # 检查声音模型（如果指定）
        if request.model_uuid:
            model = get_model_by_uuid(db, request.model_uuid)
            if not model:
                raise HTTPException(status_code=404, detail="声音模型不存在")
            
            # 检查模型权限
            if not current_user.is_admin() and model.user_id != current_user.id:
                raise HTTPException(status_code=403, detail="无权限使用此声音模型")
        
        # 验证数字人数量
        if request.digital_human_count < 1 or request.digital_human_count > 10:
            raise HTTPException(status_code=400, detail="数字人数量必须在1-10之间")
        
        # 验证自定义顺序（如果指定）
        if request.digital_human_order == 'custom':
            if not request.custom_order:
                raise HTTPException(status_code=400, detail="选择自定义顺序时必须提供顺序设置")
            
            # 验证自定义顺序格式
            try:
                order_nums = [int(x.strip()) for x in request.custom_order.split(',')]
                if len(order_nums) != request.digital_human_count:
                    raise HTTPException(status_code=400, detail="自定义顺序数量必须与数字人数量一致")
                if set(order_nums) != set(range(1, request.digital_human_count + 1)):
                    raise HTTPException(status_code=400, detail="自定义顺序必须包含1到数字人数量的所有数字")
            except ValueError:
                raise HTTPException(status_code=400, detail="自定义顺序格式错误，请使用逗号分隔的数字")
        
        grouped_task = create_grouped_task(
            db, current_user.id, request.name, request.group_uuid, request.model_uuid, request.content,
            request.digital_human_count, request.digital_human_order, request.custom_order
        )
        return {
            "code": 200,
            "msg": "分组任务创建成功",
            "data": {
                "id": grouped_task.id,
                "grouped_task_uuid": grouped_task.grouped_task_uuid,
                "task_name": grouped_task.name
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建分组任务失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建失败: {str(e)}"
        )

@router.put("/grouped_tasks/{grouped_task_uuid}")
async def update_grouped_task_api(
    grouped_task_uuid: str,
    request: GroupedTaskUpdateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """更新分组任务"""
    try:
        # 规范化空字符串为 None，允许清空模型或避免外键约束
        if request.model_uuid is not None and isinstance(request.model_uuid, str):
            if request.model_uuid.strip() == "":
                request.model_uuid = None

        # 检查任务是否存在
        grouped_task = get_grouped_task_by_uuid(db, grouped_task_uuid)
        if not grouped_task:
            raise HTTPException(status_code=404, detail="分组任务不存在")
        
        # 检查权限
        if not current_user.is_admin() and grouped_task.group.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此分组任务")
        
        # 只允许编辑状态为new的任务
        if grouped_task.status != 'new':
            raise HTTPException(status_code=400, detail="只能编辑新建状态的任务")
        
        # 验证分组（如果有更新）
        if request.group_uuid:
            group = get_group_by_uuid(db, request.group_uuid)
            if not group:
                raise HTTPException(status_code=404, detail="分组不存在")
            if not current_user.is_admin() and group.user_id != current_user.id:
                raise HTTPException(status_code=403, detail="无权限使用此分组")
        
        # 验证声音模型（如果有更新）
        if request.model_uuid:
            model = get_model_by_uuid(db, request.model_uuid)
            if not model:
                raise HTTPException(status_code=404, detail="声音模型不存在")
            if not current_user.is_admin() and model.user_id != current_user.id:
                raise HTTPException(status_code=403, detail="无权限使用此声音模型")
        
        # 验证数字人数量
        if request.digital_human_count is not None:
            if request.digital_human_count < 1 or request.digital_human_count > 10:
                raise HTTPException(status_code=400, detail="数字人数量必须在1-10之间")
        
        # 验证自定义顺序
        if request.digital_human_order == 'custom':
            if not request.custom_order:
                raise HTTPException(status_code=400, detail="选择自定义顺序时必须提供顺序设置")
            
            # 验证自定义顺序格式
            try:
                order_nums = [int(x.strip()) for x in request.custom_order.split(',')]
                count = request.digital_human_count or grouped_task.digital_human_count
                if len(order_nums) != count:
                    raise HTTPException(status_code=400, detail="自定义顺序数量必须与数字人数量一致")
                if set(order_nums) != set(range(1, count + 1)):
                    raise HTTPException(status_code=400, detail="自定义顺序必须包含1到数字人数量的所有数字")
            except ValueError:
                raise HTTPException(status_code=400, detail="自定义顺序格式错误，请使用逗号分隔的数字")
        
        # 更新任务
        updated_task = update_grouped_task(
            db, grouped_task_uuid, 
            name=request.name,
            group_uuid=request.group_uuid,
            model_uuid=request.model_uuid,
            content=request.content,
            digital_human_count=request.digital_human_count,
            digital_human_order=request.digital_human_order,
            custom_order=request.custom_order
        )
        
        return {
            "code": 200,
            "msg": "分组任务更新成功",
            "data": {
                "id": updated_task.id,
                "grouped_task_uuid": updated_task.grouped_task_uuid,
                "name": updated_task.name
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新分组任务失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新失败: {str(e)}"
        )

@router.post("/grouped_tasks/{grouped_task_uuid}/synthesis")
async def start_grouped_task_synthesis_api(
    grouped_task_uuid: str,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """开始分组任务合成"""
    try:
        # 检查任务是否存在
        grouped_task = get_grouped_task_by_uuid(db, grouped_task_uuid)
        if not grouped_task:
            raise HTTPException(status_code=404, detail="分组任务不存在")
        
        # 检查权限
        if not current_user.is_admin() and grouped_task.group.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此分组任务")
        
        # 只允许合成状态为new的任务
        if grouped_task.status != 'new' and grouped_task.status != 'failed':
            raise HTTPException(status_code=400, detail="只能合成新建状态或失败状态的任务")
        
        # 检查任务内容
        if not grouped_task.content or not grouped_task.content.strip():
            raise HTTPException(status_code=400, detail="任务内容不能为空")
        
        # 检查分组中是否有数字人
        from database import get_grouped_digital_humans_by_user, get_all_grouped_digital_humans
        if current_user.is_admin():
            humans = get_all_grouped_digital_humans(db, group_uuid=grouped_task.group_uuid, limit=1000)
        else:
            humans = get_grouped_digital_humans_by_user(db, current_user.id, group_uuid=grouped_task.group_uuid, limit=1000)
        
        if len(humans) == 0:
            raise HTTPException(status_code=400, detail="分组中没有数字人，无法进行合成")
        
        if grouped_task.digital_human_count > len(humans):
            raise HTTPException(status_code=400, detail=f"分组中只有{len(humans)}个数字人，无法使用{grouped_task.digital_human_count}个数字人")
        
        # 启动分组任务合成处理
        try:
            from grouped_task_processor import get_grouped_task_processor
            processor = get_grouped_task_processor()
            
            # 在后台启动处理
            future = processor.start_background_processing(grouped_task_uuid)
            
            logger.info(f"分组任务合成已启动: {grouped_task_uuid}, 用户: {current_user.id}")
            
            return {
                "code": 200,
                "msg": "分组任务合成已启动，请稍后查看进度",
                "data": {
                    "grouped_task_uuid": grouped_task_uuid,
                    "status": "processing",
                    "message": "任务已加入队列，正在后台处理中"
                }
            }
            
        except Exception as e:
            logger.error(f"启动分组任务合成失败: {str(e)}")
            # 恢复任务状态
            update_grouped_task_status(db, grouped_task_uuid, 'new', f"启动合成失败: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"启动合成失败: {str(e)}"
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启动分组任务合成失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"启动合成失败: {str(e)}"
        )

@router.get("/grouped_tasks/{grouped_task_uuid}/progress")
async def get_grouped_task_progress_api(
    grouped_task_uuid: str,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取分组任务合成进度"""
    try:
        # 检查任务是否存在
        grouped_task = get_grouped_task_by_uuid(db, grouped_task_uuid)
        if not grouped_task:
            raise HTTPException(status_code=404, detail="分组任务不存在")
        
        # 检查权限
        if not current_user.is_admin() and grouped_task.group.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限查看此分组任务")
        
        # 从任务管理器获取详细进度
        try:
            from grouped_task_manager import get_grouped_task_manager
            task_manager = get_grouped_task_manager()
            task_data = task_manager.get_task(grouped_task_uuid)
            
            if task_data:
                return {
                    "code": 200,
                    "data": {
                        "grouped_task_uuid": grouped_task_uuid,
                        "status": task_data.get('status', grouped_task.status),
                        "current_step": task_data.get('current_step', 'unknown'),
                        "progress": task_data.get('progress', 0),
                        "segments_count": len(task_data.get('segments', [])),
                        "audio_tasks_count": len(task_data.get('audio_tasks', [])),
                        "video_tasks_count": len(task_data.get('video_tasks', [])),
                        "error_reason": task_data.get('error_reason'),
                        "created_at": task_data.get('created_at'),
                        "updated_at": task_data.get('updated_at')
                    }
                }
            else:
                # 如果任务管理器中没有数据，返回数据库中的基本信息
                return {
                    "code": 200,
                    "data": {
                        "grouped_task_uuid": grouped_task_uuid,
                        "status": grouped_task.status,
                        "current_step": "unknown",
                        "progress": 100 if grouped_task.status == 'completed' else 0,
                        "error_reason": grouped_task.error_reason,
                        "download_url": grouped_task.download_url
                    }
                }
                
        except Exception as e:
            logger.warning(f"从任务管理器获取进度失败，使用数据库数据: {str(e)}")
            return {
                "code": 200,
                "data": {
                    "grouped_task_uuid": grouped_task_uuid,
                    "status": grouped_task.status,
                    "current_step": "unknown",
                    "progress": 100 if grouped_task.status == 'completed' else 0,
                    "error_reason": grouped_task.error_reason,
                    "download_url": grouped_task.download_url
                }
            }
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取分组任务进度失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取进度失败: {str(e)}"
        )

@router.get("/grouped_tasks/{grouped_task_uuid}/download")
async def download_grouped_task_video_api(
    grouped_task_uuid: str,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """下载分组任务合成的视频文件"""
    try:
        # 检查任务是否存在
        grouped_task = get_grouped_task_by_uuid(db, grouped_task_uuid)
        if not grouped_task:
            raise HTTPException(status_code=404, detail="分组任务不存在")
        
        # 检查权限
        if not current_user.is_admin() and grouped_task.group.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限下载此分组任务")
        
        # 检查任务状态
        if grouped_task.status != 'completed':
            raise HTTPException(status_code=400, detail="任务尚未完成，无法下载")
        
        # 获取视频文件路径
        video_path = None
        if grouped_task.ext_json:
            try:
                ext_data = json.loads(grouped_task.ext_json)
                video_path = ext_data.get('final_video_path')
            except json.JSONDecodeError:
                logger.error(f"解析ext_json失败: {grouped_task.ext_json}")
        
        if not video_path or not os.path.exists(video_path):
            raise HTTPException(status_code=404, detail="视频文件不存在")
        
        # 返回文件下载响应
        from fastapi.responses import FileResponse
        filename = f"grouped_task_{grouped_task.name}.mp4"
        return FileResponse(
            path=video_path,
            filename=filename,
            media_type="video/mp4"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"下载分组任务视频失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"下载失败: {str(e)}"
        )

@router.delete("/grouped_tasks/{grouped_task_uuid}")
async def delete_grouped_task_api(
    grouped_task_uuid: str,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """删除分组任务"""
    try:
        grouped_task = get_grouped_task_by_uuid(db, grouped_task_uuid)
        if not grouped_task:
            raise HTTPException(status_code=404, detail="分组任务不存在")

        # 检查权限
        if not current_user.is_admin() and grouped_task.group.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此分组任务")

        success = delete_grouped_task(db, grouped_task_uuid)
        if not success:
            raise HTTPException(status_code=404, detail="分组任务不存在")

        return {
            "code": 200,
            "msg": "分组任务删除成功"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除分组任务失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除失败: {str(e)}"
        )

# 分组素材管理API
@router.get("/grouped_materials")
async def get_grouped_materials_api(
    skip: int = 0,
    limit: int = 50,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取分组素材列表"""
    if current_user.is_admin():
        grouped_materials = get_all_grouped_materials(db, group_uuid=None, skip=skip, limit=limit)
        total = get_all_grouped_materials_count(db, group_uuid=None)
    else:
        grouped_materials = get_grouped_materials_by_user(db, current_user.id, group_uuid=None, skip=skip, limit=limit)
        total = get_grouped_materials_count_by_user(db, current_user.id, group_uuid=None)

    return {
        "code": 200,
        "data": [
            {
                "id": gm.id,
                "name": gm.name,
                "grouped_material_uuid": gm.grouped_material_uuid,
                "group_name": gm.group.name if gm.group else None,
                "material_name": gm.material.file_name if gm.material else None,
                "order_index": gm.order_index,
                "created_time": gm.created_time.isoformat(),
                "owner": gm.group.owner.nickname if current_user.is_admin() and gm.group and gm.group.owner else None
            }
            for gm in grouped_materials
        ],
        "pagination": {
            "total": total,
            "skip": skip,
            "limit": limit,
            "has_more": skip + limit < total
        }
    }

@router.post("/grouped_materials")
async def create_grouped_material_api(
    request: GroupedMaterialCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """创建分组素材"""
    try:
        grouped_material = create_grouped_material(db, current_user.id, request.name, request.group_uuid, request.material_uuid)
        return {
            "code": 200,
            "msg": "分组素材创建成功",
            "data": {
                "id": grouped_material.id,
                "grouped_material_uuid": grouped_material.grouped_material_uuid
            }
        }
    except Exception as e:
        logger.error(f"创建分组素材失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建失败: {str(e)}"
        )

@router.delete("/grouped_materials/{grouped_material_uuid}")
async def delete_grouped_material_api(
    grouped_material_uuid: str,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """删除分组素材"""
    try:
        grouped_material = get_grouped_material_by_uuid(db, grouped_material_uuid)
        if not grouped_material:
            raise HTTPException(status_code=404, detail="分组素材不存在")

        # 检查权限
        if not current_user.is_admin() and grouped_material.group.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此分组素材")

        success = delete_grouped_material(db, grouped_material_uuid)
        if not success:
            raise HTTPException(status_code=404, detail="分组素材不存在")

        return {
            "code": 200,
            "msg": "分组素材删除成功"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除分组素材失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除失败: {str(e)}"
        )

@router.put("/grouped_materials/{grouped_material_uuid}")
async def update_grouped_material_api(
    grouped_material_uuid: str,
    request: GroupedMaterialUpdateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """更新分组素材"""
    try:
        grouped_material = get_grouped_material_by_uuid(db, grouped_material_uuid)
        if not grouped_material:
            raise HTTPException(status_code=404, detail="分组素材不存在")

        # 检查权限
        if not current_user.is_admin() and grouped_material.group.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此分组素材")

        success = update_grouped_material(db, grouped_material_uuid, request.name, request.order_index)
        if not success:
            raise HTTPException(status_code=404, detail="分组素材不存在")

        return {
            "code": 200,
            "msg": "分组素材更新成功"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新分组素材失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新失败: {str(e)}"
        )

# 分组混剪管理API
@router.get("/grouped_mix_videos")
async def get_grouped_mix_videos_api(
    skip: int = 0,
    limit: int = 50,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取分组混剪列表"""
    if current_user.is_admin():
        grouped_mix_videos = get_all_grouped_mix_videos(db, skip=skip, limit=limit)
        total = get_all_grouped_mix_videos_count(db)
    else:
        grouped_mix_videos = get_grouped_mix_videos_by_user(db, current_user.id, skip=skip, limit=limit)
        total = get_grouped_mix_videos_count_by_user(db, current_user.id)

    return {
        "code": 200,
        "data": [
            {
                "id": gmv.id,
                "name": gmv.name,
                "grouped_mix_uuid": gmv.grouped_mix_uuid,
                "grouped_task_uuid": gmv.grouped_task_uuid,
                "grouped_task_name": gmv.grouped_task.name if gmv.grouped_task else None,
                "material_group_uuid": gmv.material_group_uuid,
                "material_group_name": gmv.material_group.name if gmv.material_group else None,
                "material_order": gmv.material_order,
                "custom_material_order": gmv.custom_material_order,
                "material_ratio": gmv.material_ratio,
                "wanggan_template": gmv.wanggan_template,
                "use_kaipai": gmv.use_kaipai,
                "kaipai_recipe_id": gmv.kaipai_recipe_id,
                "status": gmv.status,
                "output_file_path": gmv.output_file_path,
                "error_reason": gmv.error_reason,
                "created_time": gmv.created_time.isoformat(),
                "updated_time": gmv.updated_time.isoformat(),
                "owner": gmv.owner.nickname if current_user.is_admin() and gmv.owner else None
            }
            for gmv in grouped_mix_videos
        ],
        "pagination": {
            "total": total,
            "skip": skip,
            "limit": limit,
            "has_more": skip + limit < total
        }
    }

@router.post("/grouped_mix_videos")
async def create_grouped_mix_video_api(
    request: GroupedMixVideoCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """创建分组混剪"""
    try:
        # 检查分组任务是否存在
        from database import get_grouped_task_by_uuid
        grouped_task = get_grouped_task_by_uuid(db, request.grouped_task_uuid)
        if not grouped_task:
            raise HTTPException(status_code=404, detail="分组任务不存在")
        
        # 检查素材分组是否存在
        from database import get_group_by_uuid
        material_group = get_group_by_uuid(db, request.material_group_uuid)
        if not material_group:
            raise HTTPException(status_code=404, detail="素材分组不存在")
        
        # 权限检查
        if not current_user.is_admin():
            if grouped_task.group.user_id != current_user.id:
                raise HTTPException(status_code=403, detail="无权限使用此分组任务")
            if material_group.user_id != current_user.id:
                raise HTTPException(status_code=403, detail="无权限使用此素材分组")
        
        # 创建分组混剪
        from database import create_grouped_mix_video
        mix_video = create_grouped_mix_video(
            db,
            current_user.id,
            request.name,
            request.grouped_task_uuid,
            request.material_group_uuid,
            request.material_order,
            request.custom_material_order,
            request.material_ratio,
            request.wanggan_template,
            request.use_kaipai,
            request.kaipai_recipe_id
        )
        
        return {
            "code": 200,
            "msg": "分组混剪创建成功",
            "data": {
                "id": mix_video.id,
                "grouped_mix_uuid": mix_video.grouped_mix_uuid,
                "name": mix_video.name,
                "grouped_task_uuid": mix_video.grouped_task_uuid,
                "material_group_uuid": mix_video.material_group_uuid,
                "status": mix_video.status,
                "created_time": mix_video.created_time.isoformat()
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建分组混剪失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建失败: {str(e)}"
        )

@router.put("/grouped_mix_videos/{grouped_mix_uuid}")
async def update_grouped_mix_video_api(
    grouped_mix_uuid: str,
    request: GroupedMixVideoUpdateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """更新分组混剪"""
    try:
        # 检查分组混剪是否存在
        grouped_mix_video = get_grouped_mix_video_by_uuid(db, grouped_mix_uuid)
        if not grouped_mix_video:
            raise HTTPException(status_code=404, detail="分组混剪不存在")
        
        # 检查权限
        if not current_user.is_admin() and grouped_mix_video.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此分组混剪")
        
        # 只能编辑状态为new或failed的任务
        if grouped_mix_video.status not in ['new', 'failed']:
            raise HTTPException(status_code=400, detail="只能编辑状态为'新建'或'失败'的任务")
        
        # 如果更新了分组任务，检查是否存在
        if request.grouped_task_uuid:
            from database import get_grouped_task_by_uuid
            grouped_task = get_grouped_task_by_uuid(db, request.grouped_task_uuid)
            if not grouped_task:
                raise HTTPException(status_code=404, detail="分组任务不存在")
            if not current_user.is_admin() and grouped_task.group.user_id != current_user.id:
                raise HTTPException(status_code=403, detail="无权限使用此分组任务")
        
        # 如果更新了素材分组，检查是否存在
        if request.material_group_uuid:
            from database import get_group_by_uuid
            material_group = get_group_by_uuid(db, request.material_group_uuid)
            if not material_group:
                raise HTTPException(status_code=404, detail="素材分组不存在")
            if not current_user.is_admin() and material_group.user_id != current_user.id:
                raise HTTPException(status_code=403, detail="无权限使用此素材分组")
        
        # 更新分组混剪
        from database import update_grouped_mix_video
        updated_mix_video = update_grouped_mix_video(
            db,
            grouped_mix_uuid,
            name=request.name,
            grouped_task_uuid=request.grouped_task_uuid,
            material_group_uuid=request.material_group_uuid,
            material_order=request.material_order,
            custom_material_order=request.custom_material_order,
            material_ratio=request.material_ratio,
            wanggan_template=request.wanggan_template,
            use_kaipai=request.use_kaipai,
            kaipai_recipe_id=request.kaipai_recipe_id
        )
        
        if not updated_mix_video:
            raise HTTPException(status_code=404, detail="更新失败")
        
        return {
            "code": 200,
            "msg": "分组混剪更新成功",
            "data": {
                "id": updated_mix_video.id,
                "grouped_mix_uuid": updated_mix_video.grouped_mix_uuid,
                "name": updated_mix_video.name,
                "grouped_task_uuid": updated_mix_video.grouped_task_uuid,
                "material_group_uuid": updated_mix_video.material_group_uuid,
                "status": updated_mix_video.status,
                "use_kaipai": updated_mix_video.use_kaipai,
                "kaipai_recipe_id": updated_mix_video.kaipai_recipe_id,
                "updated_time": updated_mix_video.updated_time.isoformat()
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新分组混剪失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新失败: {str(e)}"
        )

@router.delete("/grouped_mix_videos/{grouped_mix_uuid}")
async def delete_grouped_mix_video_api(
    grouped_mix_uuid: str,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """删除分组混剪"""
    try:
        grouped_mix_video = get_grouped_mix_video_by_uuid(db, grouped_mix_uuid)
        if not grouped_mix_video:
            raise HTTPException(status_code=404, detail="分组混剪不存在")

        # 检查权限
        if not current_user.is_admin() and grouped_mix_video.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此分组混剪")

        success = delete_grouped_mix_video(db, grouped_mix_uuid)
        if not success:
            raise HTTPException(status_code=404, detail="分组混剪不存在")

        return {
            "code": 200,
            "msg": "分组混剪删除成功"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除分组混剪失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除失败: {str(e)}"
        )

@router.post("/grouped_mix_videos/{grouped_mix_uuid}/synthesize")
async def synthesize_grouped_mix_video_api(
    grouped_mix_uuid: str,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """开始合成分组混剪"""
    try:
        grouped_mix = get_grouped_mix_video_by_uuid(db, grouped_mix_uuid)
        if not grouped_mix:
            raise HTTPException(status_code=404, detail="分组混剪不存在")

        # 检查权限
        if not current_user.is_admin() and grouped_mix.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此分组混剪")

        # 检查状态（只有新建和失败状态可以重新合成）
        if grouped_mix.status not in ['new', 'failed']:
            raise HTTPException(status_code=400, detail="只有新建或失败状态的分组混剪可以合成")

        # 提交合成任务
        from grouped_mix_management import grouped_mix_executor, process_grouped_mix_video
        grouped_mix_executor.submit(process_grouped_mix_video, grouped_mix_uuid)

        return {
            "code": 200,
            "msg": "分组混剪合成任务已提交"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启动分组混剪合成失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"启动合成失败: {str(e)}"
        )