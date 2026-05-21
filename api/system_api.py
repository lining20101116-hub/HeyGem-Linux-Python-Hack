"""
系统设置API模块 (api/system_api.py)
===================================

本模块提供系统配置管理的RESTful API接口，包括：

1. 系统设置管理
   - GET /api/system_settings - 获取所有系统设置
   - GET /api/system_settings/{key} - 获取指定设置
   - POST /api/system_settings - 创建/更新设置
   - DELETE /api/system_settings/{key} - 删除设置

2. 路径配置管理
   - GET /api/path_config - 获取路径配置
   - POST /api/path_config - 更新路径配置

3. 分组混剪输出格式
   - GET /api/grouped_mix/output_format - 获取输出格式
   - POST /api/grouped_mix/output_format - 更新输出格式

4. 视频输出配置 (新增)
   - GET /api/video_output_config - 获取视频输出配置
   - POST /api/video_output_config - 更新视频输出配置
   - POST /api/video_synthesis_config - 更新视频合成配置

权限要求:
--------
所有接口均需要管理员权限 (require_admin)

配置文件:
--------
config/config.ini

相关文档:
--------
docs/VIDEO_OUTPUT_SETTINGS.md

作者: HeyGem Team
版本: 2.0
更新日期: 2024-12
"""

import os
import configparser
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import text
from pydantic import BaseModel, Field
from typing import Optional, List
import platform

from database import (
    get_db_session, User, SystemSetting,
    get_system_setting, get_all_system_settings, create_or_update_system_setting, delete_system_setting,
    EncodingStats, create_encoding_stat, get_encoding_stats, get_encoding_stats_count,
    get_encoding_stats_summary, get_recent_fallbacks, delete_old_encoding_stats,
    GpuModelStats, GpuModelLifecycleLog
)
from auth import require_admin, require_login
from config_manager import get_result_dir, get_temp_dir, get_data_dir, get_paths_config

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

# FastAPI路由器 - 所有接口前缀为 /api
router = APIRouter(prefix="/api", tags=["系统设置"])

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()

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

class SystemSettingRequest(BaseModel):
    setting_key: str = Field(..., description="设置键名")
    setting_value: str = Field(..., description="设置值")
    setting_type: str = Field(default="text", description="设置类型")
    description: Optional[str] = Field(None, description="设置描述")

