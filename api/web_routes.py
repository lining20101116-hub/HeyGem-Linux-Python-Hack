"""
Web页面路由模块
包含所有的HTML页面路由
"""

from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from typing import Optional

from database import get_db_session, User, get_system_setting
from auth import (
    require_login, require_admin, get_optional_current_user,
    require_login_page, require_admin_page, PageRedirectException
)
from config_manager import get_download_url_prefix, get_upload_base_prefix

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(tags=["Web页面"])

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()

# 初始化模板
templates = Jinja2Templates(directory="templates")


def get_app_name(db: Session) -> str:
    """获取应用名称"""
    try:
        app_name_setting = get_system_setting(db, "app_name")
        if app_name_setting:
            return app_name_setting.setting_value
        else:
            return "HeyGem管理系统"  # 默认应用名称
    except Exception as e:
        logger.error(f"获取应用名称失败: {str(e)}")
        return "HeyGem管理系统"  # 默认应用名称

@router.get("/")
async def index(request: Request, current_user: Optional[User] = Depends(get_optional_current_user)):
    """首页"""
    if current_user:
        if current_user.is_admin():
            return RedirectResponse(url="/admin/dashboard")
        else:
            return RedirectResponse(url="/user/dashboard")
    return RedirectResponse(url="/login")

@router.get("/login")
async def login_page(request: Request, current_user: Optional[User] = Depends(get_optional_current_user), db: Session = Depends(get_db_with_pool)):
    """登录页面"""
    # 如果已经登录，重定向到相应的仪表板
    if current_user:
        if current_user.is_admin():
            return RedirectResponse(url="/admin/dashboard")
        else:
            return RedirectResponse(url="/user/dashboard")

    app_name = get_app_name(db)
    return templates.TemplateResponse("login.html", {"request": request, "app_name": app_name})

@router.get("/admin/login")
async def admin_login_page(request: Request, current_user: Optional[User] = Depends(get_optional_current_user), db: Session = Depends(get_db_with_pool)):
    """管理员登录页面"""
    try:
        # 如果已经是管理员用户，重定向到仪表板
        if current_user and current_user.is_admin():
            return RedirectResponse(url="/admin/dashboard")

        # 确保不传递 user 参数，这样 base.html 会显示 login_content 块
        logger.info("渲染管理员登录页面")
        app_name = get_app_name(db)
        response = templates.TemplateResponse("admin_login.html", {"request": request, "app_name": app_name})
        logger.info("管理员登录页面渲染成功")
        return response
    except Exception as e:
        logger.error(f"管理员登录页面渲染失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"页面渲染失败: {str(e)}")

# 管理员页面路由
@router.get("/admin/dashboard")
async def admin_dashboard(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """管理员仪表板"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_dashboard.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/materials")
async def admin_materials_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """素材管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_materials.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name,
        "upload_base_prefix": get_upload_base_prefix()
    })

