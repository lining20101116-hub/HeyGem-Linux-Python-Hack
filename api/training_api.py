"""
训练和生成相关API模块
包含音频训练、视频生成等功能
"""

import os
import shutil
import time
import asyncio
import requests
import subprocess
import traceback
from fastapi import APIRouter, Depends, HTTPException, status, File, UploadFile, Form
from sqlalchemy.orm import Session
from pydantic import BaseModel

from database import get_db_session, User, Model, Task, update_model_status, update_task_status
from auth import require_login, require_admin, check_task_permission
from audio_sync_utils import sync_audio
from video_synthesis import get_video_synthesizer

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(tags=["训练和生成"])

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()

# ��局变量
video_synthesizer = None

class StandardResponse(BaseModel):
    code: int
    msg: str
    time: str
    model_id: str = None
    task_id: str = None

class VideoGenerateRequest(BaseModel):
    task_uuid: str
    model_uuid: str = None  # 当使用GPT-SoVITS时必需
    video_model_uuid: str
    content: str = None  # 当使用GPT-SoVITS时必需
    use_uploaded_audio: bool = False  # 是否使用上传的音频文件

def get_audio_duration(audio_path: str) -> float:
    """获取音频文件的时长（秒）"""
    try:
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

def adjust_audio_duration(input_path: str, output_path: str, target_duration: float = 5.0) -> bool:
    """
    调整音频文件时长到指定范围内

    Args:
        input_path: 输入音频文件路径
        output_path: 输出音频文件路径
        target_duration: 目标时长（秒），默认5秒

    Returns:
        bool: 是否成功调整
    """
    try:
        current_duration = get_audio_duration(input_path)

        if current_duration == 0.0:
            logger.error("无法获取音频时长")
            return False

        logger.info(f"原始音频时长: {current_duration:.2f}秒")

        if 3.0 <= current_duration <= 10.0:
            # 时长在范围内，直接复制
            logger.info("音频时长在3-10秒范围内，直接使用")
            shutil.copy2(input_path, output_path)
            return True

        elif current_duration < 3.0:
            # 时长太短，需要拼接
            logger.info(
                f"音频时长{current_duration:.2f}秒太短，需要拼接到{target_duration}秒")
            return extend_audio(input_path, output_path, target_duration)

        else:
            # 时长太长，需要截断
            logger.info(
                f"音频时长{current_duration:.2f}秒太长，需要截断到{target_duration}秒")
            return truncate_audio(input_path, output_path, target_duration)

    except Exception as e:
        logger.error(f"调整音频时长时发生错误: {str(e)}")
        return False

def extend_audio(input_path: str, output_path: str, target_duration: float) -> bool:
    """
    通过重复拼接来延长音频
    """
    try:
        current_duration = get_audio_duration(input_path)
        repeat_times = int(target_duration / current_duration) + 1

        # 创建临时文件列表
        temp_list_file = output_path + "_list.txt"

        with open(temp_list_file, 'w') as f:
            for _ in range(repeat_times):
                f.write(f"file '{os.path.abspath(input_path)}'\n")

        # 使用ffmpeg拼接音频
        command = f'ffmpeg -f concat -safe 0 -i "{temp_list_file}" -t {target_duration} -c copy "{output_path}"'
        result = subprocess.run(command, shell=True,
                                capture_output=True, text=True)

        # 清理临时文件
        if os.path.exists(temp_list_file):
            os.remove(temp_list_file)

        if result.returncode == 0:
            logger.info(f"成功将音频延长到{target_duration}秒")
            return True
        else:
            logger.error(f"音频延长失败: {result.stderr}")
            return False

    except Exception as e:
        logger.error(f"延长音频时发生错误: {str(e)}")
        return False


def truncate_audio(input_path: str, output_path: str, target_duration: float) -> bool:
    """
    截断音频到指定时长
    """
    try:
        command = f'ffmpeg -i "{input_path}" -t {target_duration} -c copy "{output_path}"'
        result = subprocess.run(command, shell=True,
                                capture_output=True, text=True)

        if result.returncode == 0:
            logger.info(f"成功将音频截断到{target_duration}秒")
            return True
        else:
            logger.error(f"音频截断失败: {result.stderr}")
            return False

    except Exception as e:
        logger.error(f"截断音频时发生错误: {str(e)}")
        return False


