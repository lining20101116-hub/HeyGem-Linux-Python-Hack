# -*- coding: utf-8 -*-
"""
背景音乐处理模块
实现为视频添加背景音乐功能，支持智能音量调节和淡入淡出效果
"""
import os
import re
import random
import subprocess
import configparser
from typing import Optional, List, Tuple
from datetime import datetime

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


def is_running_in_wsl() -> bool:
    """检测当前是否在WSL环境中运行"""
    try:
        with open('/proc/version', 'r') as f:
            content = f.read().lower()
            return 'microsoft' in content or 'wsl' in content
    except:
        return False


def convert_path_for_runtime(path: str) -> str:
    """根据运行环境自动转换路径"""
    if not path:
        return path

    path = path.strip()
    if path.startswith('/mnt/'):
        return path

    running_in_wsl = is_running_in_wsl()
    windows_path_pattern = re.match(r'^([A-Za-z]):[/\\](.*)$', path)

    if windows_path_pattern:
        drive_letter = windows_path_pattern.group(1).lower()
        rest_path = windows_path_pattern.group(2).replace('\\', '/')
        if running_in_wsl:
            return f"/mnt/{drive_letter}/{rest_path}"
        else:
            return f"{drive_letter.upper()}:/{rest_path}"

    return path.replace('\\', '/')


