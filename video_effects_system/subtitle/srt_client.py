"""
SRT Server API客户端 (SRT Server Client)
=========================================

与srt_server（端口8883）通信，进行语音识别生成字幕
支持文件上传和流式识别两种模式
"""

import os
import time
import requests
from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass

try:
    from y_utils.logger import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("srt_client")


@dataclass
class TranscriptionResult:
    """语音识别结果"""
    success: bool
    srt_path: Optional[str] = None
    srt_content: Optional[str] = None
    word_timestamps: Optional[List[Dict]] = None
    duration: float = 0.0
    message: str = ""


class SRTServerClient:
    """
    srt_server API客户端

    与本地srt_server服务通信，进行语音识别
    """

    def __init__(self, server_url: str = "http://localhost:8883"):
        """
        初始化客户端

        Args:
            server_url: srt_server服务地址
        """
        self.server_url = server_url.rstrip('/')
        self.timeout = 3600  # 语音识别可能需要较长时间

    def check_server_health(self) -> bool:
        """
        检查服务器健康状态

        Returns:
            服务器是否可用
        """
        try:
            response = requests.get(
                f"{self.server_url}/health",
                timeout=5
            )
            return response.status_code == 200
        except Exception as e:
            logger.warning(f"[SRT客户端] 服务器连接失败: {e}")
            return False

    def transcribe_file(
        self,
        audio_path: str,
        output_srt: Optional[str] = None,
        language: str = "auto",
        word_timestamps: bool = True
    ) -> TranscriptionResult:
        """
        识别音频文件生成SRT字幕

        Args:
            audio_path: 音频/视频文件路径
            output_srt: 输出SRT文件路径（可选）
            language: 语言代码 (auto/zh/en等)
            word_timestamps: 是否生成单词级时间戳

        Returns:
            TranscriptionResult
        """
        if not os.path.exists(audio_path):
            return TranscriptionResult(
                success=False,
                message=f"音频文件不存在: {audio_path}"
            )

        # 默认输出路径
        if not output_srt:
            base_name = os.path.splitext(audio_path)[0]
            output_srt = f"{base_name}.srt"

        start_time = time.time()

        try:
            # 构建请求
            payload = {
                "audio_path": audio_path,
                "output_srt": output_srt,
                "language": language,
                "word_timestamps": word_timestamps
            }

            logger.info(f"[SRT客户端] 开始识别: {audio_path}")

            response = requests.post(
                f"{self.server_url}/transcribe/file",
                json=payload,
                timeout=self.timeout
            )

            if response.status_code == 200:
                result = response.json()

                if result.get("status") == "completed":
                    elapsed = time.time() - start_time
                    logger.info(f"[SRT客户端] 识别完成，耗时 {elapsed:.2f}秒")

                    return TranscriptionResult(
                        success=True,
                        srt_path=result.get("output_path", output_srt),
                        word_timestamps=result.get("word_timestamps"),
                        duration=elapsed,
                        message="识别成功"
                    )
                else:
                    return TranscriptionResult(
                        success=False,
                        message=result.get("message", "识别失败")
                    )
            else:
                return TranscriptionResult(
                    success=False,
                    message=f"服务器返回错误: {response.status_code}"
                )

        except requests.Timeout:
            return TranscriptionResult(
                success=False,
                message="识别超时"
            )
        except Exception as e:
            logger.error(f"[SRT客户端] 识别异常: {e}")
            return TranscriptionResult(
                success=False,
                message=str(e)
            )

    def transcribe_stream(
        self,
        audio_path: str,
        callback: Optional[callable] = None
    ) -> TranscriptionResult:
        """
        流式识别音频文件

        Args:
            audio_path: 音频文件路径
            callback: 进度回调函数

        Returns:
            TranscriptionResult
        """
        if not os.path.exists(audio_path):
            return TranscriptionResult(
                success=False,
                message=f"音频文件不存在: {audio_path}"
            )

        start_time = time.time()

        try:
            with open(audio_path, 'rb') as f:
                files = {'file': (os.path.basename(audio_path), f)}

                response = requests.post(
                    f"{self.server_url}/transcribe/stream",
                    files=files,
                    timeout=self.timeout
                )

            if response.status_code == 200:
                result = response.json()

                if result.get("status") == "completed":
                    elapsed = time.time() - start_time

                    return TranscriptionResult(
                        success=True,
                        srt_content=result.get("srt_content"),
                        word_timestamps=result.get("word_timestamps"),
                        duration=elapsed,
                        message="识别成功"
                    )

            return TranscriptionResult(
                success=False,
                message=f"服务器返回: {response.status_code}"
            )

        except Exception as e:
            logger.error(f"[SRT客户端] 流式识别异常: {e}")
            return TranscriptionResult(
                success=False,
                message=str(e)
            )

    def get_task_status(self, task_id: str) -> Dict[str, Any]:
        """
        获取异步任务状态

        Args:
            task_id: 任务ID

        Returns:
            任务状态信息
        """
        try:
            response = requests.get(
                f"{self.server_url}/task/{task_id}",
                timeout=10
            )
            if response.status_code == 200:
                return response.json()
            return {"status": "error", "message": f"HTTP {response.status_code}"}
        except Exception as e:
            return {"status": "error", "message": str(e)}


def transcribe_audio_to_srt(
    audio_path: str,
    output_srt: Optional[str] = None,
    server_url: str = "http://localhost:8883"
) -> Optional[str]:
    """
    便捷函数：识别音频生成SRT文件

    Args:
        audio_path: 音频文件路径
        output_srt: 输出SRT路径
        server_url: srt_server地址

    Returns:
        成功返回SRT文件路径，失败返回None
    """
    client = SRTServerClient(server_url)
    result = client.transcribe_file(audio_path, output_srt)

    if result.success:
        return result.srt_path
    else:
        logger.error(f"[SRT] 识别失败: {result.message}")
        return None


def transcribe_video_to_subtitles(
    video_path: str,
    effect_type: str = "karaoke",
    style_name: str = "douyin_yellow",
    server_url: str = "http://localhost:8883"
) -> Tuple[bool, list]:
    """
    便捷函数：识别视频生成字幕段落列表

    Args:
        video_path: 视频文件路径
        effect_type: 特效类型
        style_name: 样式名称
        server_url: srt_server地址

    Returns:
        (success, segments) - 成功标志和字幕段落列表
    """
    from .srt_parser import parse_srt_file, parse_word_timestamps
    from .subtitle_effects import SubtitleEffectType

    client = SRTServerClient(server_url)

    # 检查服务器
    if not client.check_server_health():
        logger.error("[SRT] 服务器不可用")
        return False, []

    # 识别视频
    result = client.transcribe_file(video_path, word_timestamps=True)

    if not result.success:
        logger.error(f"[SRT] 识别失败: {result.message}")
        return False, []

    # 解析结果
    try:
        effect = SubtitleEffectType(effect_type)
    except ValueError:
        effect = SubtitleEffectType.OUTLINE

    # 优先使用word_timestamps（用于卡拉OK效果）
    if result.word_timestamps and effect == SubtitleEffectType.KARAOKE:
        segments = parse_word_timestamps(
            result.word_timestamps,
            effect_type=effect,
            style_name=style_name
        )
    elif result.srt_path:
        segments = parse_srt_file(
            result.srt_path,
            effect_type=effect,
            style_name=style_name
        )
    else:
        logger.error("[SRT] 无有效识别结果")
        return False, []

    return True, segments
