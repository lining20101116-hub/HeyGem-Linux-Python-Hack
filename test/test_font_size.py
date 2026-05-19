import os
import numpy as np
from moviepy.editor import VideoClip, ColorClip, TextClip, CompositeVideoClip, AudioClip
from moviepy.config import change_settings
import tempfile
from typing import List, Dict, Optional, Tuple, Union
import re

# 设置 ImageMagick 路径（如果需要）
# change_settings({"IMAGEMAGICK_BINARY": r"C:\Program Files\ImageMagick\convert.exe"})

class SubtitleTestVideoGenerator:
    """专用于测试字幕渲染效果的视频生成器（固定30秒竖屏）"""

    def __init__(self,
                 output_path: str,
                 subtitle_path: Optional[str] = None,
                 font_path: str = "font/wqy-zenhei.ttc",
                 font_size: int = 68,
                 font_color: str = "white",
                 stroke_color: str = "black",
                 stroke_width: float = 1.5,
                 bg_color: Tuple[int, int, int] = (0, 0, 0),
                 resolution: Tuple[int, int] = (1080, 1920),  # 竖屏
                 duration: float = 30.0,
                 test_texts: Optional[List[str]] = None,
                 log_level: str = "INFO"):
        """
        初始化字幕测试视频生成器
        
        :param output_path: 输出视频路径
        :param subtitle_path: SRT 字幕文件路径（可选）
        :param font_path: 字体路径
        :param font_size: 字体大小
        :param font_color: 字体颜色
        :param stroke_color: 描边颜色
        :param stroke_width: 描边宽度
        :param bg_color: 背景颜色 (RGB)
        :param resolution: 视频分辨率 (宽, 高)
        :param duration: 视频时长（秒）
        :param test_texts: 自定义测试文本列表（用于无字幕文件时）
        """
        self.output_path = output_path
        self.subtitle_path = subtitle_path
        self.font_path = font_path
        self.font_size = font_size
        self.font_color = font_color
        self.stroke_color = stroke_color
        self.stroke_width = stroke_width
        self.bg_color = bg_color
        self.resolution = resolution
        self.duration = duration
        self.test_texts = test_texts or [
            "这是一个简短的测试字幕",
            "这是一段非常非常非常非常非常非常非常非常非常非常长的字幕文本，用来测试自动缩放功能",
            "Special chars: @#$%^&*()_+{}[]|\\:;\"'<>,.?/",
            "混合中英文 Mixed Chinese and English Test 字幕效果",
            "🔥高亮？不需要——这次只测试基本显示🔥",
            "最后五秒测试"
        ]

        # 日志
        

        # 内部状态
        self.subtitles = []

    def _validate_paths(self):
        """验证必要资源路径"""
        if not os.path.exists(self.font_path):
            raise FileNotFoundError(f"字体文件不存在: {self.font_path}")
        if self.subtitle_path and not os.path.exists(self.subtitle_path):
            print(f"字幕文件不存在，将使用内置测试文本: {self.subtitle_path}")

    @staticmethod
    def convert_time(time_str: str) -> float:
        """转换时间格式 HH:MM:SS,mmm -> 秒"""
        try:
            parts = time_str.replace(',', ':').split(':')
            h, m, s, ms = map(int, parts)
            return h * 3600 + m * 60 + s + ms / 1000.0
        except Exception as e:
            raise ValueError(f"时间解析失败: {time_str}") from e

    def parse_srt(self) -> List[Dict]:
        """解析SRT字幕文件"""
        if not self.subtitle_path or not os.path.exists(self.subtitle_path):
           print("未提供有效字幕文件，使用内置测试文本")
           return self._generate_test_subtitles()

        subtitles = []
        try:
            print(f"解析字幕文件: {self.subtitle_path}")
            with open(self.subtitle_path, 'r', encoding='utf-8-sig') as f:
                content = f.read()

            pattern = r'(\d+)\s*\n(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})\s*\n(.*?)(?=\n\n|\Z)'
            matches = re.findall(pattern, content, re.DOTALL)

            for match in matches:
                _, start_str, end_str, text = match
                start = self.convert_time(start_str)
                end = self.convert_time(end_str)
                text = text.strip().replace('\n', ' ')
                if start < self.duration:
                    subtitles.append({'start': start, 'end': end, 'text': text})

            print(f"从SRT加载 {len(subtitles)} 条字幕")
            return subtitles
        except Exception as e:
            print(f"解析SRT失败，使用默认测试文本: {e}")
            return self._generate_test_subtitles()

    def _generate_test_subtitles(self) -> List[Dict]:
        """根据 test_texts 生成均匀分布的测试字幕"""
        n = len(self.test_texts)
        interval = self.duration / n
        subtitles = []
        for i, text in enumerate(self.test_texts):
            start = i * interval
            end = min(start + 4.0, (i + 1) * interval, self.duration)
            subtitles.append({'start': start, 'end': end, 'text': text})
        print(f"生成 {len(subtitles)} 条测试字幕")
        return subtitles

    def create_subtitle_clips(self) -> List[VideoClip]:
        """创建字幕剪辑，支持超宽自动缩放"""
        subtitle_clips = []
        w, h = self.resolution
        max_width = int(w * 0.95)

        for sub in self.subtitles:
            text = sub['text'].strip()
            if not text:
                continue

            try:
                # 创建文本 Clip（不换行）
                clip = TextClip(
                    text,
                    font=self.font_path,
                    fontsize=self.font_size,
                    color=self.font_color,
                    stroke_color=self.stroke_color,
                    stroke_width=self.stroke_width,
                    method='caption',  # 使用PIL渲染
                    size=(max_width, None),  # 宽度限制
                    align='center'
                )

                # 如果超出宽度，则缩放
                if clip.w > max_width:
                    scale = max_width / clip.w
                    clip = clip.resize(scale)
                    self.logger.debug(f"缩放字幕: '{text[:20]}...' {clip.w}→{int(clip.w * scale)}")

                # 居中底部显示
                clip = clip.set_position(('center', 0.85), relative=True)
                clip = clip.set_start(sub['start']).set_duration(sub['end'] - sub['start'])

                subtitle_clips.append(clip)

            except Exception as e:
                print(f"创建字幕失败: '{text}' | {e}")

        return subtitle_clips

    def generate(self):
        """生成30秒测试视频"""
        print("=" * 60)
        print("开始生成字幕测试视频 (30秒竖屏)")
        print(f"分辨率: {self.resolution[0]}x{self.resolution[1]}")
        print(f"字体: {self.font_path}, 大小: {self.font_size}")
        print(f"输出路径: {self.output_path}")

        try:
            # 验证资源
            self._validate_paths()

            # 解析字幕
            self.subtitles = self.parse_srt()

            # 创建背景：纯色
            bg_clip = ColorClip(size=self.resolution, color=self.bg_color, duration=self.duration)

            # 创建字幕
            subtitle_clips = self.create_subtitle_clips()

            # 合成视频
            video = CompositeVideoClip([bg_clip] + subtitle_clips)

            # 生成静音音频（避免 write_videofile 报错）
            silent_audio = AudioClip(lambda t: [0], duration=self.duration, fps=44100)
            video = video.set_audio(silent_audio)

            # 写入文件
            print("开始写入视频文件...")
            video.write_videofile(
                self.output_path,
                fps=24,
                codec='libx264',
                audio_codec='aac',
                threads=4,
                preset='ultrafast',
                bitrate='3000k',
                logger=None
            )

            print(f"✅ 字幕测试视频生成成功: {self.output_path}")
            print(f"📊 视频时长: {self.duration}s, 分辨率: {self.resolution}")
            print(f"📝 字幕条数: {len(self.subtitles)}")

        except Exception as e:
            print(f"生成测试视频失败: {e}", exc_info=True)
            raise
        finally:
            print("清理资源...")
            try:
                video.close()
            except:
                pass
            print("=" * 60)
def generate_subtitle_test_video(
    output_path: str,
    subtitle_path: Optional[str] = None,
    font_path: str = "font/wqy-zenhei.ttc",
    font_size: int = 102,
    test_texts: Optional[List[str]] = None,
    resolution: Tuple[int, int] = (1920,1080 ),
    duration: float = 30.0
):
    """
    快速生成字幕测试视频
    
    示例：
    generate_subtitle_test_video("test_subtitles.mp4", subtitle_path="demo.srt")
    """
    generator = SubtitleTestVideoGenerator(
        output_path=output_path,
        subtitle_path=subtitle_path,
        font_path=font_path,
        font_size=font_size,
        test_texts=test_texts,
        resolution=resolution,
        duration=duration
    )
    generator.generate()
if __name__ == "__main__":

    generate_subtitle_test_video(
        output_path="output/test_subtitles.mp4",
        subtitle_path="/mnt/d/HeyGem-Linux-Python-Hack/result/8ccec947-5009-4416-86f6-12f5d3c5152b.srt",
        font_path="font/wqy-zenhei.ttc",
        font_size=102
    )