async def generate_audio_from_text(content: str, task_id: str, task_dir: str, model_id: str) -> str:
    """使用 GPT-SoVITS API 生成音频"""
    try:
        logger.info(f"开始调用 GPT-SoVITS API 生成音频...")
        logger.info(f"输入文本: {content}")
        logger.info(f"任务ID: {task_id}")
        logger.info(f"任务目录: {task_dir}")
        logger.info(f"模型ID: {model_id}")

        # 使用远程服务器上的参考音频全路径
        remote_audio_path = f"/mnt/public/HeyGem-Linux-Python-Hack/audio/{model_id}/audio.mp3"
        logger.info(f"使用远程服务器音频文件全路径: {remote_audio_path}")

        # 调用 GPT-SoVITS API
        url = "http://localhost:11996/tts_url"
        params = {
            "text": content,
            "audio_paths": [remote_audio_path]
        }
        import json
        logger.info(
            f"API 请求参数: {json.dumps(params, ensure_ascii=False, indent=2)}")

        logger.info("发送 API 请求...")
        response = requests.post(url, json=params)
        logger.info(f"API 响应状态码: {response.status_code}")

        if response.status_code == 200:
            # 保存生成的音频文件到任务目录
            audio_path = os.path.abspath(
                os.path.join(task_dir, "generated_audio.wav"))

            logger.info(f"保存生成的音频到: {audio_path}")

            with open(audio_path, "wb") as f:
                f.write(response.content)

            logger.info("音频文件保存成功")
            return audio_path
        else:
            error_msg = f"GPT-SoVITS API 调用失败: 状态码 {response.status_code}, 响应内容: {response.text}"
            logger.error(error_msg)
            raise Exception(error_msg)

    except requests.exceptions.ConnectionError as e:
        error_msg = f"连接 GPT-SoVITS API 失败: {str(e)}"
        logger.error(error_msg)
        logger.error("请确认 GPT-SoVITS 服务是否在运行于 http://localhost:11996/tts_url")
        raise Exception(error_msg)
    except Exception as e:
        error_msg = f"生成音频过程中发生错误: {str(e)}"
        logger.error(error_msg)
        logger.error(f"错误详情: {traceback.format_exc()}")
        raise Exception(error_msg)

