"""
封面装饰元素模块

提供装饰元素、气泡框、背景滤镜和贴纸功能。
"""

import os
import json
import math
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance, ImageFont
from enum import Enum


# ==================== 装饰元素类型 ====================

class DecorationType(Enum):
    """装饰元素类型"""
    EMOJI = "emoji"           # 表情符号
    ICON = "icon"             # 图标
    SHAPE = "shape"           # 形状
    STICKER = "sticker"       # 贴纸
    BUBBLE = "bubble"         # 气泡框


class BubbleStyle(Enum):
    """气泡框样式"""
    ROUND = "round"           # 圆角矩形
    CLOUD = "cloud"           # 云朵形
    EXPLOSION = "explosion"   # 爆炸形
    THOUGHT = "thought"       # 思考泡泡
    RECTANGLE = "rectangle"   # 直角矩形
    ARROW_LEFT = "arrow_left"  # 左箭头
    ARROW_RIGHT = "arrow_right"  # 右箭头


class BackgroundFilterType(Enum):
    """背景滤镜类型"""
    BLUR = "blur"                 # 模糊
    GAUSSIAN_BLUR = "gaussian_blur"  # 高斯模糊
    COLOR_OVERLAY = "color_overlay"   # 颜色叠加
    GRADIENT_OVERLAY = "gradient_overlay"  # 渐变叠加
    VIGNETTE = "vignette"         # 暗角
    BRIGHTNESS = "brightness"     # 亮度
    CONTRAST = "contrast"         # 对比度
    SATURATION = "saturation"     # 饱和度
    GRAYSCALE = "grayscale"       # 灰度
    SEPIA = "sepia"               # 怀旧
    WARM = "warm"                 # 暖色
    COOL = "cool"                 # 冷色
    VINTAGE = "vintage"           # 复古


# ==================== 数据类 ====================

@dataclass
class DecorationElement:
    """装饰元素配置"""
    type: DecorationType
    content: str                  # emoji字符、图标名称或贴纸路径
    position: Tuple[int, int]     # 位置 (x, y)
    size: int = 64                # 尺寸
    rotation: float = 0           # 旋转角度
    opacity: float = 1.0          # 透明度


@dataclass
class BubbleConfig:
    """气泡框配置"""
    style: BubbleStyle = BubbleStyle.ROUND
    background_color: Tuple[int, int, int, int] = (255, 255, 255, 230)
    border_color: Tuple[int, int, int] = (0, 0, 0)
    border_width: int = 3
    corner_radius: int = 20
    padding: int = 20
    tail_position: str = "bottom"  # top, bottom, left, right
    tail_size: int = 20
    shadow_enabled: bool = True
    shadow_offset: Tuple[int, int] = (5, 5)
    shadow_blur: int = 10
    shadow_color: Tuple[int, int, int, int] = (0, 0, 0, 100)


@dataclass
class BackgroundFilterConfig:
    """背景滤镜配置"""
    filter_type: BackgroundFilterType
    intensity: float = 0.5        # 强度 0-1
    color: Optional[Tuple[int, int, int]] = None  # 用于颜色相关滤镜
    gradient_colors: Optional[List[Tuple[int, int, int]]] = None  # 渐变色
    gradient_direction: str = "vertical"  # vertical, horizontal, diagonal


# ==================== 预设装饰元素 ====================

PRESET_EMOJIS = {
    "hot": ["🔥", "💥", "⚡", "💯", "🚀"],
    "like": ["👍", "❤️", "💖", "💕", "😍"],
    "alert": ["⚠️", "🚨", "📢", "💡", "❗"],
    "money": ["💰", "💵", "💎", "🏆", "⭐"],
    "emotion": ["😊", "😎", "🤩", "😱", "🥳"],
    "food": ["🍔", "🍕", "🍜", "🍰", "☕"],
    "nature": ["🌸", "🌈", "☀️", "🌙", "⭐"],
    "gesture": ["👆", "👇", "👈", "👉", "✌️"],
    "misc": ["✨", "💫", "🎉", "🎊", "🔔"]
}

