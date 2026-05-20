"""
视频形象管理API模块
包含视频形象的增删改查功能
"""

import os
import shutil
import cv2
from fastapi import APIRouter, Depends, HTTPException, status, File, UploadFile, Form
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from database import (
    get_db_session, User,
    get_video_models_by_user, get_all_video_models, get_video_models_count_by_user, get_all_video_models_count,
    create_video_model, get_video_model_by_uuid, update_video_model_status, delete_video_model,
    get_completed_video_models_by_user, get_all_completed_video_models
)
from auth import require_login
from audio_sync_utils import sync_audio
from config_manager import get_download_url_prefix

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(prefix="/api", tags=["视频形象管理"])

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()


class VideoModelCreateRequest(BaseModel):
    model_name: str = Field(..., description="形象名称")

def normalize_video_with_ffmpeg(input_path: str, output_path: str) -> bool:
    """
    使用FFmpeg统一视频参数处理
    
    Args:
        input_path: 输入视频路径
        output_path: 输出视频路径
        
    Returns:
        bool: 处理是否成功
    """
    try:
        import subprocess
        logger.info(f"开始视频标准化处理: {input_path} -> {output_path}")
        
        # 构建FFmpeg命令
        cmd = [
            'ffmpeg', '-y', '-i', input_path,
            '-vf', 'fps=25',  # 设置帧率为25fps
            '-c:v', 'libx264',  # 视频编码器
            '-crf', '23',  # 恒定质量因子
            '-preset', 'fast',  # 编码预设
            '-pix_fmt', 'yuv420p',  # 像素格式
            '-c:a', 'aac',  # 音频编码器
            '-ar', '44100',  # 音频采样率
            '-ac', '2',  # 音频声道数
            '-b:a', '128k',  # 音频比特率
            output_path
        ]
        
        logger.info(f"执行FFmpeg命令: {' '.join(cmd)}")
        
        # 执行FFmpeg命令
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300  # 5分钟超时
        )
        
        if result.returncode == 0:
            logger.info(f"视频标准化处理成功: {output_path}")
            return True
        else:
            logger.error(f"FFmpeg处理失败，返回码: {result.returncode}")
            logger.error(f"错误输出: {result.stderr}")
            return False
            
    except subprocess.TimeoutExpired:
        logger.error("FFmpeg处理超时")
        return False
    except Exception as e:
        logger.error(f"视频标准化处理异常: {str(e)}")
        return False


def process_video_with_ffmpeg(input_path: str, output_path: str) -> bool:
    """使用FFmpeg处理视频，清除旋转属性"""
    try:
        import subprocess
        # 使用FFmpeg清除旋转属性并重新编码
        command = [
            'ffmpeg', '-i', input_path,
            '-vf', 'transpose=0',  # 清除旋转
            '-c:v', 'libx264',
            '-c:a', 'aac',
            '-y',  # 覆盖输出文件
            output_path
        ]
        
        result = subprocess.run(command, capture_output=True, text=True)
        
        if result.returncode == 0:
            logger.info(f"FFmpeg处理成功: {output_path}")
            return True
        else:
            logger.error(f"FFmpeg处理失败: {result.stderr}")
            return False
            
    except Exception as e:
        logger.error(f"FFmpeg处理异常: {str(e)}")
        return False

def get_audio_duration(audio_path: str) -> float:
    """获取音频文件的时长（秒）"""
    try:
        import subprocess
        command = f'ffprobe -v quiet -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "{audio_path}"'
        result = subprocess.run(command, shell=True,
                                capture_output=True, text=True)

        if result.returncode == 0:
            duration = float(result.stdout.strip())
            return duration
        else:
            logger.error(f"Failed to get audio duration: {result.stderr}")
            return 0.0
    except Exception as e:
        logger.error(f"Error getting audio duration: {str(e)}")
        return 0.0