@router.post("/audio_train", response_model=StandardResponse)
async def audio_train(
    model_uuid: str = Form(...),
    audio_file: UploadFile = File(...),
    db: Session = Depends(get_db_with_pool)
):
    """音频训练接口"""
    current_time = int(time.time())

    # Find model by UUID
    model = db.query(Model).filter(Model.model_uuid == model_uuid).first()
    if not model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="模型不存在"
        )

    # Create audio directory
    audio_dir = os.path.join("audio", model_uuid)
    os.makedirs(audio_dir, exist_ok=True)

    # Save original audio file
    file_extension = os.path.splitext(audio_file.filename)[1]
    original_audio_path = os.path.join(audio_dir, f"original{file_extension}")
    final_audio_path = os.path.join(audio_dir, f"audio{file_extension}")

    try:
        # Save uploaded file
        with open(original_audio_path, "wb") as buffer:
            shutil.copyfileobj(audio_file.file, buffer)

        logger.info(f"Original audio file saved to: {original_audio_path}")

        # Check and adjust audio duration
        logger.info("检查音频文件时长...")
        current_duration = get_audio_duration(original_audio_path)

        if current_duration == 0.0:
            raise Exception("无法获取音频文件时长，可能文件格式不支持")

        logger.info(f"音频文件时长: {current_duration:.2f}秒")

        # Adjust audio duration if needed
        if not (3.0 <= current_duration <= 10.0):
            logger.info("音频时长不在3-10秒范围内，开始调整...")

            # Update model status to processing
            update_model_status(db, model_uuid, "training",
                                error_reason="正在调整音频时长...")

            # Determine target duration
            if current_duration < 3.0:
                target_duration = 5.0  # Extend short audio to 5 seconds
            else:
                target_duration = 10.0  # Truncate long audio to 10 seconds

            success = adjust_audio_duration(
                original_audio_path, final_audio_path, target_duration)

            if not success:
                raise Exception("音频时长调整失败")

            # Verify adjusted duration
            adjusted_duration = get_audio_duration(final_audio_path)
            logger.info(f"调整后音频时长: {adjusted_duration:.2f}秒")

            if not (3.0 <= adjusted_duration <= 11.0):
                raise Exception(f"音频调整后时长{adjusted_duration:.2f}秒仍不在有效范围内")
        else:
            # Duration is already in range, just copy the file
            logger.info("音频时长在有效范围内，直接使用")
            shutil.copy2(original_audio_path, final_audio_path)

        # Clean up original file
        if os.path.exists(original_audio_path):
            os.remove(original_audio_path)
            

    except Exception as e:
        logger.error(f"Error processing audio file: {str(e)}")
        # Clean up files on error
        for path in [original_audio_path, final_audio_path]:
            if os.path.exists(path):
                try:
                    os.remove(path)
                except Exception:
                    pass

        update_model_status(db, model_uuid, "failed",
                            error_reason=f"音频处理失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"音频处理失败: {str(e)}"
        )

    # Update model status to training
    update_model_status(db, model_uuid, "training")


    try:
        # 模拟训练成功
        download_url = f"/models/{model_uuid}"
        update_model_status(db, model_uuid, "completed", download_url," ")
        logger.info(f"Model {model_uuid} training completed")
    except Exception as e:
        error_msg = f"训练失败: {str(e)}"
        update_model_status(db, model_uuid, "failed", error_reason=error_msg)
        logger.error(f"Model {model_uuid} training failed: {str(e)}")

    return StandardResponse(
        code=200,
        msg="ok",
        time=str(current_time),
        model_id=model_uuid
    )

@router.post("/video_gene", response_model=StandardResponse)
async def video_generate(
    model_uuid: str = Form(...),
    video_file: UploadFile = File(...),
    task_uuid: str = Form(...),
    content: str = Form(...),
    db: Session = Depends(get_db_with_pool)
):
    """视频合成接口（使用GPT-SoVITS生成音频）"""
    current_time = int(time.time())

    # Find model by UUID
    model = db.query(Model).filter(Model.model_uuid == model_uuid).first()
    if not model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="模型不存在"
        )

    # Find task by UUID
    task = db.query(Task).filter(Task.task_uuid == task_uuid).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不存在"
        )

    # Create temp directory for this task
    temp_dir = os.path.join("temp", task_uuid)
    os.makedirs(temp_dir, exist_ok=True)

    # Save video file to temp directory
    video_file_path = os.path.join(temp_dir, "input_video.mp4")
    try:
        with open(video_file_path, "wb") as buffer:
            shutil.copyfileobj(video_file.file, buffer)
        logger.info(f"Video file saved to: {video_file_path}")
    except Exception as e:
        logger.error(f"Error saving video file: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="视频文件保存失败"
        )

    # Update task status to processing
    update_task_status(db, task_uuid, "processing")

    # Check if video synthesizer is available
    global video_synthesizer
    if video_synthesizer is None:
        video_synthesizer = get_video_synthesizer()
        
    if video_synthesizer is None:
        update_task_status(db, task_uuid, "failed", error_reason="视频合成器未初始化")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="视频合成服务暂时不可用"
        )

    # Start processing task in background (使用GPT-SoVITS生成音频)
    try:
        asyncio.create_task(
            video_synthesizer.queue_synthesis_task(
                task_id=task_uuid,
                model_id=model_uuid,
                video_file_path=video_file_path,
                content=content,
                callback_url=""
            )
        )
        logger.info(f"任务 {task_uuid} 已提交到多线程视频合成器")
    except Exception as e:
        logger.error(f"提交任务到视频合成器失败: {str(e)}")
        update_task_status(db, task_uuid, "failed", error_reason=f"任务提交失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"任务提交失败: {str(e)}"
        )

    return StandardResponse(
        code=200,
        msg="ok",
        time=str(current_time),
        task_id=task_uuid
    )