PRESET_SHAPES = {
    "circle": {"type": "ellipse", "fill": True},
    "ring": {"type": "ellipse", "fill": False, "width": 5},
    "rectangle": {"type": "rectangle", "fill": True},
    "frame": {"type": "rectangle", "fill": False, "width": 5},
    "star": {"type": "polygon", "points": 5, "fill": True},
    "triangle": {"type": "polygon", "points": 3, "fill": True},
    "diamond": {"type": "polygon", "points": 4, "fill": True},
    "arrow_up": {"type": "arrow", "direction": "up"},
    "arrow_down": {"type": "arrow", "direction": "down"},
    "arrow_left": {"type": "arrow", "direction": "left"},
    "arrow_right": {"type": "arrow", "direction": "right"},
}

# 预设背景滤镜
PRESET_FILTERS = {
    "模糊背景": {
        "filter_type": "gaussian_blur",
        "intensity": 0.5
    },
    "暗角效果": {
        "filter_type": "vignette",
        "intensity": 0.6
    },
    "黑白经典": {
        "filter_type": "grayscale",
        "intensity": 1.0
    },
    "复古怀旧": {
        "filter_type": "sepia",
        "intensity": 0.7
    },
    "暖色调": {
        "filter_type": "warm",
        "intensity": 0.4
    },
    "冷色调": {
        "filter_type": "cool",
        "intensity": 0.4
    },
    "高对比度": {
        "filter_type": "contrast",
        "intensity": 0.3
    },
    "电影感": {
        "filter_type": "vintage",
        "intensity": 0.5
    },
    "蓝色渐变": {
        "filter_type": "gradient_overlay",
        "intensity": 0.4,
        "gradient_colors": [(0, 0, 100), (0, 100, 200)],
        "gradient_direction": "vertical"
    },
    "紫红渐变": {
        "filter_type": "gradient_overlay",
        "intensity": 0.4,
        "gradient_colors": [(100, 0, 100), (200, 50, 100)],
        "gradient_direction": "diagonal"
    }
}


# ==================== 装饰元素渲染器 ====================