@router.get("/admin/users")
async def admin_users_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """用户管理页面"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_users.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/models")
async def admin_models_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """模型管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_models.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/tasks")
async def admin_tasks_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """任务管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_tasks.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/video_models")
async def admin_video_models_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """视频形象管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_video_models.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/mix_videos")
async def admin_mix_videos_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """混剪管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_mix_videos.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name,
        "download_url_prefix": get_download_url_prefix()
    })

@router.get("/admin/system_settings")
async def admin_system_settings_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """系统设置管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_system_settings.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/groups")
async def admin_groups_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """分组管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_groups.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/grouped_digital_humans")
async def admin_grouped_digital_humans_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """分组数字人管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_grouped_digital_humans.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/grouped_tasks")
async def admin_grouped_tasks_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """分组任务管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_grouped_tasks.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/grouped_materials")
async def admin_grouped_materials_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """分组素材管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_grouped_materials.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/grouped_mix_videos")
async def admin_grouped_mix_videos_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """分组混剪管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_grouped_mix_videos.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/wanggan_settings")
async def admin_wanggan_settings_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """网感设置管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_wanggan_settings.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/kaipai_settings")
async def admin_kaipai_settings_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """开拍配置管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_kaipai_settings.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/wanggan_health")
async def admin_wanggan_health_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """网感效果健康监控页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_wanggan_health.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/audio_trim")
async def admin_audio_trim_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """音频尾部静音裁剪设置页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_audio_trim.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/video_synthesizer")
async def admin_video_synthesizer_page(request: Request, current_user: User = Depends(require_admin_page)):
    """视频合成器管理页面（管理员）"""
    return templates.TemplateResponse("admin_video_synthesizer.html", {
        "request": request,
        "user": current_user
    })

@router.get("/admin/video_settings")
async def admin_video_settings_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """视频输出设置页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_video_settings.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/gpu_monitor")
async def admin_gpu_monitor_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """GPU监控页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_gpu_monitor.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/gpu_model_manager")
async def admin_gpu_model_manager_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """GPU模型管理与预测性加载页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_gpu_model_manager.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

# 用户页面路由
@router.get("/user/dashboard")
async def user_dashboard(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """用户仪表板"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_dashboard.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/user/materials")
async def user_materials_page(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """素材管理页面（用户）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_materials.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name,
        "upload_base_prefix": get_upload_base_prefix()
    })

@router.get("/user/models")
async def user_models_page(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """模型管理页面（用户）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_models.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/user/tasks")
async def user_tasks_page(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """任务管理页面（用户）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_tasks.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/user/video_models")
async def user_video_models_page(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """视频形象管理页面（用户）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_video_models.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/user/mix_videos")
async def user_mix_videos_page(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """用户混剪管理页面"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_mix_videos.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name,
        "download_url_prefix": get_download_url_prefix()
    })

@router.get("/user/groups")
async def user_groups_page(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """我的分组页面"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_groups.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/user/grouped_digital_humans")
async def user_grouped_digital_humans_page(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """分组数字人管理页面"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_grouped_digital_humans.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/user/grouped_tasks")
async def user_grouped_tasks_page(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """分组任务管理页面"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_grouped_tasks.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/user/grouped_materials")
async def user_grouped_materials_page(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """分组素材管理页面"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_grouped_materials.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/user/grouped_mix_videos")
async def user_grouped_mix_videos_page(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """分组混剪管理页面"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_grouped_mix_videos.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/user/python_batch")
async def user_python_batch_page(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """Python批量处理页面（用户）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_python_batch.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/python_batch")
async def admin_python_batch_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """Python批量处理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_python_batch.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/material_sync")
async def admin_material_sync_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """素材同步管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_material_sync.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/cleanup")
async def admin_cleanup_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """数据清理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_cleanup.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/user/cleanup")
async def user_cleanup_page(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """数据清理页面（用户）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_cleanup.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/admin/bgm_settings")
async def admin_bgm_settings_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """BGM背景音乐设置页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_bgm_settings.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })

@router.get("/vocal_separation")
async def vocal_separation_page(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """人声分离工具页面（所有登录用户）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("vocal_separation.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })


@router.get("/admin/cover_settings")
async def admin_cover_settings_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """视频封面设置页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("admin_cover_settings.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })


@router.get("/user/capcut_templates")
async def user_capcut_templates_page(request: Request, current_user: User = Depends(require_login_page), db: Session = Depends(get_db_with_pool)):
    """CapCut模板管理页面（用户）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_capcut_templates.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })


@router.get("/admin/capcut_templates")
async def admin_capcut_templates_page(request: Request, current_user: User = Depends(require_admin_page), db: Session = Depends(get_db_with_pool)):
    """CapCut模板管理页面（管理员）"""
    app_name = get_app_name(db)
    return templates.TemplateResponse("user_capcut_templates.html", {
        "request": request,
        "user": current_user,
        "app_name": app_name
    })