class BGMProcessor:
    """背景音乐处理器"""

    def __init__(self):
        self.config = self._load_config()

    def _load_config(self) -> dict:
        """加载BGM配置"""
        config = {
            'bgm_library_path': convert_path_for_runtime('D:/bgm_library'),  # 自动转换路径
            'default_volume': 0.20,  # 默认BGM音量20%
            'fade_in_duration': 1.5,  # 淡入时长
            'fade_out_duration': 2.5,  # 淡出时长
            'smart_duck_enabled': True,  # 智能闪避
            'duck_threshold': -20,  # 闪避阈值(dB)
            'duck_reduction': 0.3,  # 闪避时降低到30%
        }

        try:
            parser = configparser.ConfigParser()
            parser.read('config/config.ini')

            if parser.has_section('BGM'):
                library_path_config = parser.get('BGM', 'library_path', fallback='D:/bgm_library')
                # 自动转换路径格式（根据运行环境）
                config['bgm_library_path'] = convert_path_for_runtime(library_path_config)
                config['default_volume'] = parser.getfloat('BGM', 'default_volume', fallback=config['default_volume'])
                config['fade_in_duration'] = parser.getfloat('BGM', 'fade_in_duration', fallback=config['fade_in_duration'])
                config['fade_out_duration'] = parser.getfloat('BGM', 'fade_out_duration', fallback=config['fade_out_duration'])
                config['smart_duck_enabled'] = parser.getboolean('BGM', 'smart_duck_enabled', fallback=config['smart_duck_enabled'])

            logger.info(f"BGM配置已加载: library_path={config['bgm_library_path']}, 运行环境={'WSL' if is_running_in_wsl() else 'Windows'}")
        except Exception as e:
            logger.warning(f"加载BGM配置失败，使用默认配置: {e}")

        return config

    def get_bgm_library_files(self) -> List[dict]:
        """获取BGM库中的所有音乐文件"""
        bgm_files = []
        library_path = self.config['bgm_library_path']

        if not os.path.exists(library_path):
            logger.warning(f"BGM库路径不存在: {library_path}")
            return bgm_files

        audio_extensions = ['.mp3', '.wav', '.m4a', '.aac', '.flac', '.ogg']

        for root, dirs, files in os.walk(library_path):
            for file in files:
                ext = os.path.splitext(file)[1].lower()
                if ext in audio_extensions:
                    file_path = os.path.join(root, file)
                    # 获取相对路径作为分类
                    rel_path = os.path.relpath(root, library_path)
                    category = rel_path if rel_path != '.' else '默认'

                    bgm_files.append({
                        'name': os.path.splitext(file)[0],
                        'filename': file,
                        'path': file_path,
                        'category': category,
                        'size': os.path.getsize(file_path)
                    })

        return bgm_files

    def get_random_bgm(self, category: Optional[str] = None) -> Optional[str]:
        """随机选择一个BGM文件"""
        bgm_files = self.get_bgm_library_files()

        if not bgm_files:
            return None

        if category:
            bgm_files = [f for f in bgm_files if f['category'] == category]

        if not bgm_files:
            return None

        return random.choice(bgm_files)['path']

    def get_audio_duration(self, audio_path: str) -> float:
        """获取音频文件时长"""
        try:
            result = subprocess.run(
                ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration',
                 '-of', 'default=noprint_wrappers=1:nokey=1', audio_path],
                capture_output=True, text=True, timeout=10
            )
            return float(result.stdout.strip())
        except Exception as e:
            logger.error(f"获取音频时长失败: {e}")
            return 0

    def get_video_duration(self, video_path: str) -> float:
        """获取视频文件时长"""
        try:
            result = subprocess.run(
                ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration',
                 '-of', 'default=noprint_wrappers=1:nokey=1', video_path],
                capture_output=True, text=True, timeout=10
            )
            return float(result.stdout.strip())
        except Exception as e:
            logger.error(f"获取视频时长失败: {e}")
            return 0

    def add_background_music(
        self,
        video_path: str,
        output_path: str,
        bgm_path: Optional[str] = None,
        bgm_volume: float = 0.20,
        voice_volume: float = 1.0,
        fade_in: float = 1.5,
        fade_out: float = 2.5,
        smart_duck: bool = False
    ) -> Tuple[bool, str]:
        """
        为视频添加背景音乐

        Args:
            video_path: 输入视频路径
            output_path: 输出视频路径
            bgm_path: BGM文件路径，None则随机选择
            bgm_volume: BGM音量 (0-1)
            voice_volume: 原声音量 (0-1)
            fade_in: 淡入时长(秒)
            fade_out: 淡出时长(秒)
            smart_duck: 是否启用智能闪避

        Returns:
            (success, message)
        """
        try:
            # 验证输入文件
            if not os.path.exists(video_path):
                return False, f"视频文件不存在: {video_path}"

            # 如果未指定BGM，随机选择
            if not bgm_path:
                bgm_path = self.get_random_bgm()
                if not bgm_path:
                    return False, "BGM库中没有可用的音乐文件"
                logger.info(f"随机选择BGM: {bgm_path}")

            if not os.path.exists(bgm_path):
                return False, f"BGM文件不存在: {bgm_path}"

            # 获取视频时长
            video_duration = self.get_video_duration(video_path)
            if video_duration <= 0:
                return False, "无法获取视频时长"

            logger.info(f"视频时长: {video_duration:.2f}秒")
            logger.info(f"BGM音量: {bgm_volume*100:.0f}%, 原声音量: {voice_volume*100:.0f}%")

            # 确保输出目录存在
            os.makedirs(os.path.dirname(output_path), exist_ok=True)

            # 构建FFmpeg命令
            # 音频滤镜：循环BGM至视频时长，调整音量，添加淡入淡出
            bgm_duration = self.get_audio_duration(bgm_path)

            # 计算需要循环的次数
            if bgm_duration > 0:
                loop_count = int(video_duration / bgm_duration) + 1
            else:
                loop_count = 1

            # 构建复杂滤镜
            # [0:a] 是原视频的音频
            # [1:a] 是BGM音频

            # 淡入淡出滤镜
            fade_filter = ""
            if fade_in > 0:
                fade_filter += f"afade=t=in:st=0:d={fade_in},"
            if fade_out > 0:
                fade_out_start = max(0, video_duration - fade_out)
                fade_filter += f"afade=t=out:st={fade_out_start}:d={fade_out},"

            # 移除末尾逗号
            if fade_filter.endswith(','):
                fade_filter = fade_filter[:-1]

            # 完整的滤镜图
            # 1. 循环BGM并截取到视频时长
            # 2. 调整BGM音量并添加淡入淡出
            # 3. 调整原声音量
            # 4. 混合两个音轨
            filter_complex = (
                f"[1:a]aloop=loop={loop_count}:size=2e+09,atrim=0:{video_duration},"
                f"volume={bgm_volume}"
            )

            if fade_filter:
                filter_complex += f",{fade_filter}"

            filter_complex += "[bgm];"
            filter_complex += f"[0:a]volume={voice_volume}[voice];"
            filter_complex += "[voice][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]"

            # FFmpeg命令
            cmd = [
                'ffmpeg', '-y',
                '-i', video_path,
                '-i', bgm_path,
                '-filter_complex', filter_complex,
                '-map', '0:v',  # 使用原视频的视频流
                '-map', '[aout]',  # 使用混合后的音频
                '-c:v', 'copy',  # 视频流直接复制，不重新编码
                '-c:a', 'aac',  # 音频编码为AAC
                '-b:a', '192k',  # 音频码率
                '-shortest',
                output_path
            ]

            logger.info(f"执行FFmpeg命令添加BGM...")
            logger.info(f"命令: {' '.join(cmd)}")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300  # 5分钟超时
            )

            if result.returncode != 0:
                logger.error(f"FFmpeg错误: {result.stderr}")
                return False, f"FFmpeg处理失败: {result.stderr[:200]}"

            if not os.path.exists(output_path):
                return False, "输出文件未生成"

            # 验证输出文件
            output_size = os.path.getsize(output_path)
            if output_size < 1000:
                return False, "输出文件过小，可能处理失败"

            logger.info(f"✓ BGM添加成功: {output_path} ({output_size/1024/1024:.2f}MB)")
            return True, "BGM添加成功"

        except subprocess.TimeoutExpired:
            return False, "处理超时"
        except Exception as e:
            logger.error(f"添加BGM失败: {e}")
            import traceback
            traceback.print_exc()
            return False, str(e)

    def add_background_music_smart_duck(
        self,
        video_path: str,
        output_path: str,
        bgm_path: str,
        bgm_volume: float = 0.25,
        duck_volume: float = 0.10,
        threshold_db: float = -30
    ) -> Tuple[bool, str]:
        """
        智能闪避模式：当检测到人声时自动降低BGM音量

        使用FFmpeg的sidechaincompress滤镜实现
        """
        try:
            video_duration = self.get_video_duration(video_path)
            if video_duration <= 0:
                return False, "无法获取视频时长"

            bgm_duration = self.get_audio_duration(bgm_path)
            loop_count = int(video_duration / bgm_duration) + 1 if bgm_duration > 0 else 1

            # 使用sidechaincompress实现智能闪避
            # 当原声音量超过阈值时，压缩BGM音量
            filter_complex = (
                f"[1:a]aloop=loop={loop_count}:size=2e+09,atrim=0:{video_duration},"
                f"volume={bgm_volume}[bgm];"
                f"[0:a]asplit=2[voice][sc];"
                f"[bgm][sc]sidechaincompress=threshold={threshold_db}dB:ratio=4:attack=50:release=300[bgm_ducked];"
                f"[voice][bgm_ducked]amix=inputs=2:duration=first[aout]"
            )

            cmd = [
                'ffmpeg', '-y',
                '-i', video_path,
                '-i', bgm_path,
                '-filter_complex', filter_complex,
                '-map', '0:v',
                '-map', '[aout]',
                '-c:v', 'copy',
                '-c:a', 'aac',
                '-b:a', '192k',
                '-shortest',
                output_path
            ]

            logger.info(f"执行智能闪避BGM处理...")

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

            if result.returncode != 0:
                logger.error(f"智能闪避处理失败: {result.stderr}")
                return False, f"处理失败: {result.stderr[:200]}"

            if os.path.exists(output_path):
                logger.info(f"✓ 智能闪避BGM添加成功: {output_path}")
                return True, "智能闪避BGM添加成功"
            else:
                return False, "输出文件未生成"

        except Exception as e:
            logger.error(f"智能闪避处理失败: {e}")
            return False, str(e)


# 全局单例
_bgm_processor = None

def get_bgm_processor() -> BGMProcessor:
    """获取BGM处理器单例"""
    global _bgm_processor
    if _bgm_processor is None:
        _bgm_processor = BGMProcessor()
    return _bgm_processor


def add_bgm_to_video(
    video_path: str,
    output_path: str,
    bgm_path: Optional[str] = None,
    bgm_volume: float = 0.20,
    smart_duck: bool = False
) -> Tuple[bool, str]:
    """
    便捷函数：为视频添加背景音乐

    Args:
        video_path: 输入视频路径
        output_path: 输出视频路径
        bgm_path: BGM文件路径，None则随机选择
        bgm_volume: BGM音量 (0-1)
        smart_duck: 是否启用智能闪避

    Returns:
        (success, message)
    """
    processor = get_bgm_processor()

    if smart_duck and bgm_path:
        return processor.add_background_music_smart_duck(
            video_path=video_path,
            output_path=output_path,
            bgm_path=bgm_path,
            bgm_volume=bgm_volume
        )
    else:
        return processor.add_background_music(
            video_path=video_path,
            output_path=output_path,
            bgm_path=bgm_path,
            bgm_volume=bgm_volume,
            smart_duck=smart_duck
        )