@router.post("/video_gene_with_audio", response_model=StandardResponse)
async def video_generate_with_audio(
    task_uuid: str = Form(...),
    video_file: UploadFile = File(...),
    audio_file: UploadFile = File(...),
    db: Session = Depends(get_db_with_pool)
):
    """视频合成接口（使用上传的音频文件）"""
    current_time = int(time.time())

    # Find task by UUID
    task = db.query(Task).filter(Task.task_uuid == task_uuid).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不存在"
        )

    # Create temp directory for this task
    temp_dir = os.path.join("temp", task_uuid)
    os.makedirs(temp_dir, exist_ok=True)

    try:
        # Save video file to temp directory
        video_file_path = os.path.join(temp_dir, "input_video.mp4")
        with open(video_file_path, "wb") as buffer:
            shutil.copyfileobj(video_file.file, buffer)
        logger.info(f"Video file saved to: {video_file_path}")

        # Validate and save audio file
        if not audio_file.filename:
            raise HTTPException(status_code=400, detail="未选择��频文件")

        # Check audio file extension
        audio_extension = os.path.splitext(audio_file.filename)[1].lower()
        allowed_audio_extensions = ['.wav', '.mp3', '.m4a', '.aac', '.flac']
        if audio_extension not in allowed_audio_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"不支持的音频格式，请上传 {', '.join(allowed_audio_extensions)} 格式的文件"
            )

        # Save audio file to temp directory
        audio_file_path = os.path.join(temp_dir, f"uploaded_audio{audio_extension}")
        with open(audio_file_path, "wb") as buffer:
            shutil.copyfileobj(audio_file.file, buffer)
        logger.info(f"Audio file saved to: {audio_file_path}")

        # Update task status to processing
        update_task_status(db, task_uuid, "processing")

        # Check if video synthesizer is available
        global video_synthesizer
        if video_synthesizer is None:
            video_synthesizer = get_video_synthesizer()
            
        if video_synthesizer is None:
            update_task_status(db, task_uuid, "failed", error_reason="视频合成器未初始化")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="视频合成服务暂时不可用"
            )

        # Start processing task in background (使用上传的音��文件)
        try:
            asyncio.create_task(
                video_synthesizer.queue_synthesis_task(
                    task_id=task_uuid,
                    model_id=None,  # 不需要模型ID
                    video_file_path=video_file_path,
                    audio_file_path=audio_file_path,
                    callback_url=""
                )
            )
            logger.info(f"任务 {task_uuid} 已提交到多线程视频合成器（使用上传音频）")
        except Exception as e:
            logger.error(f"提交任务到视频合成器失败: {str(e)}")
            update_task_status(db, task_uuid, "failed", error_reason=f"任务提交失败: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"任务提交失败: {str(e)}"
            )

        return StandardResponse(
            code=200,
            msg="ok",
            time=str(current_time),
            task_id=task_uuid
        )

    except Exception as e:
        logger.error(f"Error in video_generate_with_audio: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"处理失败: {str(e)}"
        )