@router.get("/system_settings")
async def get_system_settings(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """获取所有系统设置（管理员）"""
    settings = get_all_system_settings(db)
    return {
        "code": 200,
        "data": [
            {
                "id": setting.id,
                "setting_key": setting.setting_key,
                "setting_value": setting.setting_value,
                "setting_type": setting.setting_type,
                "description": setting.description,
                "created_time": setting.created_time.isoformat(),
                "updated_time": setting.updated_time.isoformat()
            }
            for setting in settings
        ]
    }

@router.get("/system_settings/{setting_key}")
async def get_system_setting_by_key(
    setting_key: str,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """根据键名获取系统设置（管理员）"""
    setting = get_system_setting(db, setting_key)
    if not setting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="设置项不存在"
        )

    return {
        "code": 200,
        "data": {
            "id": setting.id,
            "setting_key": setting.setting_key,
            "setting_value": setting.setting_value,
            "setting_type": setting.setting_type,
            "description": setting.description,
            "created_time": setting.created_time.isoformat(),
            "updated_time": setting.updated_time.isoformat()
        }
    }

@router.post("/system_settings")
async def create_or_update_system_setting_api(
    request: SystemSettingRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """创建或更新系统设置（管理员）"""
    try:
        setting = create_or_update_system_setting(
            db,
            request.setting_key,
            request.setting_value,
            request.setting_type,
            request.description
        )

        return {
            "code": 200,
            "msg": "系统设置保存成功",
            "data": {
                "id": setting.id,
                "setting_key": setting.setting_key,
                "setting_value": setting.setting_value,
                "setting_type": setting.setting_type,
                "description": setting.description
            }
        }
    except Exception as e:
        logger.error(f"保存系统设置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"保存失败: {str(e)}"
        )

@router.delete("/system_settings/{setting_key}")
async def delete_system_setting_api(
    setting_key: str,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """删除系统设置（管理员）"""
    try:
        success = delete_system_setting(db, setting_key)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="设置项不存在"
            )

        return {
            "code": 200,
            "msg": "系统设置删除成功"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除系统设置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除失败: {str(e)}"
        )


# ============ 路径配置 API ============

class PathConfigRequest(BaseModel):
    result_dir: str = Field(..., description="视频输出目录")
    temp_dir: str = Field(..., description="临时文件目录")
    data_dir: str = Field(..., description="数据目录")


def update_config_ini(section: str, key: str, value: str) -> bool:
    """更新config.ini文件中的配置项"""
    config_path = os.path.join("config", "config.ini")

    config = configparser.ConfigParser()
    if os.path.exists(config_path):
        config.read(config_path, encoding='utf-8')

    if not config.has_section(section):
        config.add_section(section)

    config.set(section, key, value)

    with open(config_path, 'w', encoding='utf-8') as f:
        config.write(f)

    return True


@router.get("/path_config")
async def get_path_config(
    current_user: User = Depends(require_admin)
):
    """获取路径配置（管理员）"""
    try:
        paths = get_paths_config()

        # 获取绝对路径用于显示
        result_dir_abs = os.path.abspath(paths['result_dir'])
        temp_dir_abs = os.path.abspath(paths['temp_dir'])
        data_dir_abs = os.path.abspath(paths['data_dir'])

        return {
            "code": 200,
            "data": {
                "result_dir": paths['result_dir'],
                "temp_dir": paths['temp_dir'],
                "data_dir": paths['data_dir'],
                "result_dir_abs": result_dir_abs,
                "temp_dir_abs": temp_dir_abs,
                "data_dir_abs": data_dir_abs
            }
        }
    except Exception as e:
        logger.error(f"获取路径配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取配置失败: {str(e)}"
        )


@router.post("/path_config")
async def update_path_config(
    request: PathConfigRequest,
    current_user: User = Depends(require_admin)
):
    """更新路径配置（管理员）"""
    try:
        # 验证路径
        for path_name, path_value in [
            ("result_dir", request.result_dir),
            ("temp_dir", request.temp_dir),
            ("data_dir", request.data_dir)
        ]:
            # 尝试创建目录
            try:
                os.makedirs(path_value, exist_ok=True)
            except Exception as e:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"路径 {path_name} 无效或无法创建: {str(e)}"
                )

        # 更新配置文件
        update_config_ini("PATHS", "result_dir", request.result_dir)
        update_config_ini("PATHS", "temp_dir", request.temp_dir)
        update_config_ini("PATHS", "data_dir", request.data_dir)

        logger.info(f"路径配置已更新: result_dir={request.result_dir}, temp_dir={request.temp_dir}, data_dir={request.data_dir}")

        return {
            "code": 200,
            "msg": "路径配置保存成功，重启服务后生效",
            "data": {
                "result_dir": request.result_dir,
                "temp_dir": request.temp_dir,
                "data_dir": request.data_dir
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新路径配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"保存失败: {str(e)}"
        )


# ==================== 孤儿任务巡检服务 API ====================

@router.get("/admin/orphan-patrol/status", summary="获取孤儿任务巡检服务状态")
async def get_orphan_patrol_status(admin: User = Depends(require_admin)):
    """获取孤儿任务巡检服务的运行状态"""
    try:
        from orphan_task_patrol import get_orphan_patrol_service
        service = get_orphan_patrol_service()
        return {
            "code": 200,
            "msg": "success",
            "data": service.get_status()
        }
    except Exception as e:
        logger.error(f"获取巡检服务状态失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/admin/orphan-patrol/run", summary="立即执行孤儿任务巡检")
async def run_orphan_patrol_now(admin: User = Depends(require_admin)):
    """立即执行一次孤儿任务巡检（不影响定时巡检）"""
    try:
        from orphan_task_patrol import get_orphan_patrol_service
        service = get_orphan_patrol_service()
        result = service.patrol_now()
        return {
            "code": 200,
            "msg": "巡检完成",
            "data": result
        }
    except Exception as e:
        logger.error(f"执行巡检失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/admin/task-state/{task_uuid}", summary="获取任务状态追踪信息")
async def get_task_state_info(task_uuid: str, admin: User = Depends(require_admin)):
    """获取指定任务的状态追踪信息（Redis中的详细状态）"""
    try:
        from task_state_tracker import get_task_state_tracker
        tracker = get_task_state_tracker()

        task_state = tracker.get_task_state(task_uuid)
        segments_state = tracker.get_segments_state(task_uuid)

        if not task_state:
            raise HTTPException(status_code=404, detail="任务状态信息不存在")

        return {
            "code": 200,
            "msg": "success",
            "data": {
                "task_state": task_state,
                "segments": segments_state
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取任务状态失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============ 视频输出配置 API ============

class VideoOutputConfigRequest(BaseModel):
    """视频输出配置请求模型"""
    width: int = Field(default=1080, description="视频宽度")
    height: int = Field(default=1920, description="视频高度")
    fps: int = Field(default=60, description="帧率")
    video_bitrate: str = Field(default="15M", description="视频码率")
    max_bitrate: str = Field(default="18M", description="最大码率")
    encoder: str = Field(default="h264_nvenc", description="编码器")
    profile: str = Field(default="high", description="编码Profile")
    keyframe_interval: int = Field(default=2, description="关键帧间隔(秒)")
    audio_sample_rate: int = Field(default=48000, description="音频采样率")
    audio_bitrate: str = Field(default="192k", description="音频码率")
    use_gpu_encoding: bool = Field(default=True, description="是否使用GPU编码")


class VideoQualityConfigRequest(BaseModel):
    """混剪视频质量配置请求模型"""
    fps_mode: str = Field(default="auto", description="帧率模式: auto/fixed")
    fixed_fps: int = Field(default=25, description="固定帧率值")
    resolution_mode: str = Field(default="auto", description="分辨率模式: auto/720p/1080p/2k/4k/custom")
    custom_width: int = Field(default=1080, description="自定义宽度")
    custom_height: int = Field(default=1920, description="自定义高度")
    intermediate_bitrate: str = Field(default="8000k", description="中间文件码率")
    intermediate_preset: str = Field(default="medium", description="中间文件编码预设")
    output_bitrate: str = Field(default="8000k", description="输出码率")
    output_preset: str = Field(default="medium", description="输出编码预设")
    material_scale_quality: str = Field(default="high", description="素材缩放质量: high/legacy")
    material_max_upscale_ratio: float = Field(default=1.5, description="素材最大放大倍率(线性)")


class VideoSynthesisConfigRequest(BaseModel):
    """视频合成配置请求模型"""
    num_workers: int = Field(default=4, description="工作线程数量")
    worker_timeout: int = Field(default=600, description="工作线程超时时间")
    batch_size: int = Field(default=8, description="批处理大小")


def get_video_output_config() -> dict:
    """获取视频输出配置"""
    config = configparser.ConfigParser()
    config_path = os.path.join("config", "config.ini")

    # 默认值
    result = {
        "width": 1080,
        "height": 1920,
        "fps": 60,
        "video_bitrate": "15M",
        "max_bitrate": "18M",
        "encoder": "h264_nvenc",
        "profile": "high",
        "keyframe_interval": 2,
        "audio_sample_rate": 48000,
        "audio_bitrate": "192k",
        "use_gpu_encoding": True
    }

    try:
        if os.path.exists(config_path):
            config.read(config_path, encoding='utf-8')
            if 'VIDEO_OUTPUT' in config:
                section = config['VIDEO_OUTPUT']
                result["width"] = section.getint('width', result["width"])
                result["height"] = section.getint('height', result["height"])
                result["fps"] = section.getint('fps', result["fps"])
                result["video_bitrate"] = section.get('video_bitrate', result["video_bitrate"])
                result["max_bitrate"] = section.get('max_bitrate', result["max_bitrate"])
                result["encoder"] = section.get('encoder', result["encoder"])
                result["profile"] = section.get('profile', result["profile"])
                result["keyframe_interval"] = section.getint('keyframe_interval', result["keyframe_interval"])
                result["audio_sample_rate"] = section.getint('audio_sample_rate', result["audio_sample_rate"])
                result["audio_bitrate"] = section.get('audio_bitrate', result["audio_bitrate"])
                result["use_gpu_encoding"] = section.getboolean('use_gpu_encoding', result["use_gpu_encoding"])
    except Exception as e:
        logger.warning(f"读取视频输出配置失败: {e}")

    return result


def get_video_synthesis_config() -> dict:
    """获取视频合成配置"""
    config = configparser.ConfigParser()
    config_path = os.path.join("config", "config.ini")

    result = {
        "num_workers": 4,
        "worker_timeout": 600,
        "batch_size": 8
    }

    try:
        if os.path.exists(config_path):
            config.read(config_path, encoding='utf-8')
            if 'VIDEO_SYNTHESIS' in config:
                section = config['VIDEO_SYNTHESIS']
                result["num_workers"] = section.getint('num_workers', result["num_workers"])
                result["worker_timeout"] = section.getint('worker_timeout', result["worker_timeout"])
            if 'digital' in config:
                result["batch_size"] = config['digital'].getint('batch_size', result["batch_size"])
    except Exception as e:
        logger.warning(f"读取视频合成配置失败: {e}")

    return result


def check_nvenc_available() -> dict:
    """检测NVENC编码器可用性"""
    import subprocess
    result = {
        "h264_nvenc": False,
        "hevc_nvenc": False,
        "nvenc_available": False,  # 兼容前端检测字段
        "cuda_available": False
    }

    try:
        # 检查FFmpeg NVENC
        proc = subprocess.run(['ffmpeg', '-encoders'], capture_output=True, text=True, timeout=10)
        result["h264_nvenc"] = 'h264_nvenc' in proc.stdout
        result["hevc_nvenc"] = 'hevc_nvenc' in proc.stdout
        # 设置兼容字段：任一NVENC编码器可用即为可用
        result["nvenc_available"] = result["h264_nvenc"] or result["hevc_nvenc"]
        # 添加可用编码器列表
        result["encoders"] = []
        if result["h264_nvenc"]:
            result["encoders"].append("h264_nvenc")
        if result["hevc_nvenc"]:
            result["encoders"].append("hevc_nvenc")

        # 检查PyTorch CUDA
        try:
            import torch
            result["cuda_available"] = torch.cuda.is_available()
            if result["cuda_available"]:
                result["cuda_device"] = torch.cuda.get_device_name(0)
                result["cuda_memory_total"] = f"{torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB"
        except:
            pass

        # 检查ONNX Runtime
        try:
            import onnxruntime as ort
            result["onnx_providers"] = ort.get_available_providers()
            result["onnx_cuda"] = 'CUDAExecutionProvider' in result["onnx_providers"]
        except:
            result["onnx_providers"] = []
            result["onnx_cuda"] = False

    except Exception as e:
        logger.warning(f"检测NVENC可用性失败: {e}")

    return result


def get_video_quality_config_dict() -> dict:
    """获取混剪视频质量配置（从config_manager读取）"""
    try:
        from config_manager import get_video_quality_config as _get_vq, RESOLUTION_PRESETS
        vq = _get_vq()
        tr = vq.get('target_resolution')
        return {
            "fps_mode": vq.get('fps_mode', 'auto'),
            "fixed_fps": vq.get('fixed_fps', 25),
            "resolution_mode": vq.get('resolution_mode', 'auto'),
            "custom_width": vq.get('custom_width', 1080),
            "custom_height": vq.get('custom_height', 1920),
            "target_resolution": f"{tr[0]}x{tr[1]}" if tr else None,
            "intermediate_bitrate": vq.get('intermediate_bitrate', '8000k'),
            "intermediate_preset": vq.get('intermediate_preset', 'medium'),
            "output_bitrate": vq.get('output_bitrate', '8000k'),
            "output_preset": vq.get('output_preset', 'medium'),
            "material_scale_quality": vq.get('material_scale_quality', 'high'),
            "material_max_upscale_ratio": vq.get('material_max_upscale_ratio', 1.5),
            "available_presets": list(RESOLUTION_PRESETS.keys()),
        }
    except Exception as e:
        logger.warning(f"读取视频质量配置失败: {e}")
        return {}


@router.get("/video_output_config", summary="获取视频输出配置")
async def get_video_output_config_api(
    current_user: User = Depends(require_admin)
):
    """获取视频输出配置（管理员）"""
    try:
        config = get_video_output_config()
        synthesis_config = get_video_synthesis_config()
        gpu_status = check_nvenc_available()
        quality_config = get_video_quality_config_dict()

        return {
            "code": 200,
            "data": {
                "video_output": config,
                "video_synthesis": synthesis_config,
                "video_quality": quality_config,
                "gpu_status": gpu_status
            }
        }
    except Exception as e:
        logger.error(f"获取视频输出配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取配置失败: {str(e)}"
        )


@router.post("/video_output_config", summary="更新视频输出配置")
async def update_video_output_config_api(
    request: VideoOutputConfigRequest,
    current_user: User = Depends(require_admin)
):
    """更新视频输出配置（管理员）"""
    try:
        # 更新 VIDEO_OUTPUT 配置节
        update_config_ini("VIDEO_OUTPUT", "width", str(request.width))
        update_config_ini("VIDEO_OUTPUT", "height", str(request.height))
        update_config_ini("VIDEO_OUTPUT", "fps", str(request.fps))
        update_config_ini("VIDEO_OUTPUT", "video_bitrate", request.video_bitrate)
        update_config_ini("VIDEO_OUTPUT", "max_bitrate", request.max_bitrate)
        update_config_ini("VIDEO_OUTPUT", "encoder", request.encoder)
        update_config_ini("VIDEO_OUTPUT", "profile", request.profile)
        update_config_ini("VIDEO_OUTPUT", "keyframe_interval", str(request.keyframe_interval))
        update_config_ini("VIDEO_OUTPUT", "audio_sample_rate", str(request.audio_sample_rate))
        update_config_ini("VIDEO_OUTPUT", "audio_bitrate", request.audio_bitrate)
        update_config_ini("VIDEO_OUTPUT", "use_gpu_encoding", str(request.use_gpu_encoding).lower())

        logger.info(f"视频输出配置已更新: encoder={request.encoder}, fps={request.fps}, bitrate={request.video_bitrate}")

        return {
            "code": 200,
            "msg": "视频输出配置保存成功，重启服务后生效",
            "data": request.dict()
        }
    except Exception as e:
        logger.error(f"更新视频输出配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"保存失败: {str(e)}"
        )


@router.post("/video_quality_config", summary="更新混剪视频质量配置")
async def update_video_quality_config_api(
    request: VideoQualityConfigRequest,
    current_user: User = Depends(require_admin)
):
    """更新混剪视频质量配置（管理员）- 控制分辨率/帧率/编码质量"""
    try:
        update_config_ini("VIDEO_QUALITY", "fps_mode", request.fps_mode)
        update_config_ini("VIDEO_QUALITY", "fixed_fps", str(request.fixed_fps))
        update_config_ini("VIDEO_QUALITY", "resolution_mode", request.resolution_mode)
        update_config_ini("VIDEO_QUALITY", "custom_width", str(request.custom_width))
        update_config_ini("VIDEO_QUALITY", "custom_height", str(request.custom_height))
        update_config_ini("VIDEO_QUALITY", "intermediate_bitrate", request.intermediate_bitrate)
        update_config_ini("VIDEO_QUALITY", "intermediate_preset", request.intermediate_preset)
        update_config_ini("VIDEO_QUALITY", "output_bitrate", request.output_bitrate)
        update_config_ini("VIDEO_QUALITY", "output_preset", request.output_preset)
        update_config_ini("VIDEO_QUALITY", "material_scale_quality", request.material_scale_quality)
        update_config_ini("VIDEO_QUALITY", "material_max_upscale_ratio", str(request.material_max_upscale_ratio))

        # 重置 config_manager 缓存使新配置生效
        try:
            import config_manager
            config_manager._config = None
        except Exception:
            pass

        logger.info(f"混剪视频质量配置已更新: resolution_mode={request.resolution_mode}, "
                     f"fps_mode={request.fps_mode}, output={request.output_bitrate}/{request.output_preset}")

        return {
            "code": 200,
            "msg": "混剪视频质量配置保存成功，下次任务生效",
            "data": request.dict()
        }
    except Exception as e:
        logger.error(f"更新混剪视频质量配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"保存失败: {str(e)}"
        )


@router.post("/video_synthesis_config", summary="更新视频合成配置")
async def update_video_synthesis_config_api(
    request: VideoSynthesisConfigRequest,
    current_user: User = Depends(require_admin)
):
    """更新视频合成配置（管理员）"""
    try:
        # 更新 VIDEO_SYNTHESIS 配置节
        update_config_ini("VIDEO_SYNTHESIS", "num_workers", str(request.num_workers))
        update_config_ini("VIDEO_SYNTHESIS", "worker_timeout", str(request.worker_timeout))

        # 更新 digital 配置节的 batch_size
        update_config_ini("digital", "batch_size", str(request.batch_size))

        logger.info(f"视频合成配置已更新: num_workers={request.num_workers}, batch_size={request.batch_size}")

        return {
            "code": 200,
            "msg": "视频合成配置保存成功，重启服务后生效",
            "data": request.dict()
        }
    except Exception as e:
        logger.error(f"更新视频合成配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"保存失败: {str(e)}"
        )


# ============ GPU监控与编码统计 API ============

def get_gpu_realtime_status() -> dict:
    """获取GPU实时状态"""
    import subprocess
    result = {
        "available": False,
        "name": "",
        "memory_total": 0,
        "memory_used": 0,
        "memory_free": 0,
        "utilization": 0,
        "temperature": 0
    }

    try:
        proc = subprocess.run(
            ['nvidia-smi', '--query-gpu=name,memory.total,memory.used,memory.free,utilization.gpu,temperature.gpu',
             '--format=csv,noheader,nounits'],
            capture_output=True, text=True, timeout=5
        )
        if proc.returncode == 0:
            parts = proc.stdout.strip().split(',')
            if len(parts) >= 6:
                result["available"] = True
                result["name"] = parts[0].strip()
                result["memory_total"] = int(parts[1].strip())
                result["memory_used"] = int(parts[2].strip())
                result["memory_free"] = int(parts[3].strip())
                result["utilization"] = int(parts[4].strip())
                result["temperature"] = int(parts[5].strip())
    except Exception as e:
        logger.warning(f"获取GPU状态失败: {e}")

    return result


@router.get("/gpu_monitor", summary="获取GPU监控数据")
async def get_gpu_monitor(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """获取GPU监控数据（管理员）

    返回:
    - GPU实时状态（显存、使用率、温度）
    - NVENC编码器可用性
    - 编码统计摘要
    - 最近的降级记录
    """
    try:
        # 获取实时GPU状态
        gpu_status = get_gpu_realtime_status()

        # 获取NVENC可用性
        nvenc_status = check_nvenc_available()

        # 获取编码统计摘要（最近7天）
        stats_summary = get_encoding_stats_summary(db, days=7)

        # 获取最近的降级记录
        recent_fallbacks = get_recent_fallbacks(db, limit=5)
        fallback_list = [
            {
                "id": f.id,
                "task_uuid": f.task_uuid,
                "encoder_name": f.encoder_name,
                "fallback_reason": f.fallback_reason[:100] if f.fallback_reason else None,
                "created_time": f.created_time.isoformat() if f.created_time else None
            }
            for f in recent_fallbacks
        ]

        # 获取视频输出配置
        video_config = get_video_output_config()

        return {
            "code": 200,
            "data": {
                "gpu": gpu_status,
                "nvenc": nvenc_status,
                "encoding_stats": stats_summary,
                "recent_fallbacks": fallback_list,
                "video_config": video_config
            }
        }
    except Exception as e:
        logger.error(f"获取GPU监控数据失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取监控数据失败: {str(e)}"
        )


@router.get("/encoding_stats", summary="获取编码统计列表")
async def get_encoding_stats_api(
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """获取编码统计列表（管理员）"""
    try:
        skip = (page - 1) * page_size
        stats = get_encoding_stats(db, skip=skip, limit=page_size)
        total = get_encoding_stats_count(db)

        return {
            "code": 200,
            "data": {
                "items": [
                    {
                        "id": s.id,
                        "task_uuid": s.task_uuid,
                        "task_type": s.task_type,
                        "encoder_type": s.encoder_type,
                        "encoder_name": s.encoder_name,
                        "was_fallback": bool(s.was_fallback),
                        "fallback_reason": s.fallback_reason,
                        "gpu_memory_before": s.gpu_memory_before,
                        "gpu_memory_after": s.gpu_memory_after,
                        "encoding_duration": s.encoding_duration,
                        "video_duration": s.video_duration,
                        "output_size": s.output_size,
                        "resolution": s.resolution,
                        "fps": s.fps,
                        "bitrate": s.bitrate,
                        "success": bool(s.success),
                        "error_message": s.error_message,
                        "created_time": s.created_time.isoformat() if s.created_time else None
                    }
                    for s in stats
                ],
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": (total + page_size - 1) // page_size
            }
        }
    except Exception as e:
        logger.error(f"获取编码统计列表失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取数据失败: {str(e)}"
        )


@router.get("/encoding_stats/summary", summary="获取编码统计摘要")
async def get_encoding_stats_summary_api(
    days: int = 7,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """获取编码统计摘要（管理员）"""
    try:
        summary = get_encoding_stats_summary(db, days=days)
        return {
            "code": 200,
            "data": summary
        }
    except Exception as e:
        logger.error(f"获取编码统计摘要失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取数据失败: {str(e)}"
        )


@router.delete("/encoding_stats/cleanup", summary="清理旧的编码统计记录")
async def cleanup_encoding_stats(
    days: int = 30,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """清理N天前的编码统计记录（管理员）"""
    try:
        deleted_count = delete_old_encoding_stats(db, days=days)
        logger.info(f"已清理 {deleted_count} 条 {days} 天前的编码统计记录")
        return {
            "code": 200,
            "msg": f"已清理 {deleted_count} 条记录",
            "data": {
                "deleted_count": deleted_count,
                "days": days
            }
        }
    except Exception as e:
        logger.error(f"清理编码统计记录失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"清理失败: {str(e)}"
        )


# ============ GPU显存管理 API ============

@router.get("/gpu_memory/status", summary="获取GPU显存管理状态")
async def get_gpu_memory_status(
    current_user: User = Depends(require_admin)
):
    """获取GPU显存管理器状态（管理员）"""
    try:
        from gpu_memory_manager import get_gpu_memory_manager
        manager = get_gpu_memory_manager()
        status = manager.get_status()

        return {
            "code": 200,
            "data": status
        }
    except Exception as e:
        logger.error(f"获取GPU显存管理状态失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取状态失败: {str(e)}"
        )


@router.post("/gpu_memory/cleanup", summary="手动清理GPU显存")
async def cleanup_gpu_memory(
    force: bool = False,
    current_user: User = Depends(require_admin)
):
    """手动触发GPU显存清理（管理员）"""
    try:
        from gpu_memory_manager import get_gpu_memory_manager
        manager = get_gpu_memory_manager()
        result = manager.cleanup(reason='manual', force=force)

        return {
            "code": 200,
            "msg": "GPU显存清理完成",
            "data": result
        }
    except Exception as e:
        logger.error(f"GPU显存清理失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"清理失败: {str(e)}"
        )


@router.post("/gpu_memory/optimize_tts", summary="优化TTS服务")
async def optimize_tts_service(
    current_user: User = Depends(require_admin)
):
    """停止重复的TTS实例，只保留配置的端口（管理员）"""
    try:
        from gpu_memory_manager import get_gpu_memory_manager
        manager = get_gpu_memory_manager()
        stopped_count = manager.stop_duplicate_tts_instances()

        return {
            "code": 200,
            "msg": f"TTS优化完成，已停止 {stopped_count} 个重复实例",
            "data": {
                "stopped_count": stopped_count,
                "keep_port": manager.tts_keep_port
            }
        }
    except Exception as e:
        logger.error(f"TTS优化失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"优化失败: {str(e)}"
        )


@router.post("/gpu_memory/reload", summary="显存重载")
async def reload_gpu_memory(
    reload_high_priority: bool = True,
    current_user: User = Depends(require_admin)
):
    """
    显存重载：卸载所有GPU模型，清理显存缓存，可选重新加载高优先级模型（管理员）

    Args:
        reload_high_priority: 是否在清理后重新加载高优先级模型（默认True）
    """
    import time
    start_time = time.time()
    result = {
        "unloaded_models": [],
        "reloaded_models": [],
        "memory_before_mb": 0,
        "memory_after_mb": 0,
        "memory_freed_mb": 0,
        "errors": []
    }

    try:
        # 1. 获取当前GPU显存使用量
        from gpu_memory_manager import get_gpu_memory_manager
        memory_manager = get_gpu_memory_manager()

        try:
            import subprocess
            nvidia_output = subprocess.check_output(
                ['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
                timeout=5
            ).decode().strip()
            result["memory_before_mb"] = int(nvidia_output.split('\n')[0])
        except Exception as e:
            logger.warning(f"获取初始显存使用量失败: {e}")

        # 2. 卸载所有已加载的GPU模型
        try:
            from gpu_model_manager import get_model_manager
            model_manager = get_model_manager()
            registry = model_manager['registry']
            lifecycle_mgr = model_manager['lifecycle_mgr']

            # 获取所有已加载的模型
            loaded_models = []
            high_priority_models = []

            for model in registry.get_all():
                if model.status.value == 'loaded':
                    loaded_models.append(model.name)
                    if model.priority.value == 'high':
                        high_priority_models.append(model.name)

            # 卸载所有模型
            for model_name in loaded_models:
                try:
                    success = lifecycle_mgr.unload_model(model_name, reason="vram_reload", graceful=True)
                    if success:
                        result["unloaded_models"].append(model_name)
                        logger.info(f"显存重载：已卸载模型 {model_name}")
                    else:
                        result["errors"].append(f"卸载模型 {model_name} 失败")
                except Exception as e:
                    result["errors"].append(f"卸载模型 {model_name} 异常: {str(e)}")
                    logger.error(f"卸载模型 {model_name} 异常: {e}")
        except Exception as e:
            result["errors"].append(f"获取模型管理器失败: {str(e)}")
            logger.error(f"获取模型管理器失败: {e}")

        # 3. 清理GPU缓存
        try:
            cleanup_result = memory_manager.cleanup(reason='vram_reload', force=True)
            logger.info(f"显存重载：GPU缓存清理完成 - {cleanup_result}")
        except Exception as e:
            result["errors"].append(f"GPU缓存清理失败: {str(e)}")
            logger.error(f"GPU缓存清理失败: {e}")

        # 4. 额外调用torch清理（如果可用）
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.synchronize()
                logger.info("显存重载：PyTorch CUDA缓存已清理")
        except ImportError:
            pass
        except Exception as e:
            logger.warning(f"PyTorch CUDA清理失败: {e}")

        # 5. 垃圾回收
        import gc
        gc.collect()

        # 6. 等待一小段时间让显存释放
        time.sleep(1)

        # 7. 获取清理后的显存使用量
        try:
            nvidia_output = subprocess.check_output(
                ['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
                timeout=5
            ).decode().strip()
            result["memory_after_mb"] = int(nvidia_output.split('\n')[0])
            result["memory_freed_mb"] = result["memory_before_mb"] - result["memory_after_mb"]
        except Exception as e:
            logger.warning(f"获取清理后显存使用量失败: {e}")

        # 8. 可选：重新加载高优先级模型
        if reload_high_priority and 'high_priority_models' in dir() and high_priority_models:
            for model_name in high_priority_models:
                try:
                    success = lifecycle_mgr.load_model(model_name, reason="vram_reload")
                    if success:
                        result["reloaded_models"].append(model_name)
                        logger.info(f"显存重载：已重新加载高优先级模型 {model_name}")
                except Exception as e:
                    result["errors"].append(f"重新加载模型 {model_name} 失败: {str(e)}")
                    logger.error(f"重新加载模型 {model_name} 失败: {e}")

        duration = round(time.time() - start_time, 2)

        return {
            "code": 200,
            "msg": f"显存重载完成，释放显存 {result['memory_freed_mb']} MB，耗时 {duration} 秒",
            "data": {
                **result,
                "duration_sec": duration
            }
        }
    except Exception as e:
        logger.error(f"显存重载失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"显存重载失败: {str(e)}"
        )


# ============ GPU模型进程级管理 API (方案3) ============

@router.get("/gpu_models", summary="获取所有GPU模型状态")
async def get_gpu_models(
    current_user: User = Depends(require_admin)
):
    """获取所有GPU模型状态（管理员）"""
    try:
        from gpu_model_manager import get_model_manager
        manager = get_model_manager()
        registry = manager['registry']

        models = []
        for model in registry.get_all():
            models.append({
                "name": model.name,
                "type": model.type.value,
                "priority": model.priority.value,
                "status": model.status.value,
                "pid": model.pid,
                "port": model.port,
                "memory_mb": model.actual_memory_mb,
                "expected_memory_mb": model.expected_memory_mb,
                "last_used_at": model.last_used_at.isoformat() if model.last_used_at else None,
                "total_calls": model.total_calls,
                "load_count": model.load_count,
                "unload_count": model.unload_count
            })

        return {
            "code": 200,
            "data": models
        }
    except Exception as e:
        logger.error(f"获取GPU模型状态失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取状态失败: {str(e)}"
        )


@router.post("/gpu_models/{model_name}/load", summary="加载指定模型")
async def load_gpu_model(
    model_name: str,
    current_user: User = Depends(require_admin)
):
    """手动加载指定GPU模型（管理员）"""
    try:
        from gpu_model_manager import get_model_manager
        manager = get_model_manager()
        lifecycle_mgr = manager['lifecycle_mgr']

        success = lifecycle_mgr.load_model(model_name, reason="manual_api")

        return {
            "code": 200,
            "msg": f"模型{'加载成功' if success else '加载失败'}",
            "data": {
                "model_name": model_name,
                "success": success
            }
        }
    except Exception as e:
        logger.error(f"加载模型失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"加载失败: {str(e)}"
        )


@router.post("/gpu_models/{model_name}/unload", summary="卸载指定模型")
async def unload_gpu_model(
    model_name: str,
    graceful: bool = True,
    current_user: User = Depends(require_admin)
):
    """手动卸载指定GPU模型（管理员）"""
    try:
        from gpu_model_manager import get_model_manager
        manager = get_model_manager()
        lifecycle_mgr = manager['lifecycle_mgr']

        success = lifecycle_mgr.unload_model(model_name, reason="manual_api", graceful=graceful)

        return {
            "code": 200,
            "msg": f"模型{'卸载成功' if success else '卸载失败'}",
            "data": {
                "model_name": model_name,
                "success": success
            }
        }
    except Exception as e:
        logger.error(f"卸载模型失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"卸载失败: {str(e)}"
        )


@router.get("/gpu_models/{model_name}/stats", summary="获取模型使用统计")
async def get_model_stats(
    model_name: str,
    current_user: User = Depends(require_admin)
):
    """获取指定模型的使用统计（管理员）"""
    try:
        from gpu_model_manager import get_model_manager
        manager = get_model_manager()
        tracker = manager['tracker']

        stats = tracker.get_usage_stats(model_name)

        return {
            "code": 200,
            "data": stats
        }
    except Exception as e:
        logger.error(f"获取模型统计失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取统计失败: {str(e)}"
        )


@router.get("/gpu_models/lifecycle/logs", summary="获取模型生命周期日志")
async def get_lifecycle_logs(
    model_name: Optional[str] = None,
    limit: int = 50,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """获取模型加载/卸载历史日志（管理员）"""
    try:
        if model_name:
            query = text("""
                SELECT * FROM gpu_model_lifecycle_logs
                WHERE model_name = :name
                ORDER BY created_at DESC
                LIMIT :limit
            """)
            result = db.execute(query, {"name": model_name, "limit": limit})
        else:
            query = text("""
                SELECT * FROM gpu_model_lifecycle_logs
                ORDER BY created_at DESC
                LIMIT :limit
            """)
            result = db.execute(query, {"limit": limit})

        logs = []
        for row in result:
            logs.append({
                "id": row.id,
                "model_name": row.model_name,
                "action": row.action,
                "reason": row.reason,
                "memory_before_mb": row.memory_before_mb,
                "memory_after_mb": row.memory_after_mb,
                "duration_sec": row.duration_sec,
                "success": bool(row.success),
                "error_message": row.error_message,
                "created_at": row.created_at.isoformat() if row.created_at else None
            })

        return {
            "code": 200,
            "data": logs
        }
    except Exception as e:
        logger.error(f"获取生命周期日志失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取日志失败: {str(e)}"
        )


@router.post("/gpu_models/{model_name}/priority", summary="调整模型优先级")
async def adjust_model_priority(
    model_name: str,
    priority: str,
    current_user: User = Depends(require_admin)
):
    """动态调整模型优先级（管理员）"""
    try:
        from gpu_model_manager import get_model_manager, ModelPriority
        manager = get_model_manager()
        priority_mgr = manager['priority_mgr']

        # 转换优先级
        priority_map = {
            "high": ModelPriority.HIGH,
            "medium": ModelPriority.MEDIUM,
            "low": ModelPriority.LOW
        }

        if priority not in priority_map:
            raise ValueError("无效的优先级，必须是 high/medium/low")

        priority_mgr.adjust_priority(model_name, priority_map[priority])

        return {
            "code": 200,
            "msg": "优先级调整成功",
            "data": {
                "model_name": model_name,
                "new_priority": priority
            }
        }
    except Exception as e:
        logger.error(f"调整优先级失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"调整失败: {str(e)}"
        )


# ============ 预测性加载 API ============

class PageVisitRequest(BaseModel):
    """页面访问请求"""
    page_path: str = Field(..., description="页面路径")
    session_id: Optional[str] = Field(None, description="用户会话ID")


@router.post("/gpu_models/preload/page_visit", summary="通知页面访问（触发预加载）")
async def notify_page_visit(request: PageVisitRequest):
    """
    前端页面访问时调用此接口，触发模型预加载

    示例：用户打开TTS页面时，前端调用此接口，系统自动预加载TTS模型
    """
    try:
        from gpu_predictive_loader import get_predictive_loader
        loader = get_predictive_loader()

        if loader:
            loader.on_page_visit(request.page_path, request.session_id)

            return {
                "code": 200,
                "msg": "页面访问已记录，模型预加载中",
                "data": {
                    "page_path": request.page_path,
                    "session_id": request.session_id
                }
            }
        else:
            return {
                "code": 200,
                "msg": "预测性加载器未启用"
            }
    except Exception as e:
        logger.error(f"页面访问通知失败: {str(e)}")
        # 不阻止页面加载，返回成功
        return {
            "code": 200,
            "msg": "已记录（后台处理）"
        }


@router.get("/gpu_models/preload/stats", summary="获取预加载统计")
async def get_preload_stats(
    current_user: User = Depends(require_admin)
):
    """获取预测性加载统计信息（管理员）"""
    try:
        from gpu_predictive_loader import get_predictive_loader
        loader = get_predictive_loader()

        if loader:
            stats = loader.get_stats()
            return {
                "code": 200,
                "data": stats
            }
        else:
            return {
                "code": 200,
                "msg": "预测性加载器未启用",
                "data": {}
            }
    except Exception as e:
        logger.error(f"获取预加载统计失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取统计失败: {str(e)}"
        )


@router.post("/gpu_models/preload/clear", summary="清除预加载缓存")
async def clear_preload_cache(
    current_user: User = Depends(require_admin)
):
    """清除预加载模型标记（管理员）"""
    try:
        from gpu_predictive_loader import get_predictive_loader
        loader = get_predictive_loader()

        if loader:
            loader.clear_preloaded()
            return {
                "code": 200,
                "msg": "预加载缓存已清除"
            }
        else:
            return {
                "code": 200,
                "msg": "预测性加载器未启用"
            }
    except Exception as e:
        logger.error(f"清除预加载缓存失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"清除失败: {str(e)}"
        )


# ============ 服务控制 API ============

class ServiceControlRequest(BaseModel):
    """服务控制请求"""
    pause_type: str = Field(default="soft", description="暂停类型: soft(不接收新任务) / hard(暂停处理)")
    graceful: bool = Field(default=True, description="是否优雅停止")


@router.get("/services", summary="获取所有服务状态")
async def get_all_services(
    current_user: User = Depends(require_admin)
):
    """获取所有服务状态（管理员）"""
    try:
        from service_control_manager import get_service_control_manager
        manager = get_service_control_manager()

        return {
            "code": 200,
            "data": {
                "services": manager.get_all_services(),
                "summary": manager.get_summary()
            }
        }
    except Exception as e:
        logger.error(f"获取服务状态失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取状态失败: {str(e)}"
        )


@router.get("/services/summary", summary="获取服务状态摘要")
async def get_services_summary(
    current_user: User = Depends(require_admin)
):
    """获取服务状态摘要（管理员）"""
    try:
        from service_control_manager import get_service_control_manager
        manager = get_service_control_manager()

        return {
            "code": 200,
            "data": manager.get_summary()
        }
    except Exception as e:
        logger.error(f"获取服务摘要失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取摘要失败: {str(e)}"
        )


@router.get("/services/type/{service_type}", summary="按类型获取服务")
async def get_services_by_type(
    service_type: str,
    current_user: User = Depends(require_admin)
):
    """按类型获取服务（管理员）"""
    try:
        from service_control_manager import get_service_control_manager, ServiceType
        manager = get_service_control_manager()

        type_map = {
            "main_service": ServiceType.MAIN_SERVICE,
            "gpu_model": ServiceType.GPU_MODEL,
            "task_processor": ServiceType.TASK_PROCESSOR,
            "worker": ServiceType.WORKER
        }

        if service_type not in type_map:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="无效的服务类型"
            )

        return {
            "code": 200,
            "data": manager.get_services_by_type(type_map[service_type])
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取服务列表失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取服务失败: {str(e)}"
        )


@router.get("/services/{service_name}", summary="获取单个服务状态")
async def get_service_status(
    service_name: str,
    current_user: User = Depends(require_admin)
):
    """获取单个服务状态（管理员）"""
    try:
        from service_control_manager import get_service_control_manager
        manager = get_service_control_manager()

        service = manager.get_service(service_name)
        if not service:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="服务不存在"
            )

        return {
            "code": 200,
            "data": service
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取服务状态失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取状态失败: {str(e)}"
        )


@router.post("/services/{service_name}/start", summary="启动服务")
async def start_service(
    service_name: str,
    current_user: User = Depends(require_admin)
):
    """启动指定服务（管理员）"""
    try:
        from service_control_manager import get_service_control_manager
        manager = get_service_control_manager()

        result = manager.start_service(service_name)
        logger.info(f"[服务控制] 启动服务 {service_name}: {result}")

        return {
            "code": 200 if result["success"] else 500,
            "msg": result["message"],
            "data": result
        }
    except Exception as e:
        logger.error(f"启动服务失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"启动失败: {str(e)}"
        )


@router.post("/services/{service_name}/pause", summary="暂停服务")
async def pause_service(
    service_name: str,
    request: ServiceControlRequest = ServiceControlRequest(),
    current_user: User = Depends(require_admin)
):
    """暂停指定服务（管理员）"""
    try:
        from service_control_manager import get_service_control_manager
        manager = get_service_control_manager()

        result = manager.pause_service(service_name, request.pause_type)
        logger.info(f"[服务控制] 暂停服务 {service_name}: {result}")

        return {
            "code": 200 if result["success"] else 500,
            "msg": result["message"],
            "data": result
        }
    except Exception as e:
        logger.error(f"暂停服务失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"暂停失败: {str(e)}"
        )


@router.post("/services/{service_name}/resume", summary="恢复服务")
async def resume_service(
    service_name: str,
    current_user: User = Depends(require_admin)
):
    """恢复已暂停的服务（管理员）"""
    try:
        from service_control_manager import get_service_control_manager
        manager = get_service_control_manager()

        result = manager.resume_service(service_name)
        logger.info(f"[服务控制] 恢复服务 {service_name}: {result}")

        return {
            "code": 200 if result["success"] else 500,
            "msg": result["message"],
            "data": result
        }
    except Exception as e:
        logger.error(f"恢复服务失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"恢复失败: {str(e)}"
        )


@router.post("/services/{service_name}/stop", summary="停止服务")
async def stop_service(
    service_name: str,
    request: ServiceControlRequest = ServiceControlRequest(),
    current_user: User = Depends(require_admin)
):
    """停止指定服务（管理员）"""
    try:
        from service_control_manager import get_service_control_manager
        manager = get_service_control_manager()

        result = manager.stop_service(service_name, request.graceful)
        logger.info(f"[服务控制] 停止服务 {service_name}: {result}")

        return {
            "code": 200 if result["success"] else 500,
            "msg": result["message"],
            "data": result
        }
    except Exception as e:
        logger.error(f"停止服务失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"停止失败: {str(e)}"
        )


@router.post("/services/{service_name}/restart", summary="重启服务")
async def restart_service(
    service_name: str,
    current_user: User = Depends(require_admin)
):
    """重启指定服务（管理员）"""
    try:
        from service_control_manager import get_service_control_manager
        manager = get_service_control_manager()

        result = manager.restart_service(service_name)
        logger.info(f"[服务控制] 重启服务 {service_name}: {result}")

        return {
            "code": 200 if result["success"] else 500,
            "msg": result["message"],
            "data": result
        }
    except Exception as e:
        logger.error(f"重启服务失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"重启失败: {str(e)}"
        )


@router.post("/services/pause_all", summary="暂停所有服务")
async def pause_all_services(
    service_type: Optional[str] = None,
    current_user: User = Depends(require_admin)
):
    """暂停所有服务或指定类型的服务（管理员）"""
    try:
        from service_control_manager import get_service_control_manager, ServiceType
        manager = get_service_control_manager()

        svc_type = None
        if service_type:
            type_map = {
                "gpu_model": ServiceType.GPU_MODEL,
                "task_processor": ServiceType.TASK_PROCESSOR,
                "worker": ServiceType.WORKER
            }
            svc_type = type_map.get(service_type)

        result = manager.pause_all(svc_type)
        logger.info(f"[服务控制] 暂停所有服务: {result}")

        return {
            "code": 200,
            "msg": result["message"],
            "data": result
        }
    except Exception as e:
        logger.error(f"暂停所有服务失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"暂停失败: {str(e)}"
        )


@router.post("/services/resume_all", summary="恢复所有服务")
async def resume_all_services(
    service_type: Optional[str] = None,
    current_user: User = Depends(require_admin)
):
    """恢复所有已暂停的服务（管理员）"""
    try:
        from service_control_manager import get_service_control_manager, ServiceType
        manager = get_service_control_manager()

        svc_type = None
        if service_type:
            type_map = {
                "gpu_model": ServiceType.GPU_MODEL,
                "task_processor": ServiceType.TASK_PROCESSOR,
                "worker": ServiceType.WORKER
            }
            svc_type = type_map.get(service_type)

        result = manager.resume_all(svc_type)
        logger.info(f"[服务控制] 恢复所有服务: {result}")

        return {
            "code": 200,
            "msg": result["message"],
            "data": result
        }
    except Exception as e:
        logger.error(f"恢复所有服务失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"恢复失败: {str(e)}"
        )


@router.post("/services/restart_all", summary="重启所有服务")
async def restart_all_services(
    service_type: Optional[str] = None,
    current_user: User = Depends(require_admin)
):
    """重启所有服务或指定类型的服务（管理员）"""
    try:
        from service_control_manager import get_service_control_manager, ServiceType
        manager = get_service_control_manager()

        svc_type = None
        if service_type:
            type_map = {
                "gpu_model": ServiceType.GPU_MODEL,
                "task_processor": ServiceType.TASK_PROCESSOR,
                "worker": ServiceType.WORKER
            }
            svc_type = type_map.get(service_type)

        result = manager.restart_all(svc_type)
        logger.info(f"[服务控制] 重启所有服务: {result}")

        return {
            "code": 200,
            "msg": result["message"],
            "data": result
        }
    except Exception as e:
        logger.error(f"重启所有服务失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"重启失败: {str(e)}"
        )


# ==================== 文件夹浏览 API ====================

def _normalize_browse_path(path_str: str) -> str:
    """将Windows路径转换为WSL路径（如果在WSL环境中运行）"""
    if not path_str:
        return path_str
    # Windows盘符路径转WSL路径: E:\xxx -> /mnt/e/xxx
    import re
    match = re.match(r'^([A-Za-z]):[\\\/](.*)$', path_str)
    if match:
        drive = match.group(1).lower()
        rest = match.group(2).replace('\\', '/')
        return f'/mnt/{drive}/{rest}'
    return path_str.replace('\\', '/')


def _wsl_path_to_windows(path_str: str) -> str:
    """将WSL路径转换回Windows路径显示: /mnt/e/xxx -> E:\\xxx"""
    import re
    match = re.match(r'^/mnt/([a-z])/(.*)$', path_str)
    if match:
        drive = match.group(1).upper()
        rest = match.group(2).replace('/', '\\')
        return f'{drive}:\\{rest}'
    return path_str


@router.get("/browse_folders")
async def browse_folders(
    path: str = "",
    current_user: dict = Depends(require_login)
):
    """浏览服务器文件夹结构，返回子目录列表"""
    try:
        if not path:
            # 返回根目录列表（WSL下返回/mnt下的盘符）
            mnt_path = '/mnt'
            if os.path.exists(mnt_path):
                drives = []
                for name in sorted(os.listdir(mnt_path)):
                    full = os.path.join(mnt_path, name)
                    if os.path.isdir(full) and len(name) == 1 and name.isalpha():
                        drives.append({
                            "name": f"{name.upper()}:",
                            "path": full,
                            "display_path": f"{name.upper()}:\\",
                            "has_children": True
                        })
                return {"code": 0, "data": drives}
            else:
                return {"code": 0, "data": [{"name": "/", "path": "/", "display_path": "/", "has_children": True}]}

        # 规范化路径
        browse_path = _normalize_browse_path(path)

        if not os.path.exists(browse_path):
            raise HTTPException(status_code=404, detail=f"路径不存在: {path}")
        if not os.path.isdir(browse_path):
            raise HTTPException(status_code=400, detail=f"不是文件夹: {path}")

        folders = []
        try:
            entries = sorted(os.listdir(browse_path))
        except PermissionError:
            return {"code": 0, "data": [], "msg": "无权限访问该目录"}

        for name in entries:
            if name.startswith('.'):
                continue
            full_path = os.path.join(browse_path, name)
            if os.path.isdir(full_path):
                try:
                    has_children = any(
                        os.path.isdir(os.path.join(full_path, sub))
                        for sub in os.listdir(full_path)
                        if not sub.startswith('.')
                    )
                except (PermissionError, OSError):
                    has_children = False
                folders.append({
                    "name": name,
                    "path": full_path,
                    "display_path": _wsl_path_to_windows(full_path),
                    "has_children": has_children
                })

        return {"code": 0, "data": folders}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"浏览文件夹失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"浏览文件夹失败: {str(e)}")
