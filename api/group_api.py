"""
分组管理API模块
包含分组及相关功能的增删改查
"""

from fastapi import APIRouter, Depends, HTTPException, status, Body
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import List, Optional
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
    create_material,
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
    group_uuid: Optional[str] = Field(None, description="分组UUID（选择分组模式）")
    digital_human_folder_path: Optional[str] = Field(None, description="本地数字人文件夹路径（选择本地文件夹模式）")
    model_uuid: Optional[str] = Field(None, description="声音模型UUID")  # 修改为model_uuid，与前端一致
    content: Optional[str] = Field(None, description="任务内容")
    digital_human_count: int = Field(1, description="数字人数量")  # 添加数字人数量字段
    digital_human_order: str = Field("sequential", description="数字人出镜顺序：sequential、reverse、random、custom")  # 添加顺序字段
    custom_order: Optional[str] = Field(None, description="自定义顺序，如'1,3,2'")  # 添加自定义顺序字段
    # 封面配置
    cover_enabled: Optional[str] = Field('false', description="是否启用封面：true、false")
    cover_title: Optional[str] = Field(None, description="封面标题，留空使用任务名称")
    cover_position: Optional[str] = Field('center', description="封面文字位置：top、center、bottom")
    cover_duration: Optional[str] = Field('2.0', description="封面时长，单位秒")
    # BGM背景音乐配置
    bgm_enabled: Optional[str] = Field('true', description="是否启用背景音乐：true、false")
    bgm_path: Optional[str] = Field(None, description="BGM文件路径，支持Windows路径格式（如 E:/music/bgm.mp3），系统会自动转换")
    bgm_volume: Optional[str] = Field('0.20', description="BGM音量，0-1之间")
    bgm_fade_in: Optional[str] = Field('1.5', description="BGM淡入时长，单位秒")
    bgm_fade_out: Optional[str] = Field('2.5', description="BGM淡出时长，单位秒")
    bgm_smart_duck: Optional[str] = Field('false', description="是否启用智能闪避：true、false")

class GroupedTaskUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, description="任务名称")
    group_uuid: Optional[str] = Field(None, description="分组UUID（选择分组模式）")
    digital_human_folder_path: Optional[str] = Field(None, description="本地数字人文件夹路径（选择本地文件夹模式）")
    model_uuid: Optional[str] = Field(None, description="声音模型UUID")
    content: Optional[str] = Field(None, description="任务内容")
    digital_human_count: Optional[int] = Field(None, description="数字人数量")
    digital_human_order: Optional[str] = Field(None, description="数字人出镜顺序")
    custom_order: Optional[str] = Field(None, description="自定义顺序")
    # 封面配置
    cover_enabled: Optional[str] = Field(None, description="是否启用封面：true、false")
    cover_title: Optional[str] = Field(None, description="封面标题")
    cover_position: Optional[str] = Field(None, description="封面文字位置：top、center、bottom")
    cover_duration: Optional[str] = Field(None, description="封面时长")
    # BGM背景音乐配置
    bgm_enabled: Optional[str] = Field(None, description="是否启用背景音乐：true、false")
    bgm_path: Optional[str] = Field(None, description="BGM文件路径，支持Windows路径格式（如 E:/music/bgm.mp3），系统会自动转换")
    bgm_volume: Optional[str] = Field(None, description="BGM音量，0-1之间")
    bgm_fade_in: Optional[str] = Field(None, description="BGM淡入时长，单位秒")
    bgm_fade_out: Optional[str] = Field(None, description="BGM淡出时长，单位秒")
    bgm_smart_duck: Optional[str] = Field(None, description="是否启用智能闪避：true、false")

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
    grouped_task_uuid: Optional[str] = Field(None, description="分组任务UUID（与digital_human_folder_path二选一）")
    digital_human_folder_path: Optional[str] = Field(None, description="本地数字人文件夹路径（与grouped_task_uuid二选一）")
    material_folder_path: str = Field(..., description="本地素材文件夹路径，支持Windows路径格式（如 E:\\shipin\\sucai 或 E:/shipin/sucai），系统会自动转换")
    material_order: str = Field(..., description="素材合成顺序：random、sequential、reverse、custom")
    custom_material_order: Optional[str] = Field(None, description="自定义素材顺序")
    material_ratio: str = Field(..., description="素材占用比例，0-1之间的一位小数")
    wanggan_template: Optional[str] = Field(None, description="网感模板")
    use_kaipai: Optional[str] = Field('false', description="是否使用开拍模板：true、false")
    kaipai_recipe_id: Optional[str] = Field(None, description="开拍模板ID")
    # 封面相关字段
    cover_enabled: Optional[str] = Field('false', description="是否启用视频封面：true、false")
    cover_title: Optional[str] = Field(None, description="封面标题文字")
    cover_position: Optional[str] = Field('center', description="标题位置：top、center、bottom")
    cover_duration: Optional[str] = Field('2.0', description="封面持续时间(秒)")
    # BGM相关字段
    bgm_enabled: Optional[str] = Field('true', description="是否启用BGM：true、false")
    bgm_path: Optional[str] = Field(None, description="BGM文件路径，支持Windows路径格式（如 E:/music/bgm.mp3），系统会自动转换")
    bgm_volume: Optional[str] = Field('0.20', description="BGM音量(0-1)")
    bgm_fade_in: Optional[str] = Field('1.5', description="BGM淡入时长(秒)")
    bgm_fade_out: Optional[str] = Field('2.5', description="BGM淡出时长(秒)")
    bgm_smart_duck: Optional[str] = Field('false', description="是否启用智能闪避：true、false")
    # 转场配置
    transition_enabled: Optional[str] = Field('false', description="是否启用转场效果：true、false")
    transition_type: Optional[str] = Field('fade', description="转场类型：fade、dissolve、wipe、slide、zoom、glitch、ink_splash、glass_shatter")
    transition_duration: Optional[str] = Field('0.5', description="转场时长(秒)")
    digital_material_transition: Optional[str] = Field('true', description="数字人↔素材边界是否转场：true、false")
    material_material_transition: Optional[str] = Field('true', description="素材↔素材边界是否转场：true、false")
    # 特效配置
    effects_enabled: Optional[str] = Field('false', description="是否启用特效：true、false")
    effects_density: Optional[str] = Field('medium', description="特效密度：low、medium、high")
    effects_random_seed: Optional[str] = Field(None, description="随机种子（可选，用于可重复效果）")
    effects_config_json: Optional[str] = Field(None, description="自定义特效配置JSON")
    # 镜头裂纹特效
    camera_hit_enabled: Optional[str] = Field('false', description="是否启用镜头裂纹特效：true、false")
    camera_hit_intensity: Optional[str] = Field('high', description="镜头裂纹强度：low、medium、high")
    # 渲染质量
    render_quality: Optional[str] = Field('high', description="渲染质量：fast、balanced、high、ultra")
    # 【新增】智能触发模式
    trigger_mode: Optional[str] = Field('random', description="特效触发模式：random（随机）、smart（智能结构模式-抖音爆款黄金结构）")
    # 【新增】氛围滤镜
    atmosphere_filter: Optional[str] = Field(None, description="氛围滤镜：teal_orange（电影色调）、cyberpunk（赛博朋克）、warm_tone（暖色调）、cool_tone（冷色调）、soft_glow（柔光）、hdr_sharpen（HDR锐化）")
    # 【新增】字幕特效
    subtitle_effect_enabled: Optional[str] = Field('false', description="是否启用字幕特效：true、false")
    subtitle_effect_type: Optional[str] = Field('outline', description="字幕特效类型：static（静态）、outline（描边）、pop_in（弹出）、shake（震动）、energy（能量字）、fade（渐显渐隐）、stretch（拉伸）、typewriter（打字机）、slide_in（滑入）、karaoke（卡拉OK）、wave（波浪）、rainbow（彩虹）、energy_pulse（能量波动）")

class GroupedMixVideoUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, description="分组混剪名称")
    grouped_task_uuid: Optional[str] = Field(None, description="分组任务UUID")
    digital_human_folder_path: Optional[str] = Field(None, description="本地数字人文件夹路径")
    material_folder_path: Optional[str] = Field(None, description="本地素材文件夹路径，支持Windows路径格式（如 E:\\shipin\\sucai 或 E:/shipin/sucai），系统会自动转换")
    material_order: Optional[str] = Field(None, description="素材合成顺序：random、sequential、reverse、custom")
    custom_material_order: Optional[str] = Field(None, description="自定义素材顺序")
    material_ratio: Optional[str] = Field(None, description="素材占用比例，0-1之间的一位小数")
    wanggan_template: Optional[str] = Field(None, description="网感模板")
    use_kaipai: Optional[str] = Field(None, description="是否使用开拍模板：true、false")
    kaipai_recipe_id: Optional[str] = Field(None, description="开拍模板ID")
    # 封面相关字段
    cover_enabled: Optional[str] = Field(None, description="是否启用视频封面：true、false")
    cover_title: Optional[str] = Field(None, description="封面标题文字")
    cover_position: Optional[str] = Field(None, description="标题位置：top、center、bottom")
    cover_duration: Optional[str] = Field(None, description="封面持续时间(秒)")
    # BGM相关字段
    bgm_enabled: Optional[str] = Field(None, description="是否启用BGM：true、false")
    bgm_path: Optional[str] = Field(None, description="BGM文件路径，支持Windows路径格式（如 E:/music/bgm.mp3），系统会自动转换")
    bgm_volume: Optional[str] = Field(None, description="BGM音量(0-1)")
    bgm_fade_in: Optional[str] = Field(None, description="BGM淡入时长(秒)")
    bgm_fade_out: Optional[str] = Field(None, description="BGM淡出时长(秒)")
    bgm_smart_duck: Optional[str] = Field(None, description="是否启用智能闪避：true、false")
    # 转场配置
    transition_enabled: Optional[str] = Field(None, description="是否启用转场效果：true、false")
    transition_type: Optional[str] = Field(None, description="转场类型：fade、dissolve、wipe、slide、zoom、glitch、ink_splash、glass_shatter")
    transition_duration: Optional[str] = Field(None, description="转场时长(秒)")
    digital_material_transition: Optional[str] = Field(None, description="数字人↔素材边界是否转场：true、false")
    material_material_transition: Optional[str] = Field(None, description="素材↔素材边界是否转场：true、false")
    # 特效配置
    effects_enabled: Optional[str] = Field(None, description="是否启用特效：true、false")
    effects_density: Optional[str] = Field(None, description="特效密度：low、medium、high")
    effects_random_seed: Optional[str] = Field(None, description="随机种子（可选，用于可重复效果）")
    effects_config_json: Optional[str] = Field(None, description="自定义特效配置JSON")
    # 镜头裂纹特效
    camera_hit_enabled: Optional[str] = Field(None, description="是否启用镜头裂纹特效：true、false")
    camera_hit_intensity: Optional[str] = Field(None, description="镜头裂纹强度：low、medium、high")
    # 渲染质量
    render_quality: Optional[str] = Field(None, description="渲染质量：fast、balanced、high、ultra")
    # 【新增】智能触发模式
    trigger_mode: Optional[str] = Field(None, description="特效触发模式：random（随机）、smart（智能结构模式）")
    # 【新增】氛围滤镜
    atmosphere_filter: Optional[str] = Field(None, description="氛围滤镜：teal_orange/cyberpunk/warm_tone/cool_tone/soft_glow/hdr_sharpen")
    # 【新增】字幕特效
    subtitle_effect_enabled: Optional[str] = Field(None, description="是否启用字幕特效：true、false")
    subtitle_effect_type: Optional[str] = Field(None, description="字幕特效类型：static/outline/pop_in/shake/energy/fade/stretch/typewriter/slide_in/karaoke/wave/rainbow/energy_pulse")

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