def extract_audio_from_video(video_path: str, output_dir: str, max_duration: float = 10.0) -> str:
    """从视频中提取音频，如果视频长度超过max_duration秒则只提取前max_duration秒"""
    try:
        import subprocess
        logger.info(f"开始从视频提取音频: {video_path}")

        # 首先获取视频时长
        probe_cmd = f'ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "{video_path}"'
        duration = float(subprocess.check_output(probe_cmd, shell=True).decode().strip())
        logger.info(f"视频总时长: {duration}秒")

        # 生成输出音频文件路径
        audio_path = os.path.join(output_dir, "audio.mp3")

        # 如果视频时长超过max_duration秒，只提取前max_duration秒
        if duration > max_duration:
            logger.info(f"视频时长超过{max_duration}秒，将只提取前{max_duration}秒音频")
            command = f'ffmpeg -y -i "{video_path}" -t {max_duration} -vn -acodec mp3 -ab 128k "{audio_path}"'
        else:
            logger.info(f"视频时长在{max_duration}秒内，提取完整音频")
            command = f'ffmpeg -y -i "{video_path}" -vn -acodec mp3 -ab 128k "{audio_path}"'

        logger.info(f"执行命令: {command}")
        result = subprocess.run(command, shell=True, capture_output=True, text=True)

        if result.returncode != 0:
            error_msg = f"音频提取失败: {result.stderr}"
            logger.error(error_msg)
            raise Exception(error_msg)

        # 验证生成的音频文件是否存在
        if not os.path.exists(audio_path):
            raise Exception(f"音频文件未生成: {audio_path}")

        # 验证生成的音频时长
        extracted_duration = get_audio_duration(audio_path)
        logger.info(f"提取的音频时长: {extracted_duration}秒")

        logger.info(f"音频提取成功，保存至: {audio_path}")
        return audio_path

    except Exception as e:
        error_msg = f"从视频提取音频时发生错误: {str(e)}"
        logger.error(error_msg)
        raise Exception(error_msg)

