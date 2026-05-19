"""
本地网感效果库 - 作为开拍API的本地替代方案

功能:
1. 文字标题效果（霓虹、发光、阴影、渐变）
2. 滤镜效果（复古、胶片、冷暖调）
3. 边框装饰（动态边框、贴纸、表情）
4. 转场效果（淡入淡出、滑动）

使用 FFmpeg + PIL 实现，无需第三方API
"""

import os
import subprocess
import json
import logging
import random
from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


@dataclass
class WangganEffect:
    """网感效果配置"""
    effect_id: str
    name: str
    category: str  # title, filter, decoration, transition
    description: str
    config: Dict[str, Any] = field(default_factory=dict)
    preview_image: Optional[str] = None


# ============ 预设效果库 ============

PRESET_EFFECTS = {
    # 标题效果
    "title_neon_pink": WangganEffect(
        effect_id="title_neon_pink",
        name="霓虹粉紫",
        category="title",
        description="粉紫色霓虹发光文字效果",
        config={
            "font_size": 80,
            "text_color": "#FF69B4",
            "glow_color": "#FF00FF",
            "glow_radius": 15,
            "position": "center"
        }
    ),
    "title_neon_cyan": WangganEffect(
        effect_id="title_neon_cyan",
        name="霓虹青蓝",
        category="title",
        description="青蓝色霓虹发光文字效果",
        config={
            "font_size": 80,
            "text_color": "#00FFFF",
            "glow_color": "#00CED1",
            "glow_radius": 15,
            "position": "center"
        }
    ),
    "title_shadow_3d": WangganEffect(
        effect_id="title_shadow_3d",
        name="3D立体阴影",
        category="title",
        description="多层阴影营造3D立体感",
        config={
            "font_size": 85,
            "text_color": "#FFFFFF",
            "shadow_color": "#000000",
            "shadow_layers": 5,
            "shadow_offset": 4,
            "position": "center"
        }
    ),
    "title_gradient_warm": WangganEffect(
        effect_id="title_gradient_warm",
        name="暖色渐变",
        category="title",
        description="红橙黄暖色渐变文字",
        config={
            "font_size": 75,
            "gradient_colors": ["#FF6B6B", "#FF9F43", "#FECA57"],
            "gradient_direction": "horizontal",
            "stroke_width": 3,
            "stroke_color": "#FFFFFF",
            "position": "center"
        }
    ),
    "title_gradient_cool": WangganEffect(
        effect_id="title_gradient_cool",
        name="冷色渐变",
        category="title",
        description="蓝紫冷色渐变文字",
        config={
            "font_size": 75,
            "gradient_colors": ["#667EEA", "#764BA2", "#F093FB"],
            "gradient_direction": "horizontal",
            "stroke_width": 3,
            "stroke_color": "#FFFFFF",
            "position": "center"
        }
    ),
    "title_douyin_hot": WangganEffect(
        effect_id="title_douyin_hot",
        name="抖音爆款红",
        category="title",
        description="红色大字配黄色描边",
        config={
            "font_size": 90,
            "text_color": "#FF2442",
            "stroke_width": 5,
            "stroke_color": "#FFEB3B",
            "shadow_color": "#000000",
            "shadow_offset": 5,
            "position": "center"
        }
    ),

    # 滤镜效果
    "filter_vintage": WangganEffect(
        effect_id="filter_vintage",
        name="复古胶片",
        category="filter",
        description="复古胶片风格滤镜",
        config={
            "saturation": 0.8,
            "contrast": 1.1,
            "brightness": 1.05,
            "vignette": True,
            "grain": 0.1
        }
    ),
    "filter_warm": WangganEffect(
        effect_id="filter_warm",
        name="暖调滤镜",
        category="filter",
        description="温暖阳光感滤镜",
        config={
            "temperature": 20,
            "saturation": 1.1,
            "brightness": 1.1
        }
    ),
    "filter_cool": WangganEffect(
        effect_id="filter_cool",
        name="冷调滤镜",
        category="filter",
        description="清冷高级感滤镜",
        config={
            "temperature": -15,
            "saturation": 0.9,
            "contrast": 1.15
        }
    ),
    "filter_dramatic": WangganEffect(
        effect_id="filter_dramatic",
        name="戏剧效果",
        category="filter",
        description="高对比度戏剧效果",
        config={
            "contrast": 1.4,
            "saturation": 1.2,
            "brightness": 0.95,
            "vignette": True
        }
    ),

    # 装饰效果
    "decoration_sparkle": WangganEffect(
        effect_id="decoration_sparkle",
        name="闪耀光点",
        category="decoration",
        description="随机闪耀光点效果",
        config={
            "sparkle_count": 20,
            "sparkle_size": 10,
            "sparkle_color": "#FFFFFF",
            "animation": "twinkle"
        }
    ),
    "decoration_border_glow": WangganEffect(
        effect_id="decoration_border_glow",
        name="发光边框",
        category="decoration",
        description="边缘发光边框效果",
        config={
            "border_width": 5,
            "glow_color": "#FF69B4",
            "glow_radius": 20
        }
    ),

    # 转场效果
    "transition_fade": WangganEffect(
        effect_id="transition_fade",
        name="淡入淡出",
        category="transition",
        description="经典淡入淡出转场",
        config={
            "duration": 0.5,
            "type": "fade"
        }
    ),
    "transition_slide": WangganEffect(
        effect_id="transition_slide",
        name="滑动转场",
        category="transition",
        description="从右向左滑动转场",
        config={
            "duration": 0.5,
            "type": "slide",
            "direction": "left"
        }
    )
}