@router.post("/groups/batch_delete")
async def batch_delete_groups_api(
    group_uuids: List[str] = Body(..., embed=True),
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """
    批量删除分组

    Args:
        group_uuids: 要删除的分组UUID列表
        current_user: 当前登录用户
        db: 数据库会话

    Returns:
        删除结果统计
    """
    try:
        # 参数验证
        if not group_uuids:
            raise HTTPException(status_code=400, detail="请选择要删除的分组")

        # 数量限制（普通用户最多20条）
        max_delete_count = 20
        if not current_user.is_admin() and len(group_uuids) > max_delete_count:
            raise HTTPException(
                status_code=400,
                detail=f"普通用户一次最多删除{max_delete_count}个分组"
            )

        success_count = 0
        failed_count = 0
        errors = []
        deleted_groups = []

        # 逐个删除分组
        for group_uuid in group_uuids:
            try:
                # 查询分组
                group = get_group_by_uuid(db, group_uuid)
                if not group:
                    failed_count += 1
                    errors.append(f"分组{group_uuid}不存在")
                    continue

                # 权限检查
                if not current_user.is_admin() and group.user_id != current_user.id:
                    failed_count += 1
                    errors.append(f"分组{group.name}:无权限删除")
                    continue

                # 删除分组
                success = delete_group(db, group_uuid)
                if success:
                    success_count += 1
                    deleted_groups.append(group_uuid)
                    logger.info(f"成功删除分组: {group.name} ({group_uuid})")
                else:
                    failed_count += 1
                    errors.append(f"分组{group.name}:删除失败")

            except Exception as e:
                failed_count += 1
                errors.append(f"分组{group_uuid}:{str(e)}")
                logger.error(f"删除分组{group_uuid}失败: {e}")

        # 记录操作日志
        logger.info(
            f"用户{current_user.username}批量删除分组: "
            f"成功{success_count}个, 失败{failed_count}个"
        )

        return {
            "code": 200,
            "msg": f"批量删除完成: 成功{success_count}个, 失败{failed_count}个",
            "data": {
                "success_count": success_count,
                "failed_count": failed_count,
                "total_count": len(group_uuids),
                "deleted_groups": deleted_groups,
                "errors": errors
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"批量删除分组失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"批量删除失败: {str(e)}"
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
                "digital_human_folder_path": gt.digital_human_folder_path,  # 本地数字人文件夹路径
                "model_name": gt.model.model_name if gt.model else None,
                "model_uuid": gt.model_uuid,  # 添加模型UUID
                "download_url": gt.download_url,  # 添加下载链接
                "error_reason": gt.error_reason,  # 添加错误原因
                # 封面配置
                "cover_enabled": gt.cover_enabled,
                "cover_title": gt.cover_title,
                "cover_position": gt.cover_position,
                "cover_duration": gt.cover_duration,
                "cover_image_path": gt.cover_image_path,
                # BGM配置
                "bgm_enabled": gt.bgm_enabled,
                "bgm_path": gt.bgm_path,
                "bgm_volume": gt.bgm_volume,
                "bgm_fade_in": gt.bgm_fade_in,
                "bgm_fade_out": gt.bgm_fade_out,
                "bgm_smart_duck": gt.bgm_smart_duck,
                "created_time": gt.created_time.isoformat(),
                "updated_time": gt.updated_time.isoformat(),
                "owner": (gt.group.owner.nickname if gt.group and gt.group.owner else (gt.owner.nickname if gt.owner else None)) if current_user.is_admin() else None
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
        if request.group_uuid is not None and isinstance(request.group_uuid, str):
            if request.group_uuid.strip() == "":
                request.group_uuid = None
        if request.digital_human_folder_path is not None and isinstance(request.digital_human_folder_path, str):
            if request.digital_human_folder_path.strip() == "":
                request.digital_human_folder_path = None

        # 验证数字人来源：必须提供分组或本地文件夹
        if not request.group_uuid and not request.digital_human_folder_path:
            raise HTTPException(status_code=400, detail="请选择数字人分组或指定本地数字人文件夹路径")

        # 检查分组是否存在（如果使用分组模式）
        if request.group_uuid:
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
            request.digital_human_count, request.digital_human_order, request.custom_order,
            cover_enabled=request.cover_enabled or 'false',
            cover_title=request.cover_title,
            cover_position=request.cover_position or 'center',
            cover_duration=request.cover_duration or '2.0',
            bgm_enabled=request.bgm_enabled or 'true',
            bgm_path=request.bgm_path,
            bgm_volume=request.bgm_volume or '0.20',
            bgm_fade_in=request.bgm_fade_in or '1.5',
            bgm_fade_out=request.bgm_fade_out or '2.5',
            bgm_smart_duck=request.bgm_smart_duck or 'false',
            digital_human_folder_path=request.digital_human_folder_path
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

@router.post("/grouped_tasks/batch_delete")
async def batch_delete_grouped_tasks_api(
    task_uuids: List[str] = Body(..., embed=True),
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """
    批量删除分组任务

    Args:
        task_uuids: 要删除的任务UUID列表
        current_user: 当前登录用户
        db: 数据库会话

    Returns:
        删除结果统计
    """
    try:
        # 参数验证
        if not task_uuids:
            raise HTTPException(status_code=400, detail="请选择要删除的任务")

        # 数量限制（普通用户最多20条）
        max_delete_count = 20
        if not current_user.is_admin() and len(task_uuids) > max_delete_count:
            raise HTTPException(
                status_code=400,
                detail=f"普通用户一次最多删除{max_delete_count}条任务"
            )

        success_count = 0
        failed_count = 0
        errors = []
        deleted_tasks = []

        # 逐个删除任务
        for task_uuid in task_uuids:
            try:
                # 查询任务
                grouped_task = get_grouped_task_by_uuid(db, task_uuid)
                if not grouped_task:
                    failed_count += 1
                    errors.append(f"任务{task_uuid}不存在")
                    continue

                # 权限检查
                if not current_user.is_admin() and grouped_task.group.user_id != current_user.id:
                    failed_count += 1
                    errors.append(f"任务{task_uuid}:无权限删除")
                    continue

                # 状态检查（不允许删除处理中的任务）
                if grouped_task.status == 'processing':
                    failed_count += 1
                    errors.append(f"任务{grouped_task.name or task_uuid}:正在处理中，无法删除")
                    continue

                # 删除物理文件
                try:
                    output_dir = os.path.join("data", "grouped_tasks", task_uuid)
                    if os.path.exists(output_dir):
                        import shutil
                        shutil.rmtree(output_dir)
                        logger.info(f"已删除任务文件目录: {output_dir}")
                except Exception as file_err:
                    logger.warning(f"删除任务{task_uuid}文件失败: {file_err}")
                    # 文件删除失败不影响数据库删除

                # 删除数据库记录
                success = delete_grouped_task(db, task_uuid)
                if success:
                    success_count += 1
                    deleted_tasks.append(task_uuid)
                    logger.info(f"成功删除任务: {task_uuid}")
                else:
                    failed_count += 1
                    errors.append(f"任务{task_uuid}:数据库删除失败")

            except Exception as e:
                failed_count += 1
                errors.append(f"任务{task_uuid}:{str(e)}")
                logger.error(f"删除任务{task_uuid}失败: {e}")

        # 记录操作日志
        logger.info(
            f"用户{current_user.username}批量删除任务: "
            f"成功{success_count}条, 失败{failed_count}条"
        )

        return {
            "code": 200,
            "msg": f"批量删除完成: 成功{success_count}条, 失败{failed_count}条",
            "data": {
                "success_count": success_count,
                "failed_count": failed_count,
                "total_count": len(task_uuids),
                "deleted_tasks": deleted_tasks,
                "errors": errors
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"批量删除任务失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"批量删除失败: {str(e)}"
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
        if not current_user.is_admin():
            if grouped_task.group and grouped_task.group.user_id != current_user.id:
                raise HTTPException(status_code=403, detail="无权限操作此分组任务")
            elif not grouped_task.group and grouped_task.user_id != current_user.id:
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
        
        # 处理数字人来源切换：设置一个时清空另一个
        dh_folder = '_NOT_SET_'
        if request.digital_human_folder_path is not None:
            dh_folder = request.digital_human_folder_path if request.digital_human_folder_path.strip() else None
            if dh_folder:
                request.group_uuid = ''  # 切换到文件夹模式时清空分组
        elif request.group_uuid is not None and request.group_uuid.strip():
            dh_folder = None  # 切换到分组模式时清空文件夹路径

        # 更新任务
        updated_task = update_grouped_task(
            db, grouped_task_uuid,
            name=request.name,
            group_uuid=request.group_uuid,
            model_uuid=request.model_uuid,
            content=request.content,
            digital_human_count=request.digital_human_count,
            digital_human_order=request.digital_human_order,
            custom_order=request.custom_order,
            cover_enabled=request.cover_enabled,
            cover_title=request.cover_title,
            cover_position=request.cover_position,
            cover_duration=request.cover_duration,
            bgm_enabled=request.bgm_enabled,
            bgm_path=request.bgm_path,
            bgm_volume=request.bgm_volume,
            bgm_fade_in=request.bgm_fade_in,
            bgm_fade_out=request.bgm_fade_out,
            bgm_smart_duck=request.bgm_smart_duck,
            digital_human_folder_path=dh_folder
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

class GroupedMaterialImportFolderRequest(BaseModel):
    folder_path: str = Field(..., description="本地文件夹路径，包含视频文件")
    group_uuid: str = Field(..., description="目标分组UUID")

def _normalize_path_for_import(path: str) -> str:
    """标准化路径格式（支持Windows/WSL双向转换）"""
    import re as _re
    if not path:
        return path
    is_wsl = os.path.exists('/proc/version')
    if is_wsl:
        win_match = _re.match(r'^([A-Za-z]):[/\\](.*)$', path)
        if win_match:
            drive = win_match.group(1).lower()
            rest = win_match.group(2).replace('\\', '/')
            return f'/mnt/{drive}/{rest}'
        return path.replace('\\', '/')
    else:
        wsl_match = _re.match(r'^/mnt/([a-z])/(.*)$', path)
        if wsl_match:
            drive = wsl_match.group(1).upper()
            rest = wsl_match.group(2).replace('/', '\\')
            return f'{drive}:\\{rest}'
        return path

@router.post("/grouped_materials/import_folder")
async def import_grouped_materials_from_folder(
    request: GroupedMaterialImportFolderRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """从本地文件夹批量导入素材并添加到分组"""
    folder_path = _normalize_path_for_import(request.folder_path.strip())
    group_uuid = request.group_uuid.strip()

    if not os.path.isdir(folder_path):
        raise HTTPException(status_code=400, detail=f"文件夹不存在: {folder_path}")

    # 验证分组存在
    group = get_group_by_uuid(db, group_uuid)
    if not group:
        raise HTTPException(status_code=404, detail="分组不存在")

    # 权限检查
    if not current_user.is_admin() and group.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权限操作此分组")

    video_extensions = ('.mp4', '.avi', '.mov', '.mkv', '.webm')
    imported = []
    skipped = []

    for entry in sorted(os.listdir(folder_path)):
        file_path = os.path.join(folder_path, entry)
        if not os.path.isfile(file_path):
            continue
        if not entry.lower().endswith(video_extensions):
            continue

        try:
            file_size = os.path.getsize(file_path)
            ext = os.path.splitext(entry)[1].lower()
            file_type = f"video/{ext[1:]}"

            # 创建素材记录
            material = create_material(
                db=db,
                user_id=current_user.id,
                file_name=entry,
                file_path=file_path,
                file_size=file_size,
                file_type=file_type
            )

            # 创建分组素材记录
            material_name = os.path.splitext(entry)[0]
            grouped_material = create_grouped_material(
                db=db,
                user_id=current_user.id,
                name=material_name,
                group_uuid=group_uuid,
                material_uuid=material.material_uuid
            )

            imported.append({
                "file_name": entry,
                "material_uuid": material.material_uuid,
                "grouped_material_uuid": grouped_material.grouped_material_uuid
            })
        except Exception as e:
            logger.error(f"导入分组素材失败 [{entry}]: {str(e)}")
            skipped.append({"file_name": entry, "reason": str(e)})

    return {
        "code": 200,
        "msg": f"导入完成：成功 {len(imported)} 个，跳过 {len(skipped)} 个",
        "data": {
            "imported": imported,
            "skipped": skipped
        }
    }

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
                "digital_human_folder_path": gmv.digital_human_folder_path,
                "material_group_uuid": gmv.material_group_uuid,
                "material_group_name": gmv.material_group.name if gmv.material_group else None,
                "material_folder_path": gmv.material_folder_path,  # 本地素材文件夹路径
                "material_order": gmv.material_order,
                "custom_material_order": gmv.custom_material_order,
                "material_ratio": gmv.material_ratio,
                "wanggan_template": gmv.wanggan_template,
                "use_kaipai": gmv.use_kaipai,
                "kaipai_recipe_id": gmv.kaipai_recipe_id,
                "cover_enabled": gmv.cover_enabled,
                "cover_title": gmv.cover_title,
                "cover_position": gmv.cover_position,
                "cover_duration": gmv.cover_duration,
                # BGM配置
                "bgm_enabled": gmv.bgm_enabled,
                "bgm_path": gmv.bgm_path,
                "bgm_volume": gmv.bgm_volume,
                "bgm_fade_in": gmv.bgm_fade_in,
                "bgm_fade_out": gmv.bgm_fade_out,
                "bgm_smart_duck": gmv.bgm_smart_duck,
                # 转场配置
                "transition_enabled": gmv.transition_enabled,
                "transition_type": gmv.transition_type,
                "transition_duration": gmv.transition_duration,
                "digital_material_transition": gmv.digital_material_transition,
                "material_material_transition": gmv.material_material_transition,
                # 特效配置
                "effects_enabled": gmv.effects_enabled,
                "effects_density": gmv.effects_density,
                "effects_random_seed": gmv.effects_random_seed,
                "effects_config_json": gmv.effects_config_json,
                # 镜头裂纹特效配置
                "camera_hit_enabled": gmv.camera_hit_enabled,
                "camera_hit_intensity": gmv.camera_hit_intensity,
                "render_quality": gmv.render_quality,
                # 【新增】智能触发和氛围滤镜配置
                "trigger_mode": gmv.trigger_mode,
                "atmosphere_filter": gmv.atmosphere_filter,
                # 【新增】字幕特效配置
                "subtitle_effect_enabled": gmv.subtitle_effect_enabled,
                "subtitle_effect_type": gmv.subtitle_effect_type,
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
        # 数字人来源：分组任务 或 本地文件夹（二选一）
        has_task = request.grouped_task_uuid and request.grouped_task_uuid.strip()
        has_dh_folder = request.digital_human_folder_path and request.digital_human_folder_path.strip()

        if not has_task and not has_dh_folder:
            raise HTTPException(status_code=400, detail="请选择分组任务或填写数字人文件夹路径")

        grouped_task = None
        if has_task:
            from database import get_grouped_task_by_uuid
            grouped_task = get_grouped_task_by_uuid(db, request.grouped_task_uuid)
            if not grouped_task:
                raise HTTPException(status_code=404, detail="分组任务不存在")

            # 验证分组任务状态 - 只有已完成的任务才能创建分组混剪
            status_text_map = {
                'new': '新建（请先在分组任务页面点击"开始合成"）',
                'processing': '处理中（请等待任务完成）',
                'pending': '等待中（请等待任务完成）',
                'failed': '失败（请先修复分组任务后重新合成）'
            }
            if grouped_task.status != 'completed':
                error_hint = status_text_map.get(grouped_task.status, grouped_task.status)
                raise HTTPException(
                    status_code=400,
                    detail=f"分组任务尚未完成，当前状态: {error_hint}"
                )

            # 权限检查
            if not current_user.is_admin():
                if grouped_task.group.user_id != current_user.id:
                    raise HTTPException(status_code=403, detail="无权限使用此分组任务")

        if has_dh_folder:
            dh_folder = request.digital_human_folder_path.strip()
            if not os.path.isdir(dh_folder):
                logger.warning(f"数字人文件夹路径可能不存在或无法访问: {dh_folder}")

        # 检查素材文件夹路径是否存在
        if not request.material_folder_path or not request.material_folder_path.strip():
            raise HTTPException(status_code=400, detail="素材文件夹路径不能为空")

        # 验证文件夹路径是否存在（WSL路径格式）
        folder_path = request.material_folder_path.strip()
        if not os.path.isdir(folder_path):
            logger.warning(f"素材文件夹路径可能不存在或无法访问: {folder_path}")

        # 布尔enum转换：前端可能传 'on'/'off'/'true'/'false'，统一转成 'true'/'false'
        def to_bool_enum(val, default='false'):
            if val in ('on', 'true', '1', True):
                return 'true'
            if val in ('off', 'false', '0', False, None, ''):
                return default
            return default

        # 创建分组混剪
        from database import create_grouped_mix_video
        mix_video = create_grouped_mix_video(
            db,
            current_user.id,
            request.name,
            request.grouped_task_uuid if has_task else None,
            None,  # material_group_uuid 不再使用
            request.material_order,
            request.custom_material_order,
            request.material_ratio,
            request.wanggan_template,
            request.use_kaipai,
            request.kaipai_recipe_id,
            material_folder_path=folder_path,
            digital_human_folder_path=request.digital_human_folder_path.strip() if has_dh_folder else None,
            cover_enabled=to_bool_enum(request.cover_enabled),
            cover_title=request.cover_title,
            cover_position=request.cover_position or 'center',
            cover_duration=request.cover_duration or '2.0',
            # BGM参数
            bgm_enabled=to_bool_enum(request.bgm_enabled),
            bgm_path=request.bgm_path,
            bgm_volume=request.bgm_volume or '0.20',
            bgm_fade_in=request.bgm_fade_in or '1.5',
            bgm_fade_out=request.bgm_fade_out or '2.5',
            bgm_smart_duck=to_bool_enum(request.bgm_smart_duck),
            # 转场参数
            transition_enabled=to_bool_enum(request.transition_enabled),
            transition_type=request.transition_type or 'fade',
            transition_duration=request.transition_duration or '0.5',
            digital_material_transition=to_bool_enum(request.digital_material_transition, 'true'),
            material_material_transition=to_bool_enum(request.material_material_transition, 'true'),
            # 特效参数
            effects_enabled=to_bool_enum(request.effects_enabled),
            effects_density=request.effects_density or 'medium',
            effects_random_seed=request.effects_random_seed,
            effects_config_json=request.effects_config_json,
            # 镜头裂纹特效参数
            camera_hit_enabled=to_bool_enum(request.camera_hit_enabled),
            camera_hit_intensity=request.camera_hit_intensity or 'high',
            render_quality=request.render_quality or 'high',
            # 【新增】智能触发和氛围滤镜参数
            trigger_mode=request.trigger_mode or 'random',
            atmosphere_filter=request.atmosphere_filter,
            # 【新增】字幕特效参数
            subtitle_effect_enabled=to_bool_enum(request.subtitle_effect_enabled),
            subtitle_effect_type=request.subtitle_effect_type or 'outline'
        )

        return {
            "code": 200,
            "msg": "分组混剪创建成功",
            "data": {
                "id": mix_video.id,
                "grouped_mix_uuid": mix_video.grouped_mix_uuid,
                "name": mix_video.name,
                "grouped_task_uuid": mix_video.grouped_task_uuid,
                "digital_human_folder_path": mix_video.digital_human_folder_path,
                "material_folder_path": mix_video.material_folder_path,
                "status": mix_video.status,
                "cover_enabled": mix_video.cover_enabled,
                "cover_title": mix_video.cover_title,
                "cover_position": mix_video.cover_position,
                "cover_duration": mix_video.cover_duration,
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

        # 如果更新了素材文件夹路径，验证路径格式
        folder_path = None
        if request.material_folder_path is not None:
            folder_path = request.material_folder_path.strip() if request.material_folder_path else None
            if folder_path and not os.path.isdir(folder_path):
                logger.warning(f"素材文件夹路径可能不存在或无法访问: {folder_path}")

        # 更新分组混剪
        from database import update_grouped_mix_video
        updated_mix_video = update_grouped_mix_video(
            db,
            grouped_mix_uuid,
            name=request.name,
            grouped_task_uuid=request.grouped_task_uuid,
            material_folder_path=folder_path,
            material_order=request.material_order,
            custom_material_order=request.custom_material_order,
            material_ratio=request.material_ratio,
            wanggan_template=request.wanggan_template,
            use_kaipai=request.use_kaipai,
            kaipai_recipe_id=request.kaipai_recipe_id,
            cover_enabled=request.cover_enabled,
            cover_title=request.cover_title,
            cover_position=request.cover_position,
            cover_duration=request.cover_duration,
            # BGM参数
            bgm_enabled=request.bgm_enabled,
            bgm_path=request.bgm_path,
            bgm_volume=request.bgm_volume,
            bgm_fade_in=request.bgm_fade_in,
            bgm_fade_out=request.bgm_fade_out,
            bgm_smart_duck=request.bgm_smart_duck,
            # 转场参数
            transition_enabled=request.transition_enabled,
            transition_type=request.transition_type,
            transition_duration=request.transition_duration,
            digital_material_transition=request.digital_material_transition,
            material_material_transition=request.material_material_transition,
            # 特效参数
            effects_enabled=request.effects_enabled,
            effects_density=request.effects_density,
            effects_random_seed=request.effects_random_seed,
            effects_config_json=request.effects_config_json,
            # 镜头裂纹特效参数
            camera_hit_enabled=request.camera_hit_enabled,
            camera_hit_intensity=request.camera_hit_intensity,
            render_quality=request.render_quality,
            # 【新增】智能触发和氛围滤镜参数
            trigger_mode=request.trigger_mode,
            atmosphere_filter=request.atmosphere_filter,
            # 【新增】字幕特效参数
            subtitle_effect_enabled=request.subtitle_effect_enabled,
            subtitle_effect_type=request.subtitle_effect_type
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
                "material_folder_path": updated_mix_video.material_folder_path,
                "status": updated_mix_video.status,
                "use_kaipai": updated_mix_video.use_kaipai,
                "kaipai_recipe_id": updated_mix_video.kaipai_recipe_id,
                "cover_enabled": updated_mix_video.cover_enabled,
                "cover_title": updated_mix_video.cover_title,
                "cover_position": updated_mix_video.cover_position,
                "cover_duration": updated_mix_video.cover_duration,
                # BGM配置
                "bgm_enabled": updated_mix_video.bgm_enabled,
                "bgm_path": updated_mix_video.bgm_path,
                "bgm_volume": updated_mix_video.bgm_volume,
                "bgm_fade_in": updated_mix_video.bgm_fade_in,
                "bgm_fade_out": updated_mix_video.bgm_fade_out,
                "bgm_smart_duck": updated_mix_video.bgm_smart_duck,
                # 转场配置
                "transition_enabled": updated_mix_video.transition_enabled,
                "transition_type": updated_mix_video.transition_type,
                "transition_duration": updated_mix_video.transition_duration,
                "digital_material_transition": updated_mix_video.digital_material_transition,
                "material_material_transition": updated_mix_video.material_material_transition,
                # 特效配置
                "effects_enabled": updated_mix_video.effects_enabled,
                "effects_density": updated_mix_video.effects_density,
                "effects_random_seed": updated_mix_video.effects_random_seed,
                "effects_config_json": updated_mix_video.effects_config_json,
                # 镜头裂纹特效配置
                "camera_hit_enabled": updated_mix_video.camera_hit_enabled,
                "camera_hit_intensity": updated_mix_video.camera_hit_intensity,
                "render_quality": updated_mix_video.render_quality,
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


# ===================== 分组混剪输出路径配置 API =====================

@router.get("/grouped_mix/output_format")
async def get_grouped_mix_output_format_api(
    current_user: User = Depends(require_admin)
):
    """获取分组混剪输出路径格式"""
    try:
        from grouped_mix_management import get_grouped_mix_output_path_format
        format_value = get_grouped_mix_output_path_format()
        return {
            "code": 200,
            "msg": "获取成功",
            "data": {
                "format": format_value
            }
        }
    except Exception as e:
        logger.error(f"获取分组混剪输出路径格式失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取失败: {str(e)}"
        )


class MixOutputFormatRequest(BaseModel):
    format: str = Field(..., description="输出路径格式: uuid 或 group_video")


@router.post("/grouped_mix/output_format")
async def set_grouped_mix_output_format_api(
    request: MixOutputFormatRequest,
    current_user: User = Depends(require_admin)
):
    """设置分组混剪输出路径格式"""
    try:
        if request.format not in ['uuid', 'group_video']:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="无效的路径格式，必须为 'uuid' 或 'group_video'"
            )

        from grouped_mix_management import set_grouped_mix_output_path_format
        success = set_grouped_mix_output_path_format(request.format)

        if success:
            format_desc = '素材分组+视频名称' if request.format == 'group_video' else 'UUID'
            return {
                "code": 200,
                "msg": f"分组混剪输出路径格式已设置为: {format_desc}"
            }
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="设置失败"
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"设置分组混剪输出路径格式失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"设置失败: {str(e)}"
        )


# ============ 特效系统 API ============

@router.get("/effects/transitions")
async def get_available_transitions(
    current_user: User = Depends(require_login)
):
    """
    获取可用的转场效果列表

    返回所有可用的转场类型，包括FFmpeg内置转场和素材转场
    """
    try:
        from video_effects_system.core import TransitionType

        # FFmpeg内置转场
        builtin_transitions = [
            {"id": "fade", "name": "淡入淡出", "type": "builtin", "description": "经典淡入淡出效果"},
            {"id": "dissolve", "name": "溶解", "type": "builtin", "description": "画面溶解过渡"},
            {"id": "wipeleft", "name": "左擦除", "type": "builtin", "description": "从右向左擦除"},
            {"id": "wiperight", "name": "右擦除", "type": "builtin", "description": "从左向右擦除"},
            {"id": "wipeup", "name": "上擦除", "type": "builtin", "description": "从下向上擦除"},
            {"id": "wipedown", "name": "下擦除", "type": "builtin", "description": "从上向下擦除"},
            {"id": "slideleft", "name": "左滑动", "type": "builtin", "description": "画面向左滑动"},
            {"id": "slideright", "name": "右滑动", "type": "builtin", "description": "画面向右滑动"},
            {"id": "slideup", "name": "上滑动", "type": "builtin", "description": "画面向上滑动"},
            {"id": "slidedown", "name": "下滑动", "type": "builtin", "description": "画面向下滑动"},
            {"id": "circlecrop", "name": "圆形裁切", "type": "builtin", "description": "圆形扩展过渡"},
            {"id": "rectcrop", "name": "矩形裁切", "type": "builtin", "description": "矩形扩展过渡"},
            {"id": "pixelize", "name": "像素化", "type": "builtin", "description": "像素化过渡"},
            {"id": "radial", "name": "径向", "type": "builtin", "description": "径向过渡"},
            {"id": "smoothleft", "name": "平滑左", "type": "builtin", "description": "平滑向左过渡"},
            {"id": "smoothright", "name": "平滑右", "type": "builtin", "description": "平滑向右过渡"},
            {"id": "smoothup", "name": "平滑上", "type": "builtin", "description": "平滑向上过渡"},
            {"id": "smoothdown", "name": "平滑下", "type": "builtin", "description": "平滑向下过渡"},
            {"id": "zoomin", "name": "放大", "type": "builtin", "description": "缩放放大过渡"},
        ]

        # 素材转场
        asset_transitions = [
            {"id": "glitch", "name": "故障效果", "type": "asset", "description": "数字故障转场"},
            {"id": "ink_splash", "name": "墨水飞溅", "type": "asset", "description": "艺术墨水效果"},
            {"id": "glass_shatter", "name": "玻璃破碎", "type": "asset", "description": "玻璃碎裂效果"},
            {"id": "fire_wipe", "name": "火焰擦除", "type": "asset", "description": "火焰过渡效果"},
            {"id": "smoke_reveal", "name": "烟雾揭示", "type": "asset", "description": "烟雾显现效果"},
        ]

        return {
            "code": 200,
            "data": {
                "builtin": builtin_transitions,
                "asset": asset_transitions,
                "all": builtin_transitions + asset_transitions
            }
        }
    except ImportError:
        # 特效模块未安装，返回基础列表
        return {
            "code": 200,
            "data": {
                "builtin": [
                    {"id": "fade", "name": "淡入淡出", "type": "builtin", "description": "经典淡入淡出效果"}
                ],
                "asset": [],
                "all": [
                    {"id": "fade", "name": "淡入淡出", "type": "builtin", "description": "经典淡入淡出效果"}
                ]
            },
            "msg": "特效模块未安装，仅支持基础转场"
        }


@router.get("/effects/special")
async def get_available_special_effects(
    current_user: User = Depends(require_login)
):
    """
    获取可用的特效列表

    返回所有可用的特效类型，包括代码生成特效和素材叠加特效
    """
    try:
        from video_effects_system.core import EffectType

        # 代码生成特效
        code_effects = [
            {"id": "shake", "name": "画面震动", "type": "code", "description": "镜头抖动效果"},
            {"id": "flash", "name": "闪光", "type": "code", "description": "画面闪白效果"},
            {"id": "zoom_pulse", "name": "缩放脉冲", "type": "code", "description": "画面缩放跳动"},
            {"id": "chromatic_aberration", "name": "色差", "type": "code", "description": "RGB色差效果"},
            {"id": "glitch_lines", "name": "故障线条", "type": "code", "description": "数字故障线条"},
            {"id": "blur_focus", "name": "模糊聚焦", "type": "code", "description": "焦点模糊效果"},
            {"id": "vignette_pulse", "name": "暗角脉冲", "type": "code", "description": "边缘暗角变化"},
            {"id": "color_shift", "name": "色彩偏移", "type": "code", "description": "色彩变化效果"},
            {"id": "negative", "name": "负片", "type": "code", "description": "画面反色"},
            {"id": "pixelate", "name": "像素化", "type": "code", "description": "马赛克像素效果"},
        ]

        # 素材叠加特效
        overlay_effects = [
            {"id": "glass_shatter", "name": "玻璃破碎", "type": "overlay", "description": "镜头被砸碎效果"},
            {"id": "confetti", "name": "五彩纸屑", "type": "overlay", "description": "庆祝撒花效果"},
            {"id": "sparkles", "name": "闪光粒子", "type": "overlay", "description": "闪亮粒子效果"},
            {"id": "fire_burst", "name": "火焰爆发", "type": "overlay", "description": "火焰冲击效果"},
            {"id": "lightning", "name": "闪电", "type": "overlay", "description": "闪电效果"},
            {"id": "smoke", "name": "烟雾", "type": "overlay", "description": "烟雾弥漫效果"},
            {"id": "lens_flare", "name": "镜头光晕", "type": "overlay", "description": "镜头光斑效果"},
            {"id": "dust_particles", "name": "尘埃粒子", "type": "overlay", "description": "漂浮尘埃效果"},
        ]

        return {
            "code": 200,
            "data": {
                "code": code_effects,
                "overlay": overlay_effects,
                "all": code_effects + overlay_effects,
                "density_levels": [
                    {"id": "low", "name": "低密度", "description": "每分钟1-2个特效"},
                    {"id": "medium", "name": "中密度", "description": "每分钟3-5个特效"},
                    {"id": "high", "name": "高密度", "description": "每分钟6-10个特效"},
                ]
            }
        }
    except ImportError:
        return {
            "code": 200,
            "data": {
                "code": [],
                "overlay": [],
                "all": [],
                "density_levels": []
            },
            "msg": "特效模块未安装"
        }


@router.get("/effects/status")
async def get_effects_system_status(
    current_user: User = Depends(require_login)
):
    """
    获取特效系统状态

    检查特效系统是否可用，以及可用的素材资源
    """
    try:
        from video_effects_system.core import get_asset_manager

        asset_manager = get_asset_manager()
        stats = asset_manager.get_stats()

        return {
            "code": 200,
            "data": {
                "available": True,
                "transitions_count": stats.get("transitions_count", 0),
                "effects_count": stats.get("effects_count", 0),
                "available_transitions": stats.get("available_transitions", []),
                "available_effects": stats.get("available_effects", []),
                "assets_dir": {
                    "transitions": stats.get("transitions_dir", ""),
                    "effects": stats.get("effects_dir", "")
                }
            }
        }
    except ImportError:
        return {
            "code": 200,
            "data": {
                "available": False,
                "transitions_count": 0,
                "effects_count": 0,
                "available_transitions": [],
                "available_effects": [],
                "msg": "特效模块未安装"
            }
        }
