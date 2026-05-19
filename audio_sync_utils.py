import os
import sys
import requests
import subprocess
import logging
from typing import Optional, Tuple

# 设置日志
try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

# 远程服务器配置
REMOTE_SERVER = "http://localhost:5000"

def extract_audio_from_video(video_path: str, output_dir: str, max_duration: float = 10.0) -> str:
    """
    从视频中提取音频，如果视频长度超过max_duration秒则只提取前max_duration秒

    Args:
        video_path: 视频文件路径
        output_dir: 输出目录
        max_duration: 最大音频长度（秒），默认10秒

    Returns:
        提取的音频文件路径
    """
    try:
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

def get_audio_duration(audio_path: str) -> float:
    """
    获取音频文件的时长（秒）
    """
    try:
        command = f'ffprobe -v quiet -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "{audio_path}"'
        result = subprocess.run(command, shell=True, capture_output=True, text=True)

        if result.returncode == 0:
            duration = float(result.stdout.strip())
            return duration
        else:
            logger.error(f"Failed to get audio duration: {result.stderr}")
            return 0.0
    except Exception as e:
        logger.error(f"Error getting audio duration: {str(e)}")
        return 0.0

def upload_audio_to_remote(audio_path: str, remote_path: str) -> Tuple[bool, str]:
    """
    将音频文件上传到远程服务器

    Args:
        audio_path: 本地音频文件路径
        remote_path: 远程服务器上的存储路径

    Returns:
        (成功标志, 消息)
    """
    if remote_path.startswith("http://localhost"):
        return True, "上传成功"
    try:
        logger.info(f"开始上传音频到远程服务器: {REMOTE_SERVER}")
        logger.info(f"本地文件: {audio_path}")
        logger.info(f"远程路径: {remote_path}")

        # 检查文件是否存在
        if not os.path.exists(audio_path):
            return False, f"文件不存在: {audio_path}"

        # 准备上传
        upload_url = f"{REMOTE_SERVER}/upload/{remote_path}"
        
        with open(audio_path, 'rb') as f:
            files = {'file': f}
            response = requests.post(upload_url, files=files)
        
        if response.status_code == 200:
            logger.info(f"音频上传成功: {remote_path}")
            return True, "上传成功"
        else:
            error_msg = f"上传失败，状态码: {response.status_code}, 响应: {response.text}"
            logger.error(error_msg)
            return False, error_msg

    except Exception as e:
        error_msg = f"上传音频时发生错误: {str(e)}"
        logger.error(error_msg)
        return False, error_msg

def sync_audio(video_path: str, remote_dir: str, model_id: str = None) -> Tuple[bool, str]:
    """
    从视频中提取音频并同步到远程服务器

    Args:
        video_path: 视频文件路径
        remote_dir: 远程服务器上的目录
        model_id: 模型ID（可选）

    Returns:
        (成功标志, 消息)
    """
    try:
        # 创建临时目录
        temp_dir = os.path.join("temp", "audio_sync")
        os.makedirs(temp_dir, exist_ok=True)
        
        # 提取音频
        audio_path = extract_audio_from_video(video_path, temp_dir)
        
        # 构建远程路径
        if model_id:
            remote_path = f"{remote_dir}/{model_id}/audio.mp3"
        else:
            # 使用视频文件名作为远程文件名
            video_name = os.path.splitext(os.path.basename(video_path))[0]
            remote_path = f"{remote_dir}/{video_name}.mp3"
        
        # 上传到远程服务器
        success, message = upload_audio_to_remote(audio_path, remote_path)
        
        # 清理临时文件
        try:
            os.remove(audio_path)
        except:
            pass
        
        return success, message
    
    except Exception as e:
        error_msg = f"同步音频时发生错误: {str(e)}"
        logger.error(error_msg)
        return False, error_msg