@router.post("/api/video_gene")
async def video_generate_api(
    request: VideoGenerateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """视频合成接口"""
    try:
        # 首先检查任务是否存在
        task = db.query(Task).filter(Task.task_uuid == request.task_uuid).first()
        if not task:
            return {
                "code": 404,
                "msg": "任务不存在"
            }

        # 检查任务权限
        if not check_task_permission(current_user, task.user_id):
            return {
                "code": 403,
                "msg": "无权限操作此任务"
            }

        # 更新任务状态为处理中
        update_task_status(db, request.task_uuid, "processing")

        # 检查视频合成器是否可用
        global video_synthesizer
        if video_synthesizer is None:
            video_synthesizer = get_video_synthesizer()
            
        if video_synthesizer is None:
            update_task_status(db, request.task_uuid, "failed", error_reason="视频合成器未初始化")
            return {
                "code": 503,
                "msg": "视频合成服务暂时不可用"
            }

        # 提交任务到视频合成器
        try:
            # 根据video_model_uuid获取视频文件路径
            video_dir = os.path.join("videos", request.video_model_uuid)
            if not os.path.exists(video_dir):
                update_task_status(db, request.task_uuid, "failed", error_reason="视频模型文件不存在")
                return {
                    "code": 404,
                    "msg": "视频模型文件不存在"
                }
            
            # 查找源视频文件
            source_files = [f for f in os.listdir(video_dir) if f.startswith("source.")]
            if not source_files:
                update_task_status(db, request.task_uuid, "failed", error_reason="源视频文件不存在")
                return {
                    "code": 404,
                    "msg": "源视频文件不存在"
                }
            
            video_file_path = os.path.join(video_dir, source_files[0])
            
            # 根据use_uploaded_audio参数决定调用方式
            if request.use_uploaded_audio:
                # 使用上传的音频文件，需要先获取音频文件路径
                # 这里需要根据实际业务逻辑获取音频文件路径
                # 暂时使用content作为音频文件路径的占位符
                asyncio.create_task(
                    video_synthesizer.queue_synthesis_task(
                        task_id=request.task_uuid,
                        model_id=request.model_uuid,
                        video_file_path=video_file_path,
                        audio_file_path=request.content,  # 使用content作为音频文件路径
                        callback_url=""
                    )
                )
            else:
                # 使用GPT-SoVITS生成音频
                asyncio.create_task(
                    video_synthesizer.queue_synthesis_task(
                        task_id=request.task_uuid,
                        model_id=request.model_uuid,
                        video_file_path=video_file_path,
                        content=request.content,
                        callback_url=""
                    )
                )
            logger.info(f"任务 {request.task_uuid} 已提交到视频合成器")
        except Exception as e:
            logger.error(f"提交任务到视频合成器失败: {str(e)}")
            update_task_status(db, request.task_uuid, "failed", error_reason=f"任务提交失败: {str(e)}")
            return {
                "code": 500,
                "msg": f"任务提交失败: {str(e)}"
            }

        return {
            "code": 200,
            "msg": "任务已提交，正在处理中",
            "data": {
                "task_uuid": request.task_uuid,
                "status": "processing"
            }
        }

    except Exception as e:
        logger.error(f"视频生成API错误: {str(e)}")
        return {
            "code": 500,
            "msg": f"处理失败: {str(e)}"
        }

# Video synthesizer management endpoints
@router.get("/api/video_synthesizer/status")
async def get_video_synthesizer_status(current_user: User = Depends(require_admin)):
    """获取视频合成器状态（管理员）"""
    global video_synthesizer

    if video_synthesizer is None:
        return {
            "code": 500,
            "msg": "视频合成器未初始化",
            "data": {
                "status": "not_initialized",
                "workers": 0
            }
        }

    # 获取工作线程状态
    workers_status = []
    for i, worker in enumerate(video_synthesizer.workers):
        worker_status = {
            "worker_id": worker.worker_id,
            "queue_size": worker.task_queue.qsize(),
            "is_alive": worker.worker_thread.is_alive() if worker.worker_thread else False,
            "running": worker.running
        }
        workers_status.append(worker_status)

    return {
        "code": 200,
        "msg": "ok",
        "data": {
            "status": "running",
            "num_workers": len(video_synthesizer.workers),
            "workers": workers_status
        }
    }

@router.post("/api/video_synthesizer/reconfigure")
async def reconfigure_video_synthesizer(
    num_workers: int = Form(...),
    current_user: User = Depends(require_admin)
):
    """重新配置视频合成器工作线程数量（管理员）"""
    global video_synthesizer

    if num_workers < 1 or num_workers > 32:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="工作线程数量必须在1-32之间"
        )

    try:
        logger.info(f"管理员 {current_user.username} 请求重新配置视频合成器，工作线程数: {num_workers}")

        # 重新配置视频合成器
        video_synthesizer = get_video_synthesizer(num_workers=num_workers)

        logger.info(f"视频合成器重新配置成功，工作线程数: {num_workers}")

        return {
            "code": 200,
            "msg": f"视频合成器重新配置成功，当前工作线程数: {len(video_synthesizer.workers)}",
            "data": {
                "num_workers": len(video_synthesizer.workers),
                "reconfigured_at": int(time.time())
            }
        }

    except Exception as e:
        logger.error(f"重新配置视频合成器失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"重新配置失败: {str(e)}"
        )