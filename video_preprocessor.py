"""
视频预处理模块 - 解决开拍API "get audio fail" 问题

功能:
1. 检测视频是否有音频轨道
2. 检测音频编码格式
3. 为无音频视频添加静音轨道
4. 转码非标准音频为AAC格式
5. 一键预处理视频以兼容开拍API
"""

import os
import subprocess
import json
import logging
import shutil
from typing import Optional, Tuple, Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)


class VideoPreprocessor:
    """视频预处理器 - 修复音频问题以兼容开拍API"""

    # 开拍支持的音频编码
    SUPPORTED_AUDIO_CODECS = ['aac', 'mp3', 'pcm_s16le', 'pcm_s24le']

    # 临时文件目录
    TEMP_DIR = 'temp/preprocessed'

    def __init__(self, ffmpeg_path: str = 'ffmpeg', ffprobe_path: str = 'ffprobe'):
        """
        初始化预处理器

        Args:
            ffmpeg_path: ffmpeg可执行文件路径
            ffprobe_path: ffprobe可执行文件路径
        """
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path

        # 确保临时目录存在
        os.makedirs(self.TEMP_DIR, exist_ok=True)

    def get_video_info(self, video_path: str) -> Optional[Dict[str, Any]]:
        """
        获取视频详细信息

        Args:
            video_path: 视频文件路径

        Returns:
            视频信息字典，失败返回None
        """
        try:
            cmd = [
                self.ffprobe_path,
                '-v', 'quiet',
                '-print_format', 'json',
                '-show_format',
                '-show_streams',
                video_path
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)

            if result.returncode == 0:
                return json.loads(result.stdout)
            else:
                logger.error(f"ffprobe失败: {result.stderr}")
                return None

        except subprocess.TimeoutExpired:
            logger.error(f"ffprobe超时: {video_path}")
            return None
        except Exception as e:
            logger.error(f"获取视频信息失败: {e}")
            return None

    def check_audio_track(self, video_path: str) -> Tuple[bool, Optional[Dict]]:
        """
        检测视频是否有音频轨道

        Args:
            video_path: 视频文件路径

        Returns:
            (has_audio, audio_stream_info) - 是否有音频轨道，音频流信息
        """
        info = self.get_video_info(video_path)

        if not info or 'streams' not in info:
            return False, None

        for stream in info['streams']:
            if stream.get('codec_type') == 'audio':
                return True, stream

        return False, None

    def get_audio_codec(self, video_path: str) -> Optional[str]:
        """
        获取音频编码格式

        Args:
            video_path: 视频文件路径

        Returns:
            音频编码名称，无音频返回None
        """
        has_audio, audio_info = self.check_audio_track(video_path)

        if has_audio and audio_info:
            return audio_info.get('codec_name', '').lower()

        return None

    def get_video_duration(self, video_path: str) -> float:
        """
        获取视频时长（秒）

        Args:
            video_path: 视频文件路径

        Returns:
            视频时长（秒）
        """
        info = self.get_video_info(video_path)

        if info and 'format' in info:
            duration = info['format'].get('duration')
            if duration:
                return float(duration)

        # 尝试从视频流获取
        if info and 'streams' in info:
            for stream in info['streams']:
                if stream.get('codec_type') == 'video':
                    duration = stream.get('duration')
                    if duration:
                        return float(duration)

        return 0.0

    def add_silent_audio(self, input_path: str, output_path: str) -> bool:
        """
        为无音频视频添加静音AAC轨道

        Args:
            input_path: 输入视频路径
            output_path: 输出视频路径

        Returns:
            是否成功
        """
        try:
            duration = self.get_video_duration(input_path)

            if duration <= 0:
                logger.error(f"无法获取视频时长: {input_path}")
                return False

            # 使用anullsrc生成静音音频，并与视频合并
            cmd = [
                self.ffmpeg_path,
                '-y',  # 覆盖输出
                '-i', input_path,  # 输入视频
                '-f', 'lavfi',
                '-i', f'anullsrc=channel_layout=stereo:sample_rate=44100',  # 静音音频源
                '-t', str(duration),  # 限制音频时长
                '-c:v', 'copy',  # 视频流直接复制，不重新编码
                '-c:a', 'aac',  # 音频编码为AAC
                '-b:a', '128k',  # 音频比特率
                '-shortest',  # 以最短流为准
                '-map', '0:v:0',  # 使用输入视频流
                '-map', '1:a:0',  # 使用生成的音频流
                output_path
            ]

            logger.info(f"添加静音音频: {input_path} -> {output_path}")

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

            if result.returncode == 0:
                logger.info(f"静音音频添加成功: {output_path}")
                return True
            else:
                logger.error(f"添加静音音频失败: {result.stderr}")
                return False

        except subprocess.TimeoutExpired:
            logger.error(f"添加静音音频超时: {input_path}")
            return False
        except Exception as e:
            logger.error(f"添加静音音频异常: {e}")
            return False

    def transcode_audio_to_aac(self, input_path: str, output_path: str) -> bool:
        """
        将非标准音频转码为AAC格式

        Args:
            input_path: 输入视频路径
            output_path: 输出视频路径

        Returns:
            是否成功
        """
        try:
            cmd = [
                self.ffmpeg_path,
                '-y',  # 覆盖输出
                '-i', input_path,
                '-c:v', 'copy',  # 视频流直接复制
                '-c:a', 'aac',  # 音频转码为AAC
                '-b:a', '128k',  # 音频比特率
                '-ar', '44100',  # 采样率
                '-ac', '2',  # 立体声
                output_path
            ]

            logger.info(f"音频转码AAC: {input_path} -> {output_path}")

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

            if result.returncode == 0:
                logger.info(f"音频转码成功: {output_path}")
                return True
            else:
                logger.error(f"音频转码失败: {result.stderr}")
                return False

        except subprocess.TimeoutExpired:
            logger.error(f"音频转码超时: {input_path}")
            return False
        except Exception as e:
            logger.error(f"音频转码异常: {e}")
            return False

    def diagnose_video(self, video_path: str) -> Dict[str, Any]:
        """
        诊断视频状态

        Args:
            video_path: 视频文件路径

        Returns:
            诊断结果字典
        """
        result = {
            'video_path': video_path,
            'exists': os.path.exists(video_path),
            'has_audio': False,
            'audio_codec': None,
            'is_codec_supported': False,
            'needs_preprocessing': False,
            'preprocessing_type': None,
            'duration': 0.0,
            'file_size': 0,
            'diagnosis_time': datetime.now().isoformat()
        }

        if not result['exists']:
            result['error'] = '文件不存在'
            return result

        result['file_size'] = os.path.getsize(video_path)
        result['duration'] = self.get_video_duration(video_path)

        has_audio, audio_info = self.check_audio_track(video_path)
        result['has_audio'] = has_audio

        if has_audio and audio_info:
            codec = audio_info.get('codec_name', '').lower()
            result['audio_codec'] = codec
            result['audio_info'] = {
                'channels': audio_info.get('channels'),
                'sample_rate': audio_info.get('sample_rate'),
                'bit_rate': audio_info.get('bit_rate'),
            }
            result['is_codec_supported'] = codec in self.SUPPORTED_AUDIO_CODECS

            if not result['is_codec_supported']:
                result['needs_preprocessing'] = True
                result['preprocessing_type'] = 'transcode_audio'
        else:
            result['needs_preprocessing'] = True
            result['preprocessing_type'] = 'add_silent_audio'

        return result

    def preprocess_video_for_kaipai(self, video_path: str,
                                     output_path: Optional[str] = None,
                                     force: bool = False) -> Tuple[bool, str, str]:
        """
        预处理视频以兼容开拍API（主入口函数）

        Args:
            video_path: 输入视频路径
            output_path: 输出路径（可选，默认生成临时文件）
            force: 是否强制处理（即使不需要）

        Returns:
            (success, processed_path, message) - 是否成功，处理后的视频路径，消息
        """
        # 诊断视频
        diagnosis = self.diagnose_video(video_path)

        if not diagnosis['exists']:
            return False, video_path, f"视频文件不存在: {video_path}"

        # 如果不需要预处理且不强制，直接返回原路径
        if not diagnosis['needs_preprocessing'] and not force:
            logger.info(f"视频无需预处理: {video_path}")
            return True, video_path, "视频已符合要求，无需预处理"

        # 生成输出路径
        if not output_path:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = os.path.basename(video_path)
            name, ext = os.path.splitext(filename)
            output_path = os.path.join(self.TEMP_DIR, f"{name}_preprocessed_{timestamp}{ext}")

        # 确保输出目录存在
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        # 根据诊断结果执行预处理
        preprocessing_type = diagnosis.get('preprocessing_type')

        if preprocessing_type == 'add_silent_audio':
            logger.info(f"视频无音频轨道，添加静音音频: {video_path}")
            success = self.add_silent_audio(video_path, output_path)
            msg = "已添加静音音频轨道" if success else "添加静音音频失败"

        elif preprocessing_type == 'transcode_audio':
            logger.info(f"音频编码不支持({diagnosis['audio_codec']})，转码为AAC: {video_path}")
            success = self.transcode_audio_to_aac(video_path, output_path)
            msg = f"已将音频从{diagnosis['audio_codec']}转码为AAC" if success else "音频转码失败"

        elif force:
            # 强制模式：即使不需要也进行音频标准化
            logger.info(f"强制预处理，标准化音频: {video_path}")
            success = self.transcode_audio_to_aac(video_path, output_path)
            msg = "已强制标准化音频" if success else "强制预处理失败"

        else:
            return True, video_path, "无需预处理"

        if success:
            return True, output_path, msg
        else:
            return False, video_path, msg

    def cleanup_temp_files(self, max_age_hours: int = 24):
        """
        清理临时文件

        Args:
            max_age_hours: 最大保留时间（小时）
        """
        try:
            import time
            now = time.time()
            max_age_seconds = max_age_hours * 3600

            for filename in os.listdir(self.TEMP_DIR):
                filepath = os.path.join(self.TEMP_DIR, filename)
                if os.path.isfile(filepath):
                    file_age = now - os.path.getmtime(filepath)
                    if file_age > max_age_seconds:
                        os.remove(filepath)
                        logger.info(f"清理临时文件: {filepath}")

        except Exception as e:
            logger.error(f"清理临时文件失败: {e}")