class DecorationRenderer:
    """装饰元素渲染器"""

    def __init__(self, emoji_font_path: Optional[str] = None):
        """初始化渲染器"""
        self.emoji_font_path = emoji_font_path
        self._emoji_font_cache = {}

    def get_emoji_font(self, size: int) -> ImageFont.FreeTypeFont:
        """获取emoji字体"""
        if size in self._emoji_font_cache:
            return self._emoji_font_cache[size]

        # 尝试加载emoji字体
        font_paths = [
            self.emoji_font_path,
            "C:/Windows/Fonts/seguiemj.ttf",  # Windows Segoe UI Emoji
            "C:/Windows/Fonts/NotoColorEmoji.ttf",
            "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",  # Linux
            "/System/Library/Fonts/Apple Color Emoji.ttc",  # macOS
        ]

        font = None
        for path in font_paths:
            if path and os.path.exists(path):
                try:
                    font = ImageFont.truetype(path, size)
                    break
                except Exception:
                    continue

        if font is None:
            # 使用默认字体
            try:
                font = ImageFont.truetype("simhei.ttf", size)
            except Exception:
                font = ImageFont.load_default()

        self._emoji_font_cache[size] = font
        return font

    def render_emoji(self, emoji: str, size: int, color: Optional[Tuple[int, int, int]] = None) -> Image.Image:
        """渲染emoji为图像"""
        # 创建透明背景
        img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        font = self.get_emoji_font(int(size * 0.8))

        # 获取文字边界
        bbox = draw.textbbox((0, 0), emoji, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]

        # 居中绘制
        x = (size - text_width) // 2 - bbox[0]
        y = (size - text_height) // 2 - bbox[1]

        fill_color = color if color else (255, 255, 255)
        draw.text((x, y), emoji, font=font, fill=fill_color, embedded_color=True)

        return img

    def render_shape(self, shape_name: str, size: int, color: Tuple[int, int, int, int],
                     border_color: Optional[Tuple[int, int, int]] = None,
                     border_width: int = 0) -> Image.Image:
        """渲染形状"""
        img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        shape_config = PRESET_SHAPES.get(shape_name, PRESET_SHAPES["circle"])
        shape_type = shape_config.get("type", "ellipse")
        fill = shape_config.get("fill", True)
        stroke_width = shape_config.get("width", border_width) if not fill else 0

        margin = max(stroke_width, 2)
        bbox = (margin, margin, size - margin, size - margin)

        if shape_type == "ellipse":
            if fill:
                draw.ellipse(bbox, fill=color, outline=border_color, width=border_width)
            else:
                draw.ellipse(bbox, outline=color, width=stroke_width)

        elif shape_type == "rectangle":
            if fill:
                draw.rectangle(bbox, fill=color, outline=border_color, width=border_width)
            else:
                draw.rectangle(bbox, outline=color, width=stroke_width)

        elif shape_type == "polygon":
            points_count = shape_config.get("points", 5)
            points = self._get_polygon_points(size // 2, size // 2, size // 2 - margin, points_count)
            if fill:
                draw.polygon(points, fill=color, outline=border_color)
            else:
                draw.polygon(points, outline=color)

        elif shape_type == "arrow":
            direction = shape_config.get("direction", "up")
            points = self._get_arrow_points(size, direction)
            draw.polygon(points, fill=color, outline=border_color)

        return img

    def _get_polygon_points(self, cx: int, cy: int, radius: int, n: int) -> List[Tuple[int, int]]:
        """获取正多边形的顶点"""
        points = []
        angle_offset = -math.pi / 2  # 从顶部开始
        for i in range(n):
            angle = angle_offset + (2 * math.pi * i / n)
            x = cx + int(radius * math.cos(angle))
            y = cy + int(radius * math.sin(angle))
            points.append((x, y))
        return points

    def _get_arrow_points(self, size: int, direction: str) -> List[Tuple[int, int]]:
        """获取箭头顶点"""
        m = size // 8  # margin
        if direction == "up":
            return [(size // 2, m), (size - m, size - m), (size // 2, size // 2), (m, size - m)]
        elif direction == "down":
            return [(m, m), (size // 2, size // 2), (size - m, m), (size // 2, size - m)]
        elif direction == "left":
            return [(m, size // 2), (size - m, m), (size // 2, size // 2), (size - m, size - m)]
        else:  # right
            return [(m, m), (size // 2, size // 2), (m, size - m), (size - m, size // 2)]

    def render_decoration(self, element: DecorationElement) -> Image.Image:
        """渲染装饰元素"""
        if element.type == DecorationType.EMOJI:
            img = self.render_emoji(element.content, element.size)
        elif element.type == DecorationType.SHAPE:
            img = self.render_shape(element.content, element.size, (255, 100, 100, 255))
        else:
            # 其他类型返回空白
            img = Image.new('RGBA', (element.size, element.size), (0, 0, 0, 0))

        # 应用旋转
        if element.rotation != 0:
            img = img.rotate(element.rotation, resample=Image.BICUBIC, expand=True)

        # 应用透明度
        if element.opacity < 1.0:
            alpha = img.split()[-1]
            alpha = alpha.point(lambda x: int(x * element.opacity))
            img.putalpha(alpha)

        return img


# ==================== 气泡框渲染器 ====================

class BubbleRenderer:
    """气泡框渲染器"""

    def render_bubble(self, width: int, height: int, config: BubbleConfig) -> Image.Image:
        """渲染气泡框"""
        # 计算实际尺寸（包含尾巴）
        tail_margin = config.tail_size if config.tail_position in ["top", "bottom"] else 0
        actual_width = width
        actual_height = height + tail_margin

        # 创建透明背景
        img = Image.new('RGBA', (actual_width, actual_height), (0, 0, 0, 0))

        # 绘制阴影
        if config.shadow_enabled:
            shadow = self._draw_bubble_shape(actual_width, actual_height, config, is_shadow=True)
            shadow = shadow.filter(ImageFilter.GaussianBlur(config.shadow_blur))
            # 偏移阴影
            shadow_img = Image.new('RGBA', (actual_width + config.shadow_offset[0],
                                             actual_height + config.shadow_offset[1]), (0, 0, 0, 0))
            shadow_img.paste(shadow, config.shadow_offset)
            # 裁剪到原始尺寸
            shadow_img = shadow_img.crop((0, 0, actual_width, actual_height))
            img = Image.alpha_composite(img, shadow_img)

        # 绘制气泡主体
        bubble = self._draw_bubble_shape(actual_width, actual_height, config, is_shadow=False)
        img = Image.alpha_composite(img, bubble)

        return img

    def _draw_bubble_shape(self, width: int, height: int, config: BubbleConfig,
                           is_shadow: bool = False) -> Image.Image:
        """绘制气泡形状"""
        img = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        fill_color = config.shadow_color if is_shadow else config.background_color
        outline_color = None if is_shadow else config.border_color
        outline_width = 0 if is_shadow else config.border_width

        # 气泡主体区域
        tail_offset = config.tail_size if config.tail_position == "top" else 0
        bubble_rect = (
            config.border_width,
            config.border_width + tail_offset,
            width - config.border_width,
            height - config.border_width - (config.tail_size if config.tail_position == "bottom" else 0)
        )

        if config.style == BubbleStyle.ROUND:
            # 圆角矩形
            draw.rounded_rectangle(bubble_rect, radius=config.corner_radius,
                                   fill=fill_color, outline=outline_color, width=outline_width)
        elif config.style == BubbleStyle.RECTANGLE:
            draw.rectangle(bubble_rect, fill=fill_color, outline=outline_color, width=outline_width)
        else:
            # 默认圆角
            draw.rounded_rectangle(bubble_rect, radius=config.corner_radius,
                                   fill=fill_color, outline=outline_color, width=outline_width)

        # 绘制尾巴
        if config.tail_position in ["top", "bottom"]:
            self._draw_tail(draw, width, height, config, fill_color, outline_color, outline_width)

        return img

    def _draw_tail(self, draw: ImageDraw.Draw, width: int, height: int,
                   config: BubbleConfig, fill_color, outline_color, outline_width):
        """绘制气泡尾巴"""
        tail_size = config.tail_size
        center_x = width // 2

        if config.tail_position == "bottom":
            y_base = height - config.border_width - tail_size
            points = [
                (center_x - tail_size // 2, y_base),
                (center_x, height - config.border_width),
                (center_x + tail_size // 2, y_base)
            ]
        else:  # top
            y_base = config.border_width + tail_size
            points = [
                (center_x - tail_size // 2, y_base),
                (center_x, config.border_width),
                (center_x + tail_size // 2, y_base)
            ]

        draw.polygon(points, fill=fill_color, outline=outline_color)


# ==================== 背景滤镜渲染器 ====================

class BackgroundFilterRenderer:
    """背景滤镜渲染器"""

    def apply_filter(self, image: Image.Image, config: BackgroundFilterConfig) -> Image.Image:
        """应用背景滤镜"""
        img = image.copy()
        filter_type = config.filter_type

        if filter_type == BackgroundFilterType.BLUR:
            return self._apply_blur(img, config.intensity)
        elif filter_type == BackgroundFilterType.GAUSSIAN_BLUR:
            return self._apply_gaussian_blur(img, config.intensity)
        elif filter_type == BackgroundFilterType.COLOR_OVERLAY:
            return self._apply_color_overlay(img, config.color, config.intensity)
        elif filter_type == BackgroundFilterType.GRADIENT_OVERLAY:
            return self._apply_gradient_overlay(img, config.gradient_colors,
                                                 config.gradient_direction, config.intensity)
        elif filter_type == BackgroundFilterType.VIGNETTE:
            return self._apply_vignette(img, config.intensity)
        elif filter_type == BackgroundFilterType.BRIGHTNESS:
            return self._apply_brightness(img, config.intensity)
        elif filter_type == BackgroundFilterType.CONTRAST:
            return self._apply_contrast(img, config.intensity)
        elif filter_type == BackgroundFilterType.SATURATION:
            return self._apply_saturation(img, config.intensity)
        elif filter_type == BackgroundFilterType.GRAYSCALE:
            return self._apply_grayscale(img, config.intensity)
        elif filter_type == BackgroundFilterType.SEPIA:
            return self._apply_sepia(img, config.intensity)
        elif filter_type == BackgroundFilterType.WARM:
            return self._apply_warm(img, config.intensity)
        elif filter_type == BackgroundFilterType.COOL:
            return self._apply_cool(img, config.intensity)
        elif filter_type == BackgroundFilterType.VINTAGE:
            return self._apply_vintage(img, config.intensity)

        return img

    def _apply_blur(self, image: Image.Image, intensity: float) -> Image.Image:
        """应用模糊"""
        radius = int(intensity * 20)
        return image.filter(ImageFilter.BoxBlur(radius))

    def _apply_gaussian_blur(self, image: Image.Image, intensity: float) -> Image.Image:
        """应用高斯模糊"""
        radius = int(intensity * 15)
        return image.filter(ImageFilter.GaussianBlur(radius))

    def _apply_color_overlay(self, image: Image.Image, color: Optional[Tuple[int, int, int]],
                              intensity: float) -> Image.Image:
        """应用颜色叠加"""
        if color is None:
            color = (0, 0, 0)

        if image.mode != 'RGBA':
            image = image.convert('RGBA')

        overlay = Image.new('RGBA', image.size, (*color, int(255 * intensity)))
        return Image.alpha_composite(image, overlay)

    def _apply_gradient_overlay(self, image: Image.Image,
                                  colors: Optional[List[Tuple[int, int, int]]],
                                  direction: str, intensity: float) -> Image.Image:
        """应用渐变叠加"""
        if colors is None or len(colors) < 2:
            colors = [(0, 0, 100), (100, 0, 100)]

        if image.mode != 'RGBA':
            image = image.convert('RGBA')

        width, height = image.size
        gradient = Image.new('RGBA', (width, height), (0, 0, 0, 0))

        for y in range(height):
            for x in range(width):
                if direction == "vertical":
                    ratio = y / height
                elif direction == "horizontal":
                    ratio = x / width
                else:  # diagonal
                    ratio = (x + y) / (width + height)

                # 线性插值
                r = int(colors[0][0] + (colors[1][0] - colors[0][0]) * ratio)
                g = int(colors[0][1] + (colors[1][1] - colors[0][1]) * ratio)
                b = int(colors[0][2] + (colors[1][2] - colors[0][2]) * ratio)
                a = int(255 * intensity)

                gradient.putpixel((x, y), (r, g, b, a))

        return Image.alpha_composite(image, gradient)

    def _apply_vignette(self, image: Image.Image, intensity: float) -> Image.Image:
        """应用暗角效果"""
        if image.mode != 'RGBA':
            image = image.convert('RGBA')

        width, height = image.size
        center_x, center_y = width // 2, height // 2
        max_dist = math.sqrt(center_x ** 2 + center_y ** 2)

        vignette = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(vignette)

        # 创建径向渐变暗角
        for y in range(height):
            for x in range(width):
                dist = math.sqrt((x - center_x) ** 2 + (y - center_y) ** 2)
                ratio = min(1.0, dist / max_dist)
                alpha = int(255 * intensity * ratio * ratio)  # 二次曲线
                vignette.putpixel((x, y), (0, 0, 0, alpha))

        return Image.alpha_composite(image, vignette)

    def _apply_brightness(self, image: Image.Image, intensity: float) -> Image.Image:
        """应用亮度调整"""
        enhancer = ImageEnhance.Brightness(image)
        factor = 1.0 + intensity  # intensity为正增亮，为负变暗
        return enhancer.enhance(factor)

    def _apply_contrast(self, image: Image.Image, intensity: float) -> Image.Image:
        """应用对比度调整"""
        enhancer = ImageEnhance.Contrast(image)
        factor = 1.0 + intensity
        return enhancer.enhance(factor)

    def _apply_saturation(self, image: Image.Image, intensity: float) -> Image.Image:
        """应用饱和度调整"""
        enhancer = ImageEnhance.Color(image)
        factor = 1.0 + intensity
        return enhancer.enhance(factor)

    def _apply_grayscale(self, image: Image.Image, intensity: float) -> Image.Image:
        """应用灰度效果"""
        gray = image.convert('L').convert('RGBA')
        if intensity >= 1.0:
            return gray

        # 混合原图和灰度图
        return Image.blend(image.convert('RGBA'), gray, intensity)

    def _apply_sepia(self, image: Image.Image, intensity: float) -> Image.Image:
        """应用怀旧/棕褐色效果"""
        if image.mode != 'RGB':
            img = image.convert('RGB')
        else:
            img = image.copy()

        width, height = img.size
        pixels = img.load()

        for y in range(height):
            for x in range(width):
                r, g, b = pixels[x, y]

                # 棕褐色转换
                new_r = int(r * 0.393 + g * 0.769 + b * 0.189)
                new_g = int(r * 0.349 + g * 0.686 + b * 0.168)
                new_b = int(r * 0.272 + g * 0.534 + b * 0.131)

                # 混合
                new_r = int(r + (new_r - r) * intensity)
                new_g = int(g + (new_g - g) * intensity)
                new_b = int(b + (new_b - b) * intensity)

                pixels[x, y] = (min(255, new_r), min(255, new_g), min(255, new_b))

        return img.convert('RGBA') if image.mode == 'RGBA' else img

    def _apply_warm(self, image: Image.Image, intensity: float) -> Image.Image:
        """应用暖色调"""
        return self._apply_color_overlay(image, (255, 100, 50), intensity * 0.3)

    def _apply_cool(self, image: Image.Image, intensity: float) -> Image.Image:
        """应用冷色调"""
        return self._apply_color_overlay(image, (50, 100, 255), intensity * 0.3)

    def _apply_vintage(self, image: Image.Image, intensity: float) -> Image.Image:
        """应用复古效果"""
        # 组合效果：轻微棕褐色 + 对比度降低 + 暗角
        img = self._apply_sepia(image, intensity * 0.5)
        img = self._apply_contrast(img, -intensity * 0.2)
        img = self._apply_vignette(img, intensity * 0.4)
        return img


# ==================== 管理器类 ====================

class CoverDecorationManager:
    """封面装饰管理器"""

    def __init__(self):
        self.decoration_renderer = DecorationRenderer()
        self.bubble_renderer = BubbleRenderer()
        self.filter_renderer = BackgroundFilterRenderer()

    def get_preset_emojis(self) -> Dict[str, List[str]]:
        """获取预设emoji"""
        return PRESET_EMOJIS

    def get_preset_shapes(self) -> Dict[str, Dict]:
        """获取预设形状"""
        return PRESET_SHAPES

    def get_preset_filters(self) -> Dict[str, Dict]:
        """获取预设滤镜"""
        return PRESET_FILTERS

    def render_decoration_to_image(self, base_image: Image.Image,
                                    element: DecorationElement) -> Image.Image:
        """将装饰元素渲染到图像上"""
        decoration = self.decoration_renderer.render_decoration(element)
        if base_image.mode != 'RGBA':
            base_image = base_image.convert('RGBA')

        # 粘贴装饰元素
        base_image.paste(decoration, element.position, decoration)
        return base_image

    def render_bubble_with_text(self, text: str, font: ImageFont.FreeTypeFont,
                                 config: BubbleConfig) -> Image.Image:
        """渲染带文字的气泡框"""
        # 计算文字尺寸
        dummy_img = Image.new('RGB', (1, 1))
        draw = ImageDraw.Draw(dummy_img)
        bbox = draw.textbbox((0, 0), text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]

        # 计算气泡尺寸
        bubble_width = text_width + config.padding * 2
        bubble_height = text_height + config.padding * 2

        # 渲染气泡
        bubble = self.bubble_renderer.render_bubble(bubble_width, bubble_height, config)

        # 添加文字
        draw = ImageDraw.Draw(bubble)
        text_x = config.padding
        text_y = config.padding + (config.tail_size if config.tail_position == "top" else 0)
        draw.text((text_x, text_y), text, font=font, fill=(0, 0, 0))

        return bubble

    def apply_background_filter(self, image: Image.Image,
                                  filter_config: BackgroundFilterConfig) -> Image.Image:
        """应用背景滤镜"""
        return self.filter_renderer.apply_filter(image, filter_config)

    def apply_preset_filter(self, image: Image.Image, filter_name: str) -> Image.Image:
        """应用预设滤镜"""
        if filter_name not in PRESET_FILTERS:
            return image

        preset = PRESET_FILTERS[filter_name]
        config = BackgroundFilterConfig(
            filter_type=BackgroundFilterType(preset["filter_type"]),
            intensity=preset.get("intensity", 0.5),
            color=preset.get("color"),
            gradient_colors=preset.get("gradient_colors"),
            gradient_direction=preset.get("gradient_direction", "vertical")
        )
        return self.apply_background_filter(image, config)


# ==================== 便捷函数 ====================

def get_all_emojis() -> List[str]:
    """获取所有预设emoji"""
    all_emojis = []
    for category in PRESET_EMOJIS.values():
        all_emojis.extend(category)
    return all_emojis


def get_all_filter_names() -> List[str]:
    """获取所有滤镜名称"""
    return list(PRESET_FILTERS.keys())


def get_all_shape_names() -> List[str]:
    """获取所有形状名称"""
    return list(PRESET_SHAPES.keys())


if __name__ == '__main__':
    # 测试代码
    print("=== 封面装饰元素模块 ===\n")

    print("预设Emoji分类:")
    for category, emojis in PRESET_EMOJIS.items():
        print(f"  {category}: {' '.join(emojis)}")

    print("\n预设形状:")
    for shape in PRESET_SHAPES.keys():
        print(f"  - {shape}")

    print("\n预设滤镜:")
    for filter_name in PRESET_FILTERS.keys():
        print(f"  - {filter_name}")