class LocalWangganRenderer:
    """本地网感效果渲染器"""

    # 默认字体路径
    DEFAULT_FONT_PATHS = [
        "font/cover/heiti/SourceHanSansSC-Regular.otf",
        "font/cover/heiti/AlibabaPuHuiTi-Regular.ttf",
        "font/simhei.ttf",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
    ]

    TEMP_DIR = "temp/wanggan_local"

    def __init__(self, ffmpeg_path: str = "ffmpeg"):
        self.ffmpeg_path = ffmpeg_path
        os.makedirs(self.TEMP_DIR, exist_ok=True)
        self._font_cache = {}

    def _get_font(self, size: int) -> ImageFont.FreeTypeFont:
        """获取字体，带缓存"""
        cache_key = size
        if cache_key not in self._font_cache:
            for font_path in self.DEFAULT_FONT_PATHS:
                if os.path.exists(font_path):
                    try:
                        self._font_cache[cache_key] = ImageFont.truetype(font_path, size)
                        break
                    except Exception:
                        continue
            if cache_key not in self._font_cache:
                self._font_cache[cache_key] = ImageFont.load_default()
        return self._font_cache[cache_key]

    def _hex_to_rgb(self, hex_color: str) -> Tuple[int, int, int]:
        """十六进制颜色转RGB"""
        hex_color = hex_color.lstrip('#')
        return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))

    def _hex_to_rgba(self, hex_color: str, alpha: int = 255) -> Tuple[int, int, int, int]:
        """十六进制颜色转RGBA"""
        rgb = self._hex_to_rgb(hex_color)
        return (*rgb, alpha)

    def render_title_effect(self, image: Image.Image, text: str,
                            effect: WangganEffect) -> Image.Image:
        """
        渲染标题效果

        Args:
            image: 原始图片
            text: 标题文字
            effect: 效果配置

        Returns:
            处理后的图片
        """
        config = effect.config
        width, height = image.size

        # 创建透明叠加层
        overlay = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        # 获取字体
        font_size = config.get('font_size', 80)
        font = self._get_font(font_size)

        # 计算文字位置
        bbox = draw.textbbox((0, 0), text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]

        position = config.get('position', 'center')
        if position == 'center':
            x = (width - text_width) // 2
            y = (height - text_height) // 2
        elif position == 'top':
            x = (width - text_width) // 2
            y = height // 6
        elif position == 'bottom':
            x = (width - text_width) // 2
            y = height - height // 4 - text_height
        else:
            x = (width - text_width) // 2
            y = (height - text_height) // 2

        # 根据效果类型渲染
        effect_id = effect.effect_id

        if 'neon' in effect_id:
            # 霓虹效果
            glow_color = self._hex_to_rgba(config.get('glow_color', '#FF00FF'), 100)
            text_color = self._hex_to_rgba(config.get('text_color', '#FFFFFF'))
            glow_radius = config.get('glow_radius', 15)

            # 多层发光
            for i in range(glow_radius, 0, -3):
                alpha = int(100 * (1 - i / glow_radius))
                glow = self._hex_to_rgba(config.get('glow_color', '#FF00FF'), alpha)
                for ox in range(-i, i+1, 2):
                    for oy in range(-i, i+1, 2):
                        draw.text((x + ox, y + oy), text, font=font, fill=glow)

            # 核心文字
            draw.text((x, y), text, font=font, fill=text_color)

        elif 'shadow_3d' in effect_id:
            # 3D阴影效果
            shadow_color = self._hex_to_rgba(config.get('shadow_color', '#000000'))
            text_color = self._hex_to_rgba(config.get('text_color', '#FFFFFF'))
            layers = config.get('shadow_layers', 5)
            offset = config.get('shadow_offset', 4)

            # 绘制多层阴影
            for i in range(layers, 0, -1):
                alpha = int(200 * (1 - i / (layers + 1)))
                shadow = self._hex_to_rgba(config.get('shadow_color', '#000000'), alpha)
                draw.text((x + i * offset, y + i * offset), text, font=font, fill=shadow)

            # 核心文字
            draw.text((x, y), text, font=font, fill=text_color)

        elif 'gradient' in effect_id:
            # 渐变效果 (简化实现：使用描边)
            stroke_width = config.get('stroke_width', 3)
            stroke_color = self._hex_to_rgba(config.get('stroke_color', '#FFFFFF'))
            colors = config.get('gradient_colors', ['#FF6B6B', '#FECA57'])
            main_color = self._hex_to_rgba(colors[0])

            # 描边
            for ox in range(-stroke_width, stroke_width+1):
                for oy in range(-stroke_width, stroke_width+1):
                    if ox != 0 or oy != 0:
                        draw.text((x + ox, y + oy), text, font=font, fill=stroke_color)

            # 主文字
            draw.text((x, y), text, font=font, fill=main_color)

        elif 'douyin' in effect_id:
            # 抖音爆款效果
            stroke_width = config.get('stroke_width', 5)
            stroke_color = self._hex_to_rgba(config.get('stroke_color', '#FFEB3B'))
            text_color = self._hex_to_rgba(config.get('text_color', '#FF2442'))
            shadow_offset = config.get('shadow_offset', 5)
            shadow_color = self._hex_to_rgba(config.get('shadow_color', '#000000'), 150)

            # 阴影
            draw.text((x + shadow_offset, y + shadow_offset), text, font=font, fill=shadow_color)

            # 描边
            for ox in range(-stroke_width, stroke_width+1):
                for oy in range(-stroke_width, stroke_width+1):
                    if ox != 0 or oy != 0:
                        draw.text((x + ox, y + oy), text, font=font, fill=stroke_color)

            # 主文字
            draw.text((x, y), text, font=font, fill=text_color)

        else:
            # 默认效果
            text_color = self._hex_to_rgba(config.get('text_color', '#FFFFFF'))
            draw.text((x, y), text, font=font, fill=text_color)

        # 合成
        result = image.convert('RGBA')
        result = Image.alpha_composite(result, overlay)
        return result.convert('RGB')

    def apply_filter_effect(self, image: Image.Image,
                            effect: WangganEffect) -> Image.Image:
        """
        应用滤镜效果

        Args:
            image: 原始图片
            effect: 效果配置

        Returns:
            处理后的图片
        """
        config = effect.config
        result = image.copy()

        # 亮度
        brightness = config.get('brightness', 1.0)
        if brightness != 1.0:
            enhancer = ImageEnhance.Brightness(result)
            result = enhancer.enhance(brightness)

        # 对比度
        contrast = config.get('contrast', 1.0)
        if contrast != 1.0:
            enhancer = ImageEnhance.Contrast(result)
            result = enhancer.enhance(contrast)

        # 饱和度
        saturation = config.get('saturation', 1.0)
        if saturation != 1.0:
            enhancer = ImageEnhance.Color(result)
            result = enhancer.enhance(saturation)

        # 色温（简化实现）
        temperature = config.get('temperature', 0)
        if temperature != 0:
            result = self._adjust_temperature(result, temperature)

        # 暗角
        if config.get('vignette', False):
            result = self._apply_vignette(result)

        return result

    def _adjust_temperature(self, image: Image.Image, temp: int) -> Image.Image:
        """调整色温"""
        r, g, b = image.split()[:3]

        if temp > 0:  # 暖色
            r = r.point(lambda x: min(255, x + temp))
            b = b.point(lambda x: max(0, x - temp // 2))
        else:  # 冷色
            b = b.point(lambda x: min(255, x - temp))
            r = r.point(lambda x: max(0, x + temp // 2))

        if image.mode == 'RGBA':
            return Image.merge('RGBA', (r, g, b, image.split()[3]))
        return Image.merge('RGB', (r, g, b))

    def _apply_vignette(self, image: Image.Image, strength: float = 0.4) -> Image.Image:
        """应用暗角效果"""
        width, height = image.size

        # 创建径向渐变遮罩
        mask = Image.new('L', (width, height), 255)
        draw = ImageDraw.Draw(mask)

        center_x, center_y = width // 2, height // 2
        max_radius = ((center_x ** 2) + (center_y ** 2)) ** 0.5

        for y in range(height):
            for x in range(width):
                distance = ((x - center_x) ** 2 + (y - center_y) ** 2) ** 0.5
                ratio = distance / max_radius
                if ratio > 0.5:
                    darkness = int(255 * (1 - strength * (ratio - 0.5) * 2))
                    mask.putpixel((x, y), max(0, darkness))

        # 应用遮罩
        result = image.copy()
        black = Image.new('RGB', (width, height), (0, 0, 0))
        result = Image.composite(result, black, mask)

        return result

    def _run_ffmpeg(self, args: List[str], timeout: int) -> subprocess.CompletedProcess:
        """Run ffmpeg/ffprobe and raise on non-zero exit."""
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        if result.returncode != 0:
            stderr = (result.stderr or "").strip()
            raise Exception(stderr or "FFmpeg command failed")
        return result

    def _video_has_audio(self, video_path: str) -> bool:
        """Return True when the input file contains an audio stream."""
        result = subprocess.run([
            'ffprobe',
            '-v', 'error',
            '-select_streams', 'a',
            '-show_entries', 'stream=index',
            '-of', 'csv=p=0',
            video_path
        ], capture_output=True, text=True, timeout=30)
        return bool((result.stdout or "").strip())

    def render_video_with_effects(self, video_path: str, output_path: str,
                                   title_text: str = None,
                                   effects: List[WangganEffect] = None) -> Tuple[bool, str]:
        """
        为视频添加网感效果

        Args:
            video_path: 输入视频路径
            output_path: 输出视频路径
            title_text: 标题文字
            effects: 效果列表

        Returns:
            (success, message)
        """
        try:
            if not effects:
                # 默认使用一个随机效果
                effects = [random.choice(list(PRESET_EFFECTS.values()))]

            logger.info(f"本地网感效果渲染: {video_path}")
            logger.info(f"  使用效果: {[e.name for e in effects]}")

            # 分离效果类型
            title_effects = [e for e in effects if e.category == 'title']
            filter_effects = [e for e in effects if e.category == 'filter']

            # 构建 FFmpeg 滤镜
            filters = []

            # 滤镜效果 (通过 FFmpeg eq 滤镜实现)
            for effect in filter_effects:
                config = effect.config
                brightness = config.get('brightness', 1.0)
                contrast = config.get('contrast', 1.0)
                saturation = config.get('saturation', 1.0)

                # 转换为 FFmpeg eq 滤镜参数
                # FFmpeg eq: brightness范围-1到1，contrast范围0-2
                ffmpeg_brightness = brightness - 1
                ffmpeg_contrast = contrast

                filters.append(f"eq=brightness={ffmpeg_brightness:.2f}:contrast={ffmpeg_contrast:.2f}:saturation={saturation:.2f}")

            # 如果有标题效果，需要用帧处理方式
            # 这里简化实现：只在视频开头添加标题帧
            if title_effects and title_text:
                # 提取第一帧
                first_frame_path = os.path.join(self.TEMP_DIR, "first_frame.png")
                self._run_ffmpeg([
                    self.ffmpeg_path, '-y',
                    '-i', video_path,
                    '-vframes', '1',
                    '-q:v', '2',
                    first_frame_path
                ], timeout=30)

                if os.path.exists(first_frame_path):
                    # 处理帧
                    frame = Image.open(first_frame_path)
                    for effect in title_effects:
                        frame = self.render_title_effect(frame, title_text, effect)
                    for effect in filter_effects:
                        frame = self.apply_filter_effect(frame, effect)

                    # 保存处理后的帧
                    processed_frame_path = os.path.join(self.TEMP_DIR, "processed_frame.png")
                    frame.save(processed_frame_path, 'PNG')

                    # 创建1秒的标题视频
                    title_video_path = os.path.join(self.TEMP_DIR, "title_clip.mp4")
                    self._run_ffmpeg([
                        self.ffmpeg_path, '-y',
                        '-loop', '1',
                        '-i', processed_frame_path,
                        '-f', 'lavfi',
                        '-i', 'anullsrc=channel_layout=stereo:sample_rate=44100',
                        '-c:v', 'libx264',
                        '-c:a', 'aac',
                        '-t', '2',
                        '-shortest',
                        '-pix_fmt', 'yuv420p',
                        '-r', '30',
                        title_video_path
                    ], timeout=60)

                    # 如果有滤镜，先应用滤镜再合并
                    source_video_path = video_path
                    if filters:
                        filtered_path = os.path.join(self.TEMP_DIR, "filtered.mp4")
                        filter_chain = ','.join(filters)
                        self._run_ffmpeg([
                            self.ffmpeg_path, '-y',
                            '-i', video_path,
                            '-vf', filter_chain,
                            '-c:v', 'libx264',
                            '-c:a', 'aac',
                            filtered_path
                        ], timeout=300)
                        source_video_path = filtered_path

                    source_has_audio = self._video_has_audio(source_video_path)
                    concat_command = [
                        self.ffmpeg_path, '-y',
                        '-i', title_video_path,
                        '-i', source_video_path
                    ]
                    if source_has_audio:
                        concat_command.extend([
                            '-filter_complex',
                            '[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[outv][outa]',
                            '-map', '[outv]',
                            '-map', '[outa]',
                            '-c:v', 'libx264',
                            '-c:a', 'aac'
                        ])
                    else:
                        concat_command.extend([
                            '-filter_complex',
                            '[0:v][1:v]concat=n=2:v=1:a=0[outv]',
                            '-map', '[outv]',
                            '-c:v', 'libx264'
                        ])
                    concat_command.append(output_path)
                    self._run_ffmpeg(concat_command, timeout=300)

                    logger.info(f"本地网感效果渲染成功: {output_path}")
                    return True, "本地网感效果渲染成功"
                raise Exception("Failed to extract title frame for local render")

            else:
                # 只有滤镜效果
                if filters:
                    filter_chain = ','.join(filters)
                    self._run_ffmpeg([
                        self.ffmpeg_path, '-y',
                        '-i', video_path,
                        '-vf', filter_chain,
                        '-c:v', 'libx264',
                        '-c:a', 'aac',
                        output_path
                    ], timeout=300)

                    logger.info(f"本地滤镜效果渲染成功: {output_path}")
                    return True, "本地滤镜效果渲染成功"
                else:
                    # 没有效果，直接复制
                    import shutil
                    shutil.copy(video_path, output_path)
                    return True, "无效果应用，复制原视频"

        except subprocess.TimeoutExpired:
            logger.error(f"本地网感效果渲染超时: {video_path}")
            return False, "渲染超时"
        except Exception as e:
            logger.error(f"本地网感效果渲染失败: {e}")
            return False, str(e)

    def get_random_effects(self, include_title: bool = True,
                           include_filter: bool = True) -> List[WangganEffect]:
        """获取随机效果组合"""
        effects = []

        if include_title:
            title_effects = [e for e in PRESET_EFFECTS.values() if e.category == 'title']
            if title_effects:
                effects.append(random.choice(title_effects))

        if include_filter:
            filter_effects = [e for e in PRESET_EFFECTS.values() if e.category == 'filter']
            if filter_effects:
                effects.append(random.choice(filter_effects))

        return effects

    def cleanup_temp_files(self):
        """清理临时文件"""
        try:
            import shutil
            if os.path.exists(self.TEMP_DIR):
                for f in os.listdir(self.TEMP_DIR):
                    fp = os.path.join(self.TEMP_DIR, f)
                    if os.path.isfile(fp):
                        os.remove(fp)
        except Exception as e:
            logger.warning(f"清理临时文件失败: {e}")


# 全局实例
_renderer = None


def get_local_renderer() -> LocalWangganRenderer:
    """获取本地渲染器单例"""
    global _renderer
    if _renderer is None:
        _renderer = LocalWangganRenderer()
    return _renderer


def render_local_wanggan(video_path: str, output_path: str,
                          title_text: str = None,
                          effect_ids: List[str] = None) -> Tuple[bool, str]:
    """
    本地网感效果渲染便捷函数

    Args:
        video_path: 输入视频路径
        output_path: 输出视频路径
        title_text: 标题文字
        effect_ids: 效果ID列表（可选，默认随机）

    Returns:
        (success, message)
    """
    renderer = get_local_renderer()

    if effect_ids:
        effects = [PRESET_EFFECTS[eid] for eid in effect_ids if eid in PRESET_EFFECTS]
    else:
        effects = renderer.get_random_effects()

    return renderer.render_video_with_effects(video_path, output_path, title_text, effects)


def get_available_effects() -> Dict[str, WangganEffect]:
    """获取所有可用效果"""
    return PRESET_EFFECTS.copy()


if __name__ == '__main__':
    # 测试代码
    import sys

    logging.basicConfig(level=logging.INFO)

    print("可用的本地网感效果:")
    for effect_id, effect in PRESET_EFFECTS.items():
        print(f"  [{effect.category}] {effect_id}: {effect.name} - {effect.description}")

    if len(sys.argv) > 1:
        test_video = sys.argv[1]
        output = sys.argv[2] if len(sys.argv) > 2 else "output_wanggan.mp4"
        title = sys.argv[3] if len(sys.argv) > 3 else "测试标题"

        print(f"\n处理视频: {test_video}")
        success, msg = render_local_wanggan(test_video, output, title)
        print(f"结果: {success}, {msg}")