# 全局实例
_preprocessor = None

def get_preprocessor() -> VideoPreprocessor:
    """获取视频预处理器单例"""
    global _preprocessor
    if _preprocessor is None:
        _preprocessor = VideoPreprocessor()
    return _preprocessor


def preprocess_video_for_kaipai(video_path: str,
                                 output_path: Optional[str] = None,
                                 force: bool = False) -> Tuple[bool, str, str]:
    """
    预处理视频以兼容开拍API（便捷函数）

    Args:
        video_path: 输入视频路径
        output_path: 输出路径（可选）
        force: 是否强制处理

    Returns:
        (success, processed_path, message)
    """
    return get_preprocessor().preprocess_video_for_kaipai(video_path, output_path, force)


def diagnose_video(video_path: str) -> Dict[str, Any]:
    """
    诊断视频状态（便捷函数）

    Args:
        video_path: 视频文件路径

    Returns:
        诊断结果字典
    """
    return get_preprocessor().diagnose_video(video_path)


if __name__ == '__main__':
    # 测试代码
    import sys

    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) > 1:
        test_video = sys.argv[1]

        print(f"\n{'='*60}")
        print(f"诊断视频: {test_video}")
        print(f"{'='*60}")

        result = diagnose_video(test_video)
        for key, value in result.items():
            print(f"  {key}: {value}")

        print(f"\n{'='*60}")
        print("执行预处理...")
        print(f"{'='*60}")

        success, processed_path, msg = preprocess_video_for_kaipai(test_video)
        print(f"  成功: {success}")
        print(f"  输出: {processed_path}")
        print(f"  消息: {msg}")
    else:
        print("用法: python video_preprocessor.py <video_path>")