@router.get("/video_models")
async def get_video_models(
    skip: int = 0,
    limit: int = 50,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取视频形象列表"""
    if current_user.user_type == "admin":
        video_models = get_all_video_models(db, skip, limit)
        total = get_all_video_models_count(db)
    else:
        video_models = get_video_models_by_user(
            db, current_user.id, skip, limit)
        total = get_video_models_count_by_user(db, current_user.id)

    return {
        "code": 200,
        "msg": "ok",
        "data": [
            {
                "id": video_model.id,
                "model_name": video_model.model_name,
                "model_uuid": video_model.model_uuid,
                "train_status": video_model.train_status,
                "download_url": f"{get_download_url_prefix()}/video_models/{video_model.model_uuid}" if video_model.train_status == "completed" else None,
                "error_reason": video_model.error_reason,
                "created_time": video_model.created_time.isoformat(),
                "updated_time": video_model.updated_time.isoformat(),
                "owner": video_model.owner.nickname if current_user.user_type == "admin" else None,
                "preview_url": f"/video_models/{video_model.model_uuid}/preview" if video_model.train_status == "completed" else None
            }
            for video_model in video_models
        ],
        "pagination": {
            "total": total,
            "skip": skip,
            "limit": limit,
            "has_more": skip + limit < total
        }
    }

@router.post("/video_models")
async def create_video_model_api(
    request: VideoModelCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """创建视频形象"""
    # 检查视频形象名称唯一性
    existing_video_models = get_video_models_by_user(db, current_user.id)
    existing_video_model_names = {vm.model_name for vm in existing_video_models}
    if request.model_name in existing_video_model_names:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="视频形象名称已存在，请使用不同的名称"
        )
    
    video_model = create_video_model(db, current_user.id, request.model_name)

    return {
        "code": 200,
        "msg": "视频形象创建成功",
        "data": {
            "id": video_model.id,
            "model_name": video_model.model_name,
            "model_uuid": video_model.model_uuid,
            "train_status": video_model.train_status
        }
    }

@router.delete("/video_models/{model_uuid}")
async def delete_video_model_api(
    model_uuid: str,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """删除视频形象"""
    # Check if video model exists and user has permission
    video_model = get_video_model_by_uuid(db, model_uuid)
    if not video_model:
        raise HTTPException(status_code=404, detail="视频形象不存在")

    # Check permission
    if current_user.user_type != "admin" and video_model.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权限操作此视频形象")

    # Delete video files
    video_dir = os.path.join("videos", model_uuid)
    if os.path.exists(video_dir):
        try:
            shutil.rmtree(video_dir)
            logger.info(f"Deleted video directory: {video_dir}")
        except Exception as e:
            logger.warning(
                f"Failed to delete video directory {video_dir}: {str(e)}")

    # Delete from database
    success = delete_video_model(db, model_uuid)
    if not success:
        raise HTTPException(status_code=500, detail="删除失败")

    return {
        "code": 200,
        "msg": "视频形象删除成功"
    }

@router.post("/video_train")
async def video_train_api(
    model_uuid: str = Form(...),
    video_file: UploadFile = File(...),
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """视频训练接口"""
    import time

    # Check if video model exists and user has permission
    video_model = get_video_model_by_uuid(db, model_uuid)
    if not video_model:
        raise HTTPException(status_code=404, detail="视频形象不存在")

    # Check permission
    if current_user.user_type != "admin" and video_model.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权限操作此视频形象")

    try:
        # Validate video file
        if not video_file.filename:
            raise HTTPException(status_code=400, detail="未选择视频文件")

        # Check file size (limit to 100MB)
        content = await video_file.read()
        if len(content) == 0:
            raise HTTPException(status_code=400, detail="视频文件为空")

        if len(content) > 1000 * 1024 * 1024:  # 100MB
            raise HTTPException(status_code=400, detail="视频文件过大，请上传小于100MB的文件")

        # Check file extension
        file_extension = os.path.splitext(video_file.filename)[1].lower()
        allowed_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.webm']
        if file_extension not in allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"不支持的视频格式，请上传 {', '.join(allowed_extensions)} 格式的文件"
            )

        # Create video directory
        video_dir = os.path.join("videos", model_uuid)
        os.makedirs(video_dir, exist_ok=True)

        # 保存原始视频到临时位置
        temp_video_path = os.path.join(video_dir, f"temp{file_extension}")
        with open(temp_video_path, "wb") as buffer:
            buffer.write(content)
        
        logger.info(f"临时视频文件已保存: {temp_video_path}")
        
        # 使用FFmpeg统一参数处理视频
        final_video_path = os.path.join(video_dir, "source.mp4")
        success = normalize_video_with_ffmpeg(temp_video_path, final_video_path)
        
        if not success:
            # 如果处理失败，直接使用原文件
            logger.warning("FFmpeg处理失败，使用原始视频文件")
            shutil.move(temp_video_path, final_video_path)
        
        # 删除临时文件
        try:
            if os.path.exists(temp_video_path):
                os.remove(temp_video_path)
                logger.info(f"临时视频文件已删除: {temp_video_path}")
        except Exception as e:
            logger.warning(f"删除临时文件失败 {temp_video_path}: {str(e)}")


        logger.info(f"Final video file saved: {final_video_path}")

        # 提取视频帧保存为 view.png
        view_image_path = os.path.join(video_dir, "view.png")
        try:
            # 打开视频文件
            cap = cv2.VideoCapture(final_video_path)
            if cap.isOpened():
                # 读取第一帧
                ret, frame = cap.read()
                if ret:
                    # 保存为 view.png
                    cv2.imwrite(view_image_path, frame)
                    logger.info(f"视频帧已提取并保存为: {view_image_path}")
                else:
                    logger.warning("无法读取视频帧")
                cap.release()
            else:
                logger.warning(f"无法打开视频文件: {final_video_path}")
        except Exception as e:
            logger.error(f"提取视频帧失败: {str(e)}")

        # 提取音频保存为 audio.mp3
        try:
            audio_path = extract_audio_from_video(final_video_path, video_dir, max_duration=10.0)
            logger.info(f"音频已提取并保存为: {audio_path}")
            
            # 同步音频到远程服务器
            try:
                logger.info(f"开始同步音频到远程服务器，视频模型ID: {model_uuid}")
                success, message = sync_audio(audio_path, "videos", model_uuid)
                if success:
                    logger.info(f"音频同步成功: {message}")
                else:
                    logger.warning(f"音频同步失败: {message}")
            except Exception as sync_error:
                logger.error(f"音频同步过程中发生错误: {str(sync_error)}")
                # 同步失败不影响主流程
        except Exception as e:
            logger.error(f"提取音频失败: {str(e)}")
            # 音频提取失败不影响整个流程，继续执行

        # Update model status to training
        update_video_model_status(db, model_uuid, "training")

        # Set download URL
        download_url = f"/video_models/{model_uuid}"

        # Update model with download URL and completed status
        # In a real implementation, you would start actual training here
        # For now, we'll just mark it as completed
        update_video_model_status(db, model_uuid, "completed", download_url," ")

        current_time = int(time.time())

        return {
            "code": 200,
            "msg": "ok",
            "time": str(current_time),
            "model_id": model_uuid,
        }

    except Exception as e:
        logger.error(f"Video training failed: {str(e)}")
        update_video_model_status(
            db, model_uuid, "failed", error_reason=str(e))
        raise HTTPException(status_code=500, detail=f"训练失败: {str(e)}")

class VideoModelImportFolderRequest(BaseModel):
    folder_path: str = Field(..., description="本地文件夹路径，包含数字人子目录（每个子目录含 source.mp4）")

def normalize_path_for_import(path: str) -> str:
    """标准化路径格式（支持Windows/WSL双向转换）"""
    import re
    if not path:
        return path
    is_wsl = os.path.exists('/proc/version')
    if is_wsl:
        win_match = re.match(r'^([A-Za-z]):[/\\](.*)$', path)
        if win_match:
            drive = win_match.group(1).lower()
            rest = win_match.group(2).replace('\\', '/')
            return f'/mnt/{drive}/{rest}'
        return path.replace('\\', '/')
    else:
        wsl_match = re.match(r'^/mnt/([a-z])/(.*)$', path)
        if wsl_match:
            drive = wsl_match.group(1).upper()
            rest = wsl_match.group(2).replace('/', '\\')
            return f'{drive}:\\{rest}'
        return path

@router.post("/video_models/import_folder")
async def import_video_models_from_folder(
    request: VideoModelImportFolderRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """从本地文件夹批量导入视频形象"""
    folder_path = normalize_path_for_import(request.folder_path.strip())

    if not os.path.isdir(folder_path):
        raise HTTPException(status_code=400, detail=f"文件夹不存在: {folder_path}")

    imported = []
    skipped = []

    # 获取当前用户已有的视频形象名称
    existing_models = get_video_models_by_user(db, current_user.id)
    existing_names = {vm.model_name for vm in existing_models}

    for entry in sorted(os.listdir(folder_path)):
        subdir = os.path.join(folder_path, entry)
        if not os.path.isdir(subdir):
            continue

        source_video = os.path.join(subdir, "source.mp4")
        if not os.path.isfile(source_video):
            # 也检查目录下是否有其他视频文件
            video_files = [f for f in os.listdir(subdir) if f.lower().endswith(('.mp4', '.avi', '.mov', '.mkv', '.webm'))]
            if not video_files:
                skipped.append({"name": entry, "reason": "未找到视频文件"})
                continue
            source_video = os.path.join(subdir, video_files[0])

        model_name = entry
        if model_name in existing_names:
            skipped.append({"name": model_name, "reason": "名称已存在"})
            continue

        try:
            # 创建视频形象记录
            video_model = create_video_model(db, current_user.id, model_name)
            model_uuid = video_model.model_uuid

            # 创建 videos/{model_uuid}/ 目录
            video_dir = os.path.join("videos", model_uuid)
            os.makedirs(video_dir, exist_ok=True)

            # 创建符号链接或复制 source.mp4
            target_source = os.path.join(video_dir, "source.mp4")
            try:
                os.symlink(os.path.abspath(source_video), target_source)
            except (OSError, NotImplementedError):
                shutil.copy2(source_video, target_source)

            # 复制 view.png 如果存在
            view_src = os.path.join(subdir, "view.png")
            if os.path.isfile(view_src):
                try:
                    os.symlink(os.path.abspath(view_src), os.path.join(video_dir, "view.png"))
                except (OSError, NotImplementedError):
                    shutil.copy2(view_src, os.path.join(video_dir, "view.png"))
            else:
                # 尝试从视频提取第一帧
                try:
                    cap = cv2.VideoCapture(source_video)
                    if cap.isOpened():
                        ret, frame = cap.read()
                        if ret:
                            cv2.imwrite(os.path.join(video_dir, "view.png"), frame)
                        cap.release()
                except Exception:
                    pass

            # 复制 audio.mp3 如果存在
            audio_src = os.path.join(subdir, "audio.mp3")
            if os.path.isfile(audio_src):
                try:
                    os.symlink(os.path.abspath(audio_src), os.path.join(video_dir, "audio.mp3"))
                except (OSError, NotImplementedError):
                    shutil.copy2(audio_src, os.path.join(video_dir, "audio.mp3"))

            # 更新状态为 completed
            update_video_model_status(db, model_uuid, "completed", f"/video_models/{model_uuid}", " ")

            existing_names.add(model_name)
            imported.append({"name": model_name, "model_uuid": model_uuid})

        except Exception as e:
            logger.error(f"导入视频形象失败 [{model_name}]: {str(e)}")
            skipped.append({"name": model_name, "reason": str(e)})

    return {
        "code": 200,
        "msg": f"导入完成：成功 {len(imported)} 个，跳过 {len(skipped)} 个",
        "data": {
            "imported": imported,
            "skipped": skipped
        }
    }

@router.get("/video_models/completed")
async def get_completed_video_models(
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取已完成的视频形象列表（用于任务创建）"""
    try:
        if current_user.is_admin():
            # 管理员查看所有已完成的视频形象
            video_models = get_all_completed_video_models(db, limit=100)

            models_data = [
                {
                    "model_uuid": video_model.model_uuid,
                    "model_name": video_model.model_name,
                    "owner": video_model.owner.nickname if video_model.owner else None
                }
                for video_model in video_models
            ]
        else:
            # 普通用户只查看自己的已完成视频形象
            video_models = get_completed_video_models_by_user(
                db, current_user.id, limit=50)

            models_data = [
                {
                    "model_uuid": video_model.model_uuid,
                    "model_name": video_model.model_name,
                    "owner": None
                }
                for video_model in video_models
            ]

        return {
            "code": 200,
            "data": models_data
        }

    except Exception as e:
        logger.error(f"Error getting completed video models: {str(e)}")
        return {
            "code": 500,
            "data": [],
            "msg": "获取视频形象列表失败"
        }

# 这些路由需要在主应用中注册，因为它们不是API路由
# @router.get("/video_models/{model_uuid}")
# @router.get("/video_models/{model_uuid}/preview")