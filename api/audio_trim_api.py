"""
音频尾部静音裁剪API模块
包含静音检测、裁剪、配置管理功能
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
import os
import json

from database import get_db_session, User, get_system_setting, create_or_update_system_setting
from auth import require_login, require_admin

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

# 导入音频裁剪模块
from audio_tail_trimmer import (
    AudioTailTrimmer, get_trimmer,
    trim_tail_silence, detect_tail_silence
)

router = APIRouter(prefix="/api/audio_trim", tags=["音频裁剪"])

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()

# ==================== 请求/响应模型 ====================

class AudioTrimConfigRequest(BaseModel):
    method: str = Field(default="auto", description="处理方法: auto/silence_detect/duration_align/waveform")
    silence_threshold: int = Field(default=-50, description="静音阈值(dB)")
    min_silence_duration: float = Field(default=0.3, description="最小静音时长(秒)")
    tail_buffer: float = Field(default=0.1, description="尾部缓冲(秒)")
    energy_threshold: int = Field(default=100, description="能量阈值(波形分析)")

class DetectSilenceRequest(BaseModel):
    video_path: str = Field(..., description="视频文件路径")
    threshold_db: int = Field(default=-50, description="静音阈值(dB)")
    min_duration: float = Field(default=0.3, description="最小静音时长(秒)")

class TrimRequest(BaseModel):
    video_path: str = Field(..., description="视频文件路径")
    output_path: Optional[str] = Field(None, description="输出路径(可选)")
    method: str = Field(default="auto", description="处理方法")
    silence_threshold: int = Field(default=-50, description="静音阈值(dB)")
    min_silence_duration: float = Field(default=0.3, description="最小静音时长(秒)")
    tail_buffer: float = Field(default=0.1, description="尾部缓冲(秒)")
    energy_threshold: int = Field(default=100, description="能量阈值")

# ==================== 统计存储 ====================

# 内存中的统计数据（简单实现，实际可存数据库）
_statistics = {
    "total_processed": 0,
    "total_trimmed": 0,
    "total_saved_duration": 0.0,
    "method_counts": {
        "silence_detect": 0,
        "duration_align": 0,
        "waveform_analysis": 0
    },
    "recent_history": []
}

def update_statistics(result, file_path: str):
    """更新统计数据"""
    global _statistics

    _statistics["total_processed"] += 1

    if result.removed_duration > 0:
        _statistics["total_trimmed"] += 1
        _statistics["total_saved_duration"] += result.removed_duration

        if result.method in _statistics["method_counts"]:
            _statistics["method_counts"][result.method] += 1

    # 添加到历史记录（保留最近20条）
    history_item = {
        "file_name": os.path.basename(file_path),
        "method": result.method,
        "removed_duration": result.removed_duration,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    _statistics["recent_history"].insert(0, history_item)
    _statistics["recent_history"] = _statistics["recent_history"][:20]

# ==================== API端点 ====================

@router.get("/config")
async def get_audio_trim_config(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """获取音频裁剪配置"""
    try:
        config_setting = get_system_setting(db, "audio_trim_config")
        if config_setting and config_setting.setting_value:
            config = json.loads(config_setting.setting_value)
        else:
            config = {
                "method": "auto",
                "silence_threshold": -50,
                "min_silence_duration": 0.3,
                "tail_buffer": 0.1,
                "energy_threshold": 100
            }
        return config
    except Exception as e:
        logger.error(f"获取音频裁剪配置失败: {e}")
        return {
            "method": "auto",
            "silence_threshold": -50,
            "min_silence_duration": 0.3,
            "tail_buffer": 0.1,
            "energy_threshold": 100
        }

@router.post("/config")
async def save_audio_trim_config(
    config: AudioTrimConfigRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """保存音频裁剪配置"""
    try:
        config_json = json.dumps({
            "method": config.method,
            "silence_threshold": config.silence_threshold,
            "min_silence_duration": config.min_silence_duration,
            "tail_buffer": config.tail_buffer,
            "energy_threshold": config.energy_threshold
        })

        create_or_update_system_setting(db, "audio_trim_config", config_json, "音频尾部裁剪配置")

        logger.info(f"[音频裁剪] 配置已保存: {config_json}")

        return {"code": 200, "message": "配置保存成功"}
    except Exception as e:
        logger.error(f"保存音频裁剪配置失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/detect")
async def detect_silence_api(
    request: DetectSilenceRequest,
    current_user: User = Depends(require_admin)
):
    """检测视频末尾静音"""
    try:
        if not os.path.exists(request.video_path):
            raise HTTPException(status_code=404, detail="视频文件不存在")

        trimmer = get_trimmer()

        # 获取视频时长
        video_duration = trimmer.get_video_duration(request.video_path)

        # 检测末尾静音
        tail_silence = trimmer.detect_tail_silence(
            request.video_path,
            threshold_db=request.threshold_db,
            min_duration=request.min_duration
        )

        if tail_silence:
            return {
                "video_duration": video_duration,
                "tail_silence": {
                    "start": tail_silence.start,
                    "end": tail_silence.end,
                    "duration": tail_silence.duration
                }
            }
        else:
            return {
                "video_duration": video_duration,
                "tail_silence": None
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"检测静音失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/trim")
async def trim_video_api(
    request: TrimRequest,
    current_user: User = Depends(require_admin)
):
    """裁剪视频末尾静音"""
    try:
        if not os.path.exists(request.video_path):
            raise HTTPException(status_code=404, detail="视频文件不存在")

        trimmer = get_trimmer()

        # 设置参数
        trimmer.DEFAULT_SILENCE_THRESHOLD = request.silence_threshold
        trimmer.DEFAULT_MIN_SILENCE_DURATION = request.min_silence_duration
        trimmer.DEFAULT_TAIL_BUFFER = request.tail_buffer

        # 执行裁剪
        result = trimmer.auto_trim_tail_silence(
            video_path=request.video_path,
            output_path=request.output_path,
            method=request.method
        )

        # 更新统计
        update_statistics(result, request.video_path)

        return {
            "success": result.success,
            "output_path": result.output_path,
            "original_duration": result.original_duration,
            "trimmed_duration": result.trimmed_duration,
            "removed_duration": result.removed_duration,
            "method": result.method,
            "message": result.message
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"裁剪视频失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/statistics")
async def get_statistics(
    current_user: User = Depends(require_admin)
):
    """获取处理统计"""
    return _statistics

@router.get("/methods")
async def get_available_methods(
    current_user: User = Depends(require_admin)
):
    """获取可用的处理方法"""
    return {
        "methods": [
            {
                "id": "auto",
                "name": "自动选择",
                "description": "依次尝试所有方法，推荐使用"
            },
            {
                "id": "silence_detect",
                "name": "静音检测",
                "description": "使用FFmpeg silencedetect检测静音段落"
            },
            {
                "id": "duration_align",
                "name": "时长对齐",
                "description": "对齐音视频流时长"
            },
            {
                "id": "waveform",
                "name": "波形分析",
                "description": "使用RMS能量分析检测低能量尾部"
            }
        ]
    }

@router.post("/batch")
async def batch_trim_api(
    video_paths: List[str],
    method: str = "auto",
    current_user: User = Depends(require_admin)
):
    """批量裁剪视频末尾静音"""
    results = []

    trimmer = get_trimmer()

    for video_path in video_paths:
        try:
            if not os.path.exists(video_path):
                results.append({
                    "video_path": video_path,
                    "success": False,
                    "message": "文件不存在"
                })
                continue

            result = trimmer.auto_trim_tail_silence(
                video_path=video_path,
                method=method
            )

            update_statistics(result, video_path)

            results.append({
                "video_path": video_path,
                "success": result.success,
                "removed_duration": result.removed_duration,
                "method": result.method,
                "message": result.message
            })
        except Exception as e:
            results.append({
                "video_path": video_path,
                "success": False,
                "message": str(e)
            })

    return {
        "total": len(video_paths),
        "success_count": sum(1 for r in results if r["success"]),
        "results": results
    }

@router.get("/stream_info")
async def get_stream_info(
    video_path: str,
    current_user: User = Depends(require_admin)
):
    """获取视频流信息"""
    try:
        if not os.path.exists(video_path):
            raise HTTPException(status_code=404, detail="视频文件不存在")

        trimmer = get_trimmer()
        durations = trimmer.get_stream_durations(video_path)

        return {
            "video_path": video_path,
            "video_duration": durations.get("video", 0),
            "audio_duration": durations.get("audio", 0),
            "container_duration": durations.get("container", 0),
            "duration_diff": abs(durations.get("video", 0) - durations.get("audio", 0))
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取流信息失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
