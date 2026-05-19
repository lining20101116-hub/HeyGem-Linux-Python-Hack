"""
封面生成 API

包含：
- 全局配置管理
- 模板管理（系统模板 + 用户模板）
- 字体管理
- 效果预览
- 封面生成
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Tuple
import os
import json
import logging
import base64
from PIL import Image, ImageDraw

from auth import get_current_user
from database import (
    get_db, GroupedTask, GroupedMixVideo, CoverTemplate, CoverFont,
    get_cover_template, get_cover_templates, create_cover_template,
    update_cover_template, delete_cover_template, increment_cover_template_use_count,
    get_cover_font, get_cover_fonts, create_cover_font,
    get_system_setting, create_or_update_system_setting
)
from cover_generator import (
    CoverGenerator, CoverConfig, CoverEffectConfig, CoverEffects,
    generate_cover_image_only, get_font_manager
)
from cover_templates import (
    PRESET_TEMPLATES, ORIENTATION_CONFIGS,
    get_preset_templates, get_preset_templates_by_orientation,
    template_to_json
)
from cover_decorations import (
    CoverDecorationManager, DecorationElement, DecorationType,
    BubbleConfig, BubbleStyle, BackgroundFilterConfig, BackgroundFilterType,
    PRESET_EMOJIS, PRESET_SHAPES, PRESET_FILTERS,
    get_all_emojis, get_all_filter_names, get_all_shape_names
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/cover", tags=["封面管理"])


# ==================== 请求模型 ====================

class CoverConfigRequest(BaseModel):
    """封面配置请求"""
    enabled: bool = False
    title: Optional[str] = None  # 不填则使用任务名称
    position: str = 'center'  # center, top, bottom
    duration: float = 2.0


class GenerateCoverRequest(BaseModel):
    """生成封面请求"""
    video_path: str
    title: str
    output_path: Optional[str] = None
    position: str = 'center'
    template_uuid: Optional[str] = None  # 使用模板
    config: Optional[Dict[str, Any]] = None  # 自定义配置


class CoverSettingsRequest(BaseModel):
    """全局封面设置"""
    font_size: int = 72
    stroke_width: int = 4
    overlay_enabled: bool = True
    default_position: str = 'center'
    default_duration: float = 2.0
    # 新增字段
    font_file: Optional[str] = 'simhei.ttf'
    font_color: str = '#FFFFFF'
    stroke_color: str = '#000000'
    default_template_uuid: Optional[str] = None
    # 效果配置
    glow_enabled: bool = False
    glow_color: str = '#00FFFF'
    glow_radius: int = 10
    shadow_enabled: bool = False
    shadow_color: str = '#000000'
    shadow_offset_x: int = 5
    shadow_offset_y: int = 5
    shadow_blur: int = 8
    gradient_enabled: bool = False
    gradient_colors: List[str] = ['#FF6B6B', '#4ECDC4']
    gradient_direction: str = 'vertical'
    neon_enabled: bool = False
    neon_glow_color: str = '#FF00FF'


class CreateTemplateRequest(BaseModel):
    """创建模板请求"""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    orientation: str = Field(default='vertical', pattern='^(vertical|horizontal)$')
    config_json: Dict[str, Any]


class UpdateTemplateRequest(BaseModel):
    """更新模板请求"""
    name: Optional[str] = None
    description: Optional[str] = None
    config_json: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class EffectPreviewRequest(BaseModel):
    """效果预览请求"""
    text: str = "效果预览"
    font_file: str = "simhei.ttf"
    font_size: int = 72
    font_color: str = "#FFFFFF"
    effect_type: str  # stroke, glow, shadow, gradient, multi_stroke, neon
    effect_config: Dict[str, Any]
    background_color: str = "#333333"
    width: int = 400
    height: int = 200


# ==================== API 接口 ====================

@router.get("/config")
async def get_cover_config(user=Depends(get_current_user)):
    """获取封面全局配置"""
    # 返回默认配置，后续可从数据库或配置文件读取
    return {
        "code": 200,
        "data": {
            "font_size": 72,
            "stroke_width": 4,
            "overlay_enabled": True,
            "default_position": "center",
            "default_duration": 2.0,
            "font_color": "#FFFFFF",
            "stroke_color": "#000000"
        }
    }


@router.put("/config")
async def update_cover_config(settings: CoverSettingsRequest, user=Depends(get_current_user)):
    """更新封面全局配置"""
    if user.user_type != 'admin':
        raise HTTPException(status_code=403, detail="需要管理员权限")

    # TODO: 保存到配置文件或数据库
    return {
        "code": 200,
        "msg": "配置已保存"
    }


@router.post("/generate")
async def generate_cover(request: GenerateCoverRequest, user=Depends(get_current_user)):
    """
    生成封面图片（仅图片，不修改视频）
    """
    if not os.path.exists(request.video_path):
        raise HTTPException(status_code=404, detail="视频文件不存在")

    # 生成输出路径
    if request.output_path:
        output_path = request.output_path
    else:
        base_name = os.path.splitext(request.video_path)[0]
        output_path = f"{base_name}_cover.jpg"

    # 配置
    config = CoverConfig()
    config.text_position = request.position

    # 生成封面
    success = generate_cover_image_only(
        request.video_path,
        request.title,
        output_path,
        config
    )

    if not success:
        raise HTTPException(status_code=500, detail="封面生成失败")

    return {
        "code": 200,
        "msg": "封面生成成功",
        "data": {
            "cover_path": output_path
        }
    }


@router.post("/preview")
async def preview_cover(
    video_path: str = Query(..., description="视频路径"),
    title: str = Query(..., description="封面标题"),
    position: str = Query("center", description="文字位置"),
    user=Depends(get_current_user)
):
    """
    预览封面（生成临时封面图）
    """
    if not os.path.exists(video_path):
        raise HTTPException(status_code=404, detail="视频文件不存在")

    # 临时文件
    import tempfile
    temp_dir = tempfile.gettempdir()
    output_path = os.path.join(temp_dir, f"cover_preview_{os.getpid()}.jpg")

    config = CoverConfig()
    config.text_position = position

    success = generate_cover_image_only(video_path, title, output_path, config)

    if not success:
        raise HTTPException(status_code=500, detail="预览生成失败")

    # 返回 Base64 编码的图片
    import base64
    with open(output_path, 'rb') as f:
        image_data = base64.b64encode(f.read()).decode('utf-8')

    # 清理临时文件
    try:
        os.remove(output_path)
    except:
        pass

    return {
        "code": 200,
        "data": {
            "image_base64": f"data:image/jpeg;base64,{image_data}"
        }
    }


# ==================== 分组任务封面 API ====================

@router.get("/grouped_task/{grouped_task_uuid}")
async def get_grouped_task_cover_config(
    grouped_task_uuid: str,
    db=Depends(get_db),
    user=Depends(get_current_user)
):
    """获取分组任务的封面配置"""
    task = db.query(GroupedTask).filter(
        GroupedTask.grouped_task_uuid == grouped_task_uuid
    ).first()

    if not task:
        raise HTTPException(status_code=404, detail="分组任务不存在")

    # 权限检查
    if user.user_type != 'admin' and task.user_id != user.id:
        raise HTTPException(status_code=403, detail="无权访问")

    return {
        "code": 200,
        "data": {
            "enabled": task.cover_enabled == 'true' if hasattr(task, 'cover_enabled') else False,
            "title": getattr(task, 'cover_title', None) or task.name,
            "position": getattr(task, 'cover_position', 'center'),
            "duration": float(getattr(task, 'cover_duration', '2.0')),
            "cover_image_path": getattr(task, 'cover_image_path', None)
        }
    }


@router.put("/grouped_task/{grouped_task_uuid}")
async def update_grouped_task_cover_config(
    grouped_task_uuid: str,
    config: CoverConfigRequest,
    db=Depends(get_db),
    user=Depends(get_current_user)
):
    """更新分组任务的封面配置"""
    task = db.query(GroupedTask).filter(
        GroupedTask.grouped_task_uuid == grouped_task_uuid
    ).first()

    if not task:
        raise HTTPException(status_code=404, detail="分组任务不存在")

    if user.user_type != 'admin' and task.user_id != user.id:
        raise HTTPException(status_code=403, detail="无权修改")

    task.cover_enabled = 'true' if config.enabled else 'false'
    task.cover_title = config.title
    task.cover_position = config.position
    task.cover_duration = str(config.duration)

    db.commit()

    return {
        "code": 200,
        "msg": "封面配置已更新"
    }


# ==================== 分组混剪封面 API ====================

@router.get("/grouped_mix/{grouped_mix_uuid}")
async def get_grouped_mix_cover_config(
    grouped_mix_uuid: str,
    db=Depends(get_db),
    user=Depends(get_current_user)
):
    """获取分组混剪的封面配置"""
    mix = db.query(GroupedMixVideo).filter(
        GroupedMixVideo.grouped_mix_uuid == grouped_mix_uuid
    ).first()

    if not mix:
        raise HTTPException(status_code=404, detail="分组混剪不存在")

    if user.user_type != 'admin' and mix.user_id != user.id:
        raise HTTPException(status_code=403, detail="无权访问")

    return {
        "code": 200,
        "data": {
            "enabled": mix.cover_enabled == 'true' if hasattr(mix, 'cover_enabled') else False,
            "title": getattr(mix, 'cover_title', None) or mix.name,
            "position": getattr(mix, 'cover_position', 'center'),
            "duration": float(getattr(mix, 'cover_duration', '2.0')),
            "cover_image_path": getattr(mix, 'cover_image_path', None)
        }
    }


@router.put("/grouped_mix/{grouped_mix_uuid}")
async def update_grouped_mix_cover_config(
    grouped_mix_uuid: str,
    config: CoverConfigRequest,
    db=Depends(get_db),
    user=Depends(get_current_user)
):
    """更新分组混剪的封面配置"""
    mix = db.query(GroupedMixVideo).filter(
        GroupedMixVideo.grouped_mix_uuid == grouped_mix_uuid
    ).first()

    if not mix:
        raise HTTPException(status_code=404, detail="分组混剪不存在")

    if user.user_type != 'admin' and mix.user_id != user.id:
        raise HTTPException(status_code=403, detail="无权修改")

    mix.cover_enabled = 'true' if config.enabled else 'false'
    mix.cover_title = config.title
    mix.cover_position = config.position
    mix.cover_duration = str(config.duration)

    db.commit()

    return {
        "code": 200,
        "msg": "封面配置已更新"
    }


@router.post("/grouped_mix/{grouped_mix_uuid}/generate")
async def generate_grouped_mix_cover(
    grouped_mix_uuid: str,
    db=Depends(get_db),
    user=Depends(get_current_user)
):
    """为已完成的分组混剪生成封面"""
    mix = db.query(GroupedMixVideo).filter(
        GroupedMixVideo.grouped_mix_uuid == grouped_mix_uuid
    ).first()

    if not mix:
        raise HTTPException(status_code=404, detail="分组混剪不存在")

    if user.user_type != 'admin' and mix.user_id != user.id:
        raise HTTPException(status_code=403, detail="无权操作")

    if mix.status != 'completed' or not mix.output_file_path:
        raise HTTPException(status_code=400, detail="混剪尚未完成或没有输出文件")

    if not os.path.exists(mix.output_file_path):
        raise HTTPException(status_code=404, detail="视频文件不存在")

    # 获取封面标题
    title = mix.cover_title or mix.name

    # 生成封面图片
    base_name = os.path.splitext(mix.output_file_path)[0]
    cover_path = f"{base_name}_cover.jpg"

    config = CoverConfig()
    config.text_position = mix.cover_position or 'center'
    config.cover_duration = float(mix.cover_duration or '2.0')

    success = generate_cover_image_only(
        mix.output_file_path,
        title,
        cover_path,
        config
    )

    if not success:
        raise HTTPException(status_code=500, detail="封面生成失败")

    # 更新数据库
    mix.cover_image_path = cover_path
    db.commit()

    return {
        "code": 200,
        "msg": "封面生成成功",
        "data": {
            "cover_path": cover_path
        }
    }


# ==================== 模板管理 API ====================

@router.get("/templates")
async def list_cover_templates(
    template_type: Optional[str] = Query(None, description="system/user"),
    orientation: Optional[str] = Query(None, description="vertical/horizontal"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db=Depends(get_db),
    user=Depends(get_current_user)
):
    """
    获取封面模板列表

    - template_type: 筛选类型（system=系统模板, user=用户模板）
    - orientation: 筛选方向（vertical=竖版, horizontal=横版）
    """
    # 获取数据库中的模板
    db_templates = get_cover_templates(
        db,
        user_id=user.id,
        template_type=template_type,
        orientation=orientation
    )

    # 如果没有筛选用户模板，添加系统预设模板
    templates = []
    if template_type != 'user':
        for preset in get_preset_templates():
            if orientation and preset.get('orientation') != orientation:
                continue
            templates.append({
                "template_uuid": f"preset_{preset['name']}",
                "name": preset['name'],
                "description": preset.get('description', ''),
                "template_type": "system",
                "orientation": preset.get('orientation', 'vertical'),
                "config_json": preset.get('config', {}),
                "preview_image_url": None,
                "use_count": 0,
                "is_preset": True
            })

    # 添加数据库中的模板
    for t in db_templates:
        templates.append({
            "template_uuid": t.template_uuid,
            "name": t.name,
            "description": t.description,
            "template_type": t.template_type,
            "orientation": t.orientation,
            "config_json": json.loads(t.config_json) if t.config_json else {},
            "preview_image_url": t.preview_image_path,
            "use_count": t.use_count,
            "is_preset": False,
            "created_time": t.created_time.isoformat() if t.created_time else None
        })

    # 分页
    total = len(templates)
    start = (page - 1) * page_size
    end = start + page_size
    paginated = templates[start:end]

    return {
        "code": 200,
        "data": {
            "templates": paginated,
            "total": total,
            "page": page,
            "page_size": page_size
        }
    }


@router.get("/templates/{template_uuid}")
async def get_template_detail(
    template_uuid: str,
    db=Depends(get_db),
    user=Depends(get_current_user)
):
    """获取模板详情"""
    # 检查是否是预设模板
    if template_uuid.startswith("preset_"):
        preset_name = template_uuid[7:]
        for preset in get_preset_templates():
            if preset['name'] == preset_name:
                return {
                    "code": 200,
                    "data": {
                        "template_uuid": template_uuid,
                        "name": preset['name'],
                        "description": preset.get('description', ''),
                        "template_type": "system",
                        "orientation": preset.get('orientation', 'vertical'),
                        "config_json": preset.get('config', {}),
                        "is_preset": True
                    }
                }
        raise HTTPException(status_code=404, detail="模板不存在")

    # 查询数据库
    template = get_cover_template(db, template_uuid)
    if not template:
        raise HTTPException(status_code=404, detail="模板不存在")

    # 权限检查
    if template.template_type == 'user' and template.user_id != user.id:
        if user.user_type != 'admin':
            raise HTTPException(status_code=403, detail="无权访问")

    return {
        "code": 200,
        "data": {
            "template_uuid": template.template_uuid,
            "name": template.name,
            "description": template.description,
            "template_type": template.template_type,
            "orientation": template.orientation,
            "config_json": json.loads(template.config_json) if template.config_json else {},
            "preview_image_url": template.preview_image_path,
            "use_count": template.use_count,
            "is_preset": False,
            "created_time": template.created_time.isoformat() if template.created_time else None
        }
    }


@router.post("/templates")
async def create_template(
    request: CreateTemplateRequest,
    db=Depends(get_db),
    user=Depends(get_current_user)
):
    """创建用户自定义模板"""
    template = create_cover_template(
        db,
        name=request.name,
        config_json=json.dumps(request.config_json, ensure_ascii=False),
        user_id=user.id,
        template_type='user',
        orientation=request.orientation,
        description=request.description
    )

    return {
        "code": 200,
        "msg": "模板创建成功",
        "data": {
            "template_uuid": template.template_uuid
        }
    }


@router.put("/templates/{template_uuid}")
async def update_template(
    template_uuid: str,
    request: UpdateTemplateRequest,
    db=Depends(get_db),
    user=Depends(get_current_user)
):
    """更新模板"""
    template = get_cover_template(db, template_uuid)
    if not template:
        raise HTTPException(status_code=404, detail="模板不存在")

    # 只能修改自己的用户模板
    if template.template_type == 'system':
        raise HTTPException(status_code=403, detail="系统模板不可修改")
    if template.user_id != user.id and user.user_type != 'admin':
        raise HTTPException(status_code=403, detail="无权修改")

    update_cover_template(
        db,
        template_uuid,
        name=request.name,
        description=request.description,
        config_json=json.dumps(request.config_json, ensure_ascii=False) if request.config_json else None,
        is_active='true' if request.is_active else 'false' if request.is_active is not None else None
    )

    return {"code": 200, "msg": "模板更新成功"}


@router.delete("/templates/{template_uuid}")
async def delete_template(
    template_uuid: str,
    db=Depends(get_db),
    user=Depends(get_current_user)
):
    """删除模板（仅限用户模板）"""
    template = get_cover_template(db, template_uuid)
    if not template:
        raise HTTPException(status_code=404, detail="模板不存在")

    if template.template_type == 'system':
        raise HTTPException(status_code=403, detail="系统模板不可删除")
    if template.user_id != user.id and user.user_type != 'admin':
        raise HTTPException(status_code=403, detail="无权删除")

    delete_cover_template(db, template_uuid)

    return {"code": 200, "msg": "模板删除成功"}


@router.post("/templates/{template_uuid}/duplicate")
async def duplicate_template(
    template_uuid: str,
    db=Depends(get_db),
    user=Depends(get_current_user)
):
    """复制模板为用户模板"""
    # 检查是否是预设模板
    if template_uuid.startswith("preset_"):
        preset_name = template_uuid[7:]
        for preset in get_preset_templates():
            if preset['name'] == preset_name:
                new_template = create_cover_template(
                    db,
                    name=f"{preset['name']} (副本)",
                    config_json=json.dumps(preset.get('config', {}), ensure_ascii=False),
                    user_id=user.id,
                    template_type='user',
                    orientation=preset.get('orientation', 'vertical'),
                    description=preset.get('description')
                )
                return {
                    "code": 200,
                    "msg": "模板复制成功",
                    "data": {"template_uuid": new_template.template_uuid}
                }
        raise HTTPException(status_code=404, detail="模板不存在")

    # 复制数据库模板
    template = get_cover_template(db, template_uuid)
    if not template:
        raise HTTPException(status_code=404, detail="模板不存在")

    new_template = create_cover_template(
        db,
        name=f"{template.name} (副本)",
        config_json=template.config_json,
        user_id=user.id,
        template_type='user',
        orientation=template.orientation,
        description=template.description
    )

    return {
        "code": 200,
        "msg": "模板复制成功",
        "data": {"template_uuid": new_template.template_uuid}
    }


# ==================== 字体管理 API ====================

@router.get("/fonts")
async def list_fonts(
    category: Optional[str] = Query(None, description="字体分类: heiti/kaiti/songti/shouxie/yishu/other"),
    user=Depends(get_current_user)
):
    """获取可用字体列表"""
    font_manager = get_font_manager()
    all_fonts = font_manager.list_available_fonts()

    if category:
        all_fonts = [f for f in all_fonts if f.get('font_category') == category]

    # 检查字体文件是否存在
    available_fonts = []
    for font in all_fonts:
        font_file = font.get('font_file')
        if font_file:
            font_path = font_manager._find_font_path(font_file)
            font_info = {
                **font,
                "available": font_path is not None
            }
            available_fonts.append(font_info)

    return {
        "code": 200,
        "data": {
            "fonts": available_fonts,
            "categories": font_manager.get_font_categories()
        }
    }


@router.get("/fonts/{font_file}/preview")
async def preview_font(
    font_file: str,
    text: str = Query("预览文字 ABC 123", description="预览文字"),
    size: int = Query(48, ge=12, le=120, description="字体大小"),
    user=Depends(get_current_user)
):
    """预览字体效果（返回Base64图片）"""
    font_manager = get_font_manager()

    try:
        font = font_manager.get_font(font_file, size)
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"字体不可用: {e}")

    # 创建预览图片
    width, height = 400, 80
    img = Image.new('RGB', (width, height), (50, 50, 50))
    draw = ImageDraw.Draw(img)

    # 计算文字位置（居中）
    bbox = draw.textbbox((0, 0), text, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]
    x = (width - text_width) // 2
    y = (height - text_height) // 2

    draw.text((x, y), text, font=font, fill=(255, 255, 255))

    # 转换为Base64
    import io
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    image_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')

    return {
        "code": 200,
        "data": {
            "image_base64": f"data:image/png;base64,{image_base64}",
            "font_file": font_file,
            "size": size
        }
    }


# ==================== 效果预览 API ====================

@router.post("/preview/effect")
async def preview_effect(
    request: EffectPreviewRequest,
    user=Depends(get_current_user)
):
    """
    预览单个效果

    effect_type 可选值:
    - stroke: 描边效果
    - glow: 发光效果
    - shadow: 阴影效果
    - gradient: 渐变效果
    - multi_stroke: 多层描边
    - neon: 霓虹效果
    """
    font_manager = get_font_manager()
    font = font_manager.get_font(request.font_file, request.font_size)

    # 创建背景
    bg_color = CoverEffects.hex_to_rgb(request.background_color)
    img = Image.new('RGBA', (request.width, request.height), (*bg_color, 255))

    # 计算文字位置
    temp_draw = ImageDraw.Draw(img)
    bbox = temp_draw.textbbox((0, 0), request.text, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]
    x = (request.width - text_width) // 2
    y = (request.height - text_height) // 2
    position = (x, y)

    # 根据效果类型渲染
    font_color = CoverEffects.hex_to_rgb(request.font_color)
    effect_config = request.effect_config

    if request.effect_type == 'gradient':
        colors = [CoverEffects.hex_to_rgb(c) for c in effect_config.get('colors', ['#FF6B6B', '#4ECDC4'])]
        direction = effect_config.get('direction', 'vertical')
        text_layer = CoverEffects.create_gradient_text(
            request.text, font, (request.width, request.height),
            colors, direction, position
        )
        img = Image.alpha_composite(img, text_layer)

    elif request.effect_type == 'glow':
        # 先绘制文字
        text_layer = Image.new('RGBA', (request.width, request.height), (0, 0, 0, 0))
        text_draw = ImageDraw.Draw(text_layer)
        text_draw.text(position, request.text, font=font, fill=(*font_color, 255))

        glow_color = CoverEffects.hex_to_rgb(effect_config.get('color', '#00FFFF'))
        text_layer = CoverEffects.create_glow_effect(
            text_layer, glow_color,
            effect_config.get('radius', 10),
            effect_config.get('intensity', 0.8)
        )
        img = Image.alpha_composite(img, text_layer)

    elif request.effect_type == 'shadow':
        text_layer = Image.new('RGBA', (request.width, request.height), (0, 0, 0, 0))
        text_draw = ImageDraw.Draw(text_layer)
        text_draw.text(position, request.text, font=font, fill=(*font_color, 255))

        shadow_color = CoverEffects.hex_to_rgb(effect_config.get('color', '#000000'))
        opacity = int(effect_config.get('opacity', 0.6) * 255)
        text_layer = CoverEffects.create_shadow_effect(
            text_layer,
            (*shadow_color, opacity),
            (effect_config.get('offset_x', 5), effect_config.get('offset_y', 5)),
            effect_config.get('blur', 8)
        )
        img = Image.alpha_composite(img, text_layer)

    elif request.effect_type == 'neon':
        text_layer = Image.new('RGBA', (request.width, request.height), (0, 0, 0, 0))
        text_draw = ImageDraw.Draw(text_layer)
        text_draw.text(position, request.text, font=font, fill=(255, 255, 255, 255))

        core_color = CoverEffects.hex_to_rgb(effect_config.get('core_color', '#FFFFFF'))
        glow_color = CoverEffects.hex_to_rgb(effect_config.get('glow_color', '#FF00FF'))
        text_layer = CoverEffects.create_neon_effect(
            text_layer, core_color, glow_color,
            effect_config.get('glow_layers', 3),
            effect_config.get('glow_spread', 8)
        )
        img = Image.alpha_composite(img, text_layer)

    elif request.effect_type == 'multi_stroke':
        text_layer = Image.new('RGBA', (request.width, request.height), (0, 0, 0, 0))
        text_draw = ImageDraw.Draw(text_layer)
        layers = effect_config.get('layers', [{"color": "#000000", "width": 4}])
        CoverEffects.draw_multi_stroke(text_draw, position, request.text, font, layers, font_color)
        img = Image.alpha_composite(img, text_layer)

    else:  # stroke (default)
        draw = ImageDraw.Draw(img)
        stroke_color = CoverEffects.hex_to_rgb(effect_config.get('stroke_color', '#000000'))
        stroke_width = effect_config.get('stroke_width', 4)

        # 绘制描边
        for dx in range(-stroke_width, stroke_width + 1):
            for dy in range(-stroke_width, stroke_width + 1):
                if dx != 0 or dy != 0:
                    draw.text((x + dx, y + dy), request.text, font=font, fill=stroke_color)
        draw.text(position, request.text, font=font, fill=font_color)

    # 转换为Base64
    import io
    buffer = io.BytesIO()
    img_rgb = img.convert('RGB')
    img_rgb.save(buffer, format='JPEG', quality=90)
    image_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')

    return {
        "code": 200,
        "data": {
            "image_base64": f"data:image/jpeg;base64,{image_base64}"
        }
    }


@router.post("/preview/template")
async def preview_template(
    template_uuid: Optional[str] = None,
    config: Optional[Dict[str, Any]] = None,
    title: str = Query("模板预览效果", description="预览标题"),
    background_color: str = Query("#667eea", description="背景颜色"),
    db=Depends(get_db),
    user=Depends(get_current_user)
):
    """
    预览完整模板效果

    可以：
    1. 传入 template_uuid 预览已有模板
    2. 传入 config 预览自定义配置
    """
    # 获取配置
    if template_uuid:
        if template_uuid.startswith("preset_"):
            preset_name = template_uuid[7:]
            for preset in get_preset_templates():
                if preset['name'] == preset_name:
                    config = preset.get('config', {})
                    break
            else:
                raise HTTPException(status_code=404, detail="模板不存在")
        else:
            template = get_cover_template(db, template_uuid)
            if not template:
                raise HTTPException(status_code=404, detail="模板不存在")
            config = json.loads(template.config_json) if template.config_json else {}

    if not config:
        config = {}

    # 创建 CoverConfig
    cover_config = CoverConfig.from_dict(config)

    # 创建预览背景
    bg_color = CoverEffects.hex_to_rgb(background_color)
    # 使用较小的预览尺寸
    preview_width = cover_config.width // 4
    preview_height = cover_config.height // 4
    preview_font_size = cover_config.font_size // 4

    bg = Image.new('RGBA', (preview_width, preview_height), (*bg_color, 255))

    # 添加遮罩
    if cover_config.overlay_enabled:
        overlay = Image.new('RGBA', bg.size, cover_config.overlay_color)
        bg = Image.alpha_composite(bg, overlay)

    # 临时修改字体大小
    original_font_size = cover_config.font_size
    cover_config.font_size = preview_font_size
    cover_config.width = preview_width
    cover_config.height = preview_height

    # 生成封面
    generator = CoverGenerator(cover_config)
    temp_draw = ImageDraw.Draw(bg)

    # 计算文字位置
    lines = generator._wrap_text(title, int(preview_width * 0.85), temp_draw)
    line_height = int(preview_font_size * cover_config.line_spacing)
    total_text_height = len(lines) * line_height

    if cover_config.text_position == 'top':
        start_y = int(preview_height * 0.15)
    elif cover_config.text_position == 'bottom':
        start_y = int(preview_height * 0.7) - total_text_height // 2
    else:
        start_y = (preview_height - total_text_height) // 2

    # 检查是否使用高级效果
    effects = cover_config.effects
    use_advanced = effects and (
        effects.glow_enabled or effects.shadow_enabled or
        effects.gradient_enabled or effects.neon_enabled or
        effects.multi_stroke_enabled
    )

    if use_advanced:
        text_layer = generator._render_text_with_effects(lines, start_y, line_height)
        bg = Image.alpha_composite(bg, text_layer)
    else:
        draw = ImageDraw.Draw(bg)
        for i, line in enumerate(lines):
            bbox = draw.textbbox((0, 0), line, font=generator._font)
            text_width = bbox[2] - bbox[0]
            x = (preview_width - text_width) // 2
            y = start_y + i * line_height
            generator._draw_text_with_stroke(
                draw, (x, y), line, generator._font,
                cover_config.font_color,
                cover_config.stroke_color,
                max(1, cover_config.stroke_width // 4)
            )

    # 转换为Base64
    import io
    buffer = io.BytesIO()
    bg_rgb = bg.convert('RGB')
    bg_rgb.save(buffer, format='JPEG', quality=90)
    image_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')

    return {
        "code": 200,
        "data": {
            "image_base64": f"data:image/jpeg;base64,{image_base64}",
            "width": preview_width,
            "height": preview_height
        }
    }


# ==================== 方向配置 API ====================

@router.get("/orientations")
async def get_orientations(user=Depends(get_current_user)):
    """获取可用的方向配置"""
    return {
        "code": 200,
        "data": ORIENTATION_CONFIGS
    }


# ==================== 装饰元素 API ====================

class DecorationPreviewRequest(BaseModel):
    """装饰元素预览请求"""
    decoration_type: str = "emoji"  # emoji, shape
    content: str  # emoji字符或shape名称
    size: int = 64
    color: Optional[str] = None  # 用于shape
    background_color: str = "#333333"


class BubblePreviewRequest(BaseModel):
    """气泡框预览请求"""
    text: str = "这是气泡文字"
    style: str = "round"  # round, cloud, explosion, thought, rectangle
    background_color: str = "#FFFFFF"
    border_color: str = "#000000"
    border_width: int = 3
    corner_radius: int = 20
    font_file: str = "simhei.ttf"
    font_size: int = 24
    shadow_enabled: bool = True


class BackgroundFilterRequest(BaseModel):
    """背景滤镜请求"""
    filter_type: str  # blur, gaussian_blur, color_overlay, vignette, etc.
    intensity: float = 0.5
    color: Optional[str] = None
    gradient_colors: Optional[List[str]] = None
    gradient_direction: str = "vertical"


@router.get("/decorations/emojis")
async def get_preset_emojis_list(user=Depends(get_current_user)):
    """获取预设emoji列表"""
    return {
        "code": 200,
        "data": {
            "categories": PRESET_EMOJIS,
            "all": get_all_emojis()
        }
    }


@router.get("/decorations/shapes")
async def get_preset_shapes_list(user=Depends(get_current_user)):
    """获取预设形状列表"""
    return {
        "code": 200,
        "data": {
            "shapes": list(PRESET_SHAPES.keys()),
            "details": PRESET_SHAPES
        }
    }


@router.post("/decorations/preview")
async def preview_decoration(
    request: DecorationPreviewRequest,
    user=Depends(get_current_user)
):
    """预览装饰元素"""
    manager = CoverDecorationManager()

    # 创建背景
    bg_color = CoverEffects.hex_to_rgb(request.background_color)
    canvas_size = request.size + 40  # 添加边距
    img = Image.new('RGBA', (canvas_size, canvas_size), (*bg_color, 255))

    if request.decoration_type == "emoji":
        element = DecorationElement(
            type=DecorationType.EMOJI,
            content=request.content,
            position=(20, 20),
            size=request.size
        )
    elif request.decoration_type == "shape":
        element = DecorationElement(
            type=DecorationType.SHAPE,
            content=request.content,
            position=(20, 20),
            size=request.size
        )
    else:
        raise HTTPException(status_code=400, detail="不支持的装饰类型")

    # 渲染装饰元素
    decoration_img = manager.decoration_renderer.render_decoration(element)
    img.paste(decoration_img, element.position, decoration_img)

    # 转换为Base64
    import io
    buffer = io.BytesIO()
    img_rgb = img.convert('RGB')
    img_rgb.save(buffer, format='PNG')
    image_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')

    return {
        "code": 200,
        "data": {
            "image_base64": f"data:image/png;base64,{image_base64}"
        }
    }


# ==================== 气泡框 API ====================

@router.get("/bubbles/styles")
async def get_bubble_styles(user=Depends(get_current_user)):
    """获取可用的气泡框样式"""
    styles = [
        {"id": "round", "name": "圆角矩形", "description": "经典圆角气泡"},
        {"id": "rectangle", "name": "直角矩形", "description": "简洁方形气泡"},
        {"id": "cloud", "name": "云朵形", "description": "轻松可爱风格"},
        {"id": "explosion", "name": "爆炸形", "description": "强调惊讶效果"},
        {"id": "thought", "name": "思考泡泡", "description": "表示思考内容"},
    ]
    return {
        "code": 200,
        "data": styles
    }


@router.post("/bubbles/preview")
async def preview_bubble(
    request: BubblePreviewRequest,
    user=Depends(get_current_user)
):
    """预览气泡框效果"""
    manager = CoverDecorationManager()
    font_manager = get_font_manager()

    # 获取字体
    try:
        font = font_manager.get_font(request.font_file, request.font_size)
    except Exception:
        font = font_manager.get_font("simhei.ttf", request.font_size)

    # 解析颜色
    bg_color = CoverEffects.hex_to_rgb(request.background_color)
    border_color = CoverEffects.hex_to_rgb(request.border_color)

    # 配置气泡框
    style_map = {
        "round": BubbleStyle.ROUND,
        "rectangle": BubbleStyle.RECTANGLE,
        "cloud": BubbleStyle.CLOUD,
        "explosion": BubbleStyle.EXPLOSION,
        "thought": BubbleStyle.THOUGHT,
    }
    bubble_style = style_map.get(request.style, BubbleStyle.ROUND)

    config = BubbleConfig(
        style=bubble_style,
        background_color=(*bg_color, 230),
        border_color=border_color,
        border_width=request.border_width,
        corner_radius=request.corner_radius,
        padding=20,
        shadow_enabled=request.shadow_enabled
    )

    # 渲染气泡框
    bubble_img = manager.render_bubble_with_text(request.text, font, config)

    # 添加背景
    canvas_width = bubble_img.width + 40
    canvas_height = bubble_img.height + 40
    canvas = Image.new('RGBA', (canvas_width, canvas_height), (50, 50, 50, 255))
    paste_x = (canvas_width - bubble_img.width) // 2
    paste_y = (canvas_height - bubble_img.height) // 2
    canvas.paste(bubble_img, (paste_x, paste_y), bubble_img)

    # 转换为Base64
    import io
    buffer = io.BytesIO()
    canvas_rgb = canvas.convert('RGB')
    canvas_rgb.save(buffer, format='PNG')
    image_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')

    return {
        "code": 200,
        "data": {
            "image_base64": f"data:image/png;base64,{image_base64}",
            "width": bubble_img.width,
            "height": bubble_img.height
        }
    }


# ==================== 背景滤镜 API ====================

@router.get("/filters")
async def get_available_filters(user=Depends(get_current_user)):
    """获取可用的背景滤镜"""
    filter_types = [
        {"id": "blur", "name": "模糊", "description": "简单模糊效果"},
        {"id": "gaussian_blur", "name": "高斯模糊", "description": "柔和模糊效果"},
        {"id": "color_overlay", "name": "颜色叠加", "description": "添加颜色滤镜"},
        {"id": "gradient_overlay", "name": "渐变叠加", "description": "添加渐变色滤镜"},
        {"id": "vignette", "name": "暗角", "description": "边缘变暗效果"},
        {"id": "brightness", "name": "亮度", "description": "调整图片亮度"},
        {"id": "contrast", "name": "对比度", "description": "调整图片对比度"},
        {"id": "saturation", "name": "饱和度", "description": "调整颜色饱和度"},
        {"id": "grayscale", "name": "灰度", "description": "黑白效果"},
        {"id": "sepia", "name": "怀旧", "description": "棕褐色怀旧效果"},
        {"id": "warm", "name": "暖色调", "description": "温暖的色调"},
        {"id": "cool", "name": "冷色调", "description": "清冷的色调"},
        {"id": "vintage", "name": "复古", "description": "复古电影效果"},
    ]

    return {
        "code": 200,
        "data": {
            "filter_types": filter_types,
            "presets": list(PRESET_FILTERS.keys())
        }
    }


@router.get("/filters/presets")
async def get_filter_presets(user=Depends(get_current_user)):
    """获取预设滤镜"""
    presets = []
    for name, config in PRESET_FILTERS.items():
        presets.append({
            "name": name,
            "filter_type": config.get("filter_type"),
            "intensity": config.get("intensity", 0.5),
            "config": config
        })
    return {
        "code": 200,
        "data": presets
    }


@router.post("/filters/preview")
async def preview_filter(
    request: BackgroundFilterRequest,
    background_image: Optional[str] = Query(None, description="背景图片Base64或使用默认渐变"),
    user=Depends(get_current_user)
):
    """预览背景滤镜效果"""
    manager = CoverDecorationManager()

    # 创建或加载背景图片
    preview_size = (400, 300)
    if background_image and background_image.startswith("data:image"):
        # 解析Base64图片
        try:
            import re
            base64_data = re.sub(r'^data:image/\w+;base64,', '', background_image)
            import io
            img_data = base64.b64decode(base64_data)
            img = Image.open(io.BytesIO(img_data)).convert('RGBA')
            img = img.resize(preview_size)
        except Exception:
            img = _create_gradient_background(preview_size)
    else:
        img = _create_gradient_background(preview_size)

    # 创建滤镜配置
    try:
        filter_type = BackgroundFilterType(request.filter_type)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"不支持的滤镜类型: {request.filter_type}")

    color = CoverEffects.hex_to_rgb(request.color) if request.color else None
    gradient_colors = [CoverEffects.hex_to_rgb(c) for c in request.gradient_colors] if request.gradient_colors else None

    config = BackgroundFilterConfig(
        filter_type=filter_type,
        intensity=request.intensity,
        color=color,
        gradient_colors=gradient_colors,
        gradient_direction=request.gradient_direction
    )

    # 应用滤镜
    filtered = manager.apply_background_filter(img, config)

    # 转换为Base64
    import io
    buffer = io.BytesIO()
    filtered_rgb = filtered.convert('RGB')
    filtered_rgb.save(buffer, format='JPEG', quality=90)
    image_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')

    return {
        "code": 200,
        "data": {
            "image_base64": f"data:image/jpeg;base64,{image_base64}"
        }
    }


@router.post("/filters/preset/{preset_name}/preview")
async def preview_preset_filter(
    preset_name: str,
    background_image: Optional[str] = Query(None, description="背景图片Base64"),
    user=Depends(get_current_user)
):
    """预览预设滤镜效果"""
    if preset_name not in PRESET_FILTERS:
        raise HTTPException(status_code=404, detail=f"预设滤镜不存在: {preset_name}")

    manager = CoverDecorationManager()

    # 创建或加载背景图片
    preview_size = (400, 300)
    if background_image and background_image.startswith("data:image"):
        try:
            import re
            base64_data = re.sub(r'^data:image/\w+;base64,', '', background_image)
            import io
            img_data = base64.b64decode(base64_data)
            img = Image.open(io.BytesIO(img_data)).convert('RGBA')
            img = img.resize(preview_size)
        except Exception:
            img = _create_gradient_background(preview_size)
    else:
        img = _create_gradient_background(preview_size)

    # 应用预设滤镜
    filtered = manager.apply_preset_filter(img, preset_name)

    # 转换为Base64
    import io
    buffer = io.BytesIO()
    filtered_rgb = filtered.convert('RGB')
    filtered_rgb.save(buffer, format='JPEG', quality=90)
    image_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')

    return {
        "code": 200,
        "data": {
            "image_base64": f"data:image/jpeg;base64,{image_base64}",
            "preset_name": preset_name
        }
    }


def _create_gradient_background(size: Tuple[int, int]) -> Image.Image:
    """创建渐变背景用于预览"""
    width, height = size
    img = Image.new('RGBA', size, (0, 0, 0, 0))

    # 创建紫蓝渐变
    for y in range(height):
        ratio = y / height
        r = int(102 + (118 - 102) * ratio)
        g = int(126 + (75 - 126) * ratio)
        b = int(234 + (162 - 234) * ratio)
        for x in range(width):
            img.putpixel((x, y), (r, g, b, 255))

    return img
