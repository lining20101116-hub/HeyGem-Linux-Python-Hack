"""
视频封面生成器
功能：
1. 从视频提取帧作为背景
2. 使用 PIL 绘制主题文字（带描边效果）
3. 保存独立封面图
4. 将封面帧拼接到视频开头
5. 支持多种网感效果：发光、阴影、渐变、多层描边、霓虹
6. 支持自定义字体和模板
"""

import os
import cv2
import subprocess
import logging
import time
import json
import glob
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from typing import Optional, Tuple, List, Dict, Any
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


# ==================== 字体管理器 ====================

class FontManager:
    """字体管理器 - 负责加载和缓存字体"""

    # 字体目录配置
    FONT_BASE_DIR = os.path.join(os.path.dirname(__file__), "font")
    FONT_MANIFEST = os.path.join(FONT_BASE_DIR, "font_manifest.json")

    # 系统字体搜索路径
    SYSTEM_FONT_PATHS = [
        '/usr/share/fonts',                    # Linux
        '/System/Library/Fonts',               # macOS
        'C:/Windows/Fonts',                    # Windows
    ]

    def __init__(self):
        self._fonts_cache: Dict[str, ImageFont.FreeTypeFont] = {}
        self._manifest: Dict[str, Any] = {}
        self._load_manifest()

    def _load_manifest(self):
        """加载字体清单"""
        if os.path.exists(self.FONT_MANIFEST):
            try:
                with open(self.FONT_MANIFEST, 'r', encoding='utf-8') as f:
                    self._manifest = json.load(f)
                logger.info(f"字体清单已加载: {len(self._manifest.get('fonts', []))} 个字体")
            except Exception as e:
                logger.warning(f"加载字体清单失败: {e}")
                self._manifest = {"fonts": []}
        else:
            self._manifest = {"fonts": []}

    def get_font(self, font_file: str, size: int) -> ImageFont.FreeTypeFont:
        """
        获取字体对象（带缓存）

        Args:
            font_file: 字体文件名
            size: 字体大小

        Returns:
            ImageFont.FreeTypeFont 对象
        """
        cache_key = f"{font_file}_{size}"
        if cache_key not in self._fonts_cache:
            font_path = self._find_font_path(font_file)
            if font_path:
                try:
                    self._fonts_cache[cache_key] = ImageFont.truetype(font_path, size)
                    logger.debug(f"字体已加载: {font_file} ({size}px)")
                except Exception as e:
                    logger.warning(f"加载字体失败 {font_file}: {e}, 使用默认字体")
                    self._fonts_cache[cache_key] = self._get_fallback_font(size)
            else:
                logger.warning(f"字体文件未找到: {font_file}, 使用默认字体")
                self._fonts_cache[cache_key] = self._get_fallback_font(size)

        return self._fonts_cache[cache_key]

    def _find_font_path(self, font_file: str) -> Optional[str]:
        """
        查找字体文件路径

        搜索顺序：
        1. font/ 目录及其子目录
        2. 系统字体目录
        """
        # 搜索 font 目录
        search_patterns = [
            os.path.join(self.FONT_BASE_DIR, font_file),
            os.path.join(self.FONT_BASE_DIR, "**", font_file),
            os.path.join(self.FONT_BASE_DIR, "cover", "**", font_file),
        ]

        for pattern in search_patterns:
            matches = glob.glob(pattern, recursive=True)
            if matches:
                return matches[0]

        # 搜索系统字体目录
        for sys_path in self.SYSTEM_FONT_PATHS:
            if os.path.exists(sys_path):
                sys_pattern = os.path.join(sys_path, "**", font_file)
                matches = glob.glob(sys_pattern, recursive=True)
                if matches:
                    return matches[0]

        return None

    def _get_fallback_font(self, size: int) -> ImageFont.FreeTypeFont:
        """获取后备字体"""
        fallback_fonts = [
            'simhei.ttf',
            'simsun.ttc',
            'msyh.ttc',
            'arial.ttf',
        ]

        for font_file in fallback_fonts:
            font_path = self._find_font_path(font_file)
            if font_path:
                try:
                    return ImageFont.truetype(font_path, size)
                except:
                    continue

        # 最后使用 PIL 默认字体
        return ImageFont.load_default()

    def list_available_fonts(self) -> List[Dict[str, Any]]:
        """列出所有可用字体"""
        return self._manifest.get("fonts", [])

    def get_font_categories(self) -> Dict[str, Dict[str, str]]:
        """获取字体分类"""
        return self._manifest.get("categories", {})

    def get_fonts_by_category(self, category: str) -> List[Dict[str, Any]]:
        """根据分类获取字体列表"""
        fonts = self._manifest.get("fonts", [])
        return [f for f in fonts if f.get("font_category") == category]


# 全局字体管理器实例
_font_manager: Optional[FontManager] = None


def get_font_manager() -> FontManager:
    """获取字体管理器单例"""
    global _font_manager
    if _font_manager is None:
        _font_manager = FontManager()
    return _font_manager


# ==================== 效果配置 ====================

@dataclass
class CoverEffectConfig:
    """封面效果配置"""
    # 发光效果
    glow_enabled: bool = False
    glow_color: Tuple[int, int, int] = (0, 255, 255)  # 青色
    glow_radius: int = 10
    glow_intensity: float = 0.8

    # 阴影效果
    shadow_enabled: bool = False
    shadow_color: Tuple[int, int, int, int] = (0, 0, 0, 150)
    shadow_offset: Tuple[int, int] = (5, 5)
    shadow_blur: int = 8

    # 渐变色
    gradient_enabled: bool = False
    gradient_type: str = 'linear'  # linear, radial
    gradient_direction: str = 'vertical'  # vertical, horizontal, diagonal
    gradient_colors: List[Tuple[int, int, int]] = field(default_factory=lambda: [(255, 107, 107), (78, 205, 196)])

    # 多层描边
    multi_stroke_enabled: bool = False
    multi_stroke_layers: List[Dict[str, Any]] = field(default_factory=list)
    # 格式: [{"color": (R,G,B), "width": N}, ...]

    # 霓虹效果
    neon_enabled: bool = False
    neon_core_color: Tuple[int, int, int] = (255, 255, 255)
    neon_glow_color: Tuple[int, int, int] = (255, 0, 255)
    neon_glow_layers: int = 3
    neon_glow_spread: int = 8


# ==================== 效果渲染器 ====================

class CoverEffects:
    """封面效果渲染器"""

    @staticmethod
    def hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
        """将十六进制颜色转换为RGB元组"""
        hex_color = hex_color.lstrip('#')
        return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))

    @staticmethod
    def create_glow_effect(text_image: Image.Image, color: Tuple[int, int, int],
                           radius: int = 10, intensity: float = 0.8) -> Image.Image:
        """
        创建发光效果

        Args:
            text_image: 带Alpha通道的文字图层
            color: 发光颜色 (R, G, B)
            radius: 发光半径
            intensity: 发光强度 (0-1)

        Returns:
            带发光效果的图层
        """
        if text_image.mode != 'RGBA':
            text_image = text_image.convert('RGBA')

        # 获取Alpha通道
        alpha = text_image.split()[-1]

        # 创建发光颜色层
        glow_layer = Image.new('RGBA', text_image.size, (*color, 255))
        glow_layer.putalpha(alpha)

        # 创建结果图层
        result = Image.new('RGBA', text_image.size, (0, 0, 0, 0))

        # 多次模糊叠加增强发光效果
        for i in range(3):
            blur_radius = radius * (i + 1) // 2
            if blur_radius > 0:
                blurred = glow_layer.copy()
                blurred = blurred.filter(ImageFilter.GaussianBlur(blur_radius))

                # 调整透明度
                alpha_mult = int(255 * intensity * (1 - i * 0.25))
                r, g, b, a = blurred.split()
                a = a.point(lambda x: min(x, alpha_mult))
                blurred = Image.merge('RGBA', (r, g, b, a))

                result = Image.alpha_composite(result, blurred)

        # 叠加原始文字
        result = Image.alpha_composite(result, text_image)
        return result

    @staticmethod
    def create_shadow_effect(text_image: Image.Image,
                             color: Tuple[int, int, int, int] = (0, 0, 0, 150),
                             offset: Tuple[int, int] = (5, 5),
                             blur: int = 8) -> Image.Image:
        """
        创建阴影效果

        Args:
            text_image: 带Alpha通道的文字图层
            color: 阴影颜色 (R, G, B, A)
            offset: 阴影偏移 (x, y)
            blur: 模糊程度

        Returns:
            带阴影效果的图层
        """
        if text_image.mode != 'RGBA':
            text_image = text_image.convert('RGBA')

        # 获取Alpha通道
        alpha = text_image.split()[-1]

        # 创建阴影层
        shadow = Image.new('RGBA', text_image.size, color)
        shadow.putalpha(alpha)

        # 模糊
        if blur > 0:
            shadow = shadow.filter(ImageFilter.GaussianBlur(blur))

        # 创建结果画布
        result = Image.new('RGBA', text_image.size, (0, 0, 0, 0))

        # 粘贴阴影（带偏移）
        result.paste(shadow, offset, shadow)

        # 叠加原始文字
        result = Image.alpha_composite(result, text_image)
        return result

    @staticmethod
    def create_gradient_text(text: str, font: ImageFont.FreeTypeFont,
                             size: Tuple[int, int],
                             colors: List[Tuple[int, int, int]],
                             direction: str = 'vertical',
                             position: Tuple[int, int] = (0, 0)) -> Image.Image:
        """
        创建渐变色文字

        Args:
            text: 文字内容
            font: 字体对象
            size: 图层大小 (width, height)
            colors: 渐变颜色列表
            direction: 渐变方向 (vertical, horizontal, diagonal)
            position: 文字位置

        Returns:
            带渐变色的文字图层
        """
        # 创建文字蒙版
        mask = Image.new('L', size, 0)
        mask_draw = ImageDraw.Draw(mask)
        mask_draw.text(position, text, font=font, fill=255)

        # 获取文字边界
        bbox = mask.getbbox()
        if not bbox:
            return Image.new('RGBA', size, (0, 0, 0, 0))

        # 创建渐变图层
        gradient = Image.new('RGB', size, colors[0])
        gradient_draw = ImageDraw.Draw(gradient)

        if direction == 'vertical':
            height = bbox[3] - bbox[1]
            for y in range(bbox[1], bbox[3]):
                ratio = (y - bbox[1]) / height if height > 0 else 0
                color = CoverEffects._interpolate_color(colors, ratio)
                gradient_draw.line([(0, y), (size[0], y)], fill=color)
        elif direction == 'horizontal':
            width = bbox[2] - bbox[0]
            for x in range(bbox[0], bbox[2]):
                ratio = (x - bbox[0]) / width if width > 0 else 0
                color = CoverEffects._interpolate_color(colors, ratio)
                gradient_draw.line([(x, 0), (x, size[1])], fill=color)
        else:  # diagonal
            total = size[0] + size[1]
            for i in range(total):
                ratio = i / total
                color = CoverEffects._interpolate_color(colors, ratio)
                # 对角线
                gradient_draw.line([(0, i), (i, 0)], fill=color)

        # 应用蒙版
        gradient = gradient.convert('RGBA')
        gradient.putalpha(mask)
        return gradient

    @staticmethod
    def _interpolate_color(colors: List[Tuple[int, int, int]], ratio: float) -> Tuple[int, int, int]:
        """颜色插值"""
        if len(colors) < 2:
            return colors[0] if colors else (255, 255, 255)

        ratio = max(0, min(1, ratio))
        segment_count = len(colors) - 1
        segment_ratio = ratio * segment_count
        segment_index = min(int(segment_ratio), segment_count - 1)
        local_ratio = segment_ratio - segment_index

        c1 = colors[segment_index]
        c2 = colors[segment_index + 1]

        return tuple(int(c1[i] + (c2[i] - c1[i]) * local_ratio) for i in range(3))

    @staticmethod
    def draw_multi_stroke(draw: ImageDraw.Draw, position: Tuple[int, int],
                          text: str, font: ImageFont.FreeTypeFont,
                          layers: List[Dict[str, Any]], fill_color: Tuple[int, int, int]):
        """
        绘制多层描边效果

        Args:
            draw: ImageDraw 对象
            position: 文字位置 (x, y)
            text: 文字内容
            font: 字体对象
            layers: 描边层配置 [{"color": (R,G,B), "width": N}, ...]
            fill_color: 填充颜色
        """
        x, y = position

        # 从外层到内层绘制（先绘制宽的描边）
        sorted_layers = sorted(layers, key=lambda l: l.get('width', 0), reverse=True)

        for layer in sorted_layers:
            stroke_color = layer.get('color', (0, 0, 0))
            if isinstance(stroke_color, str):
                stroke_color = CoverEffects.hex_to_rgb(stroke_color)
            stroke_width = layer.get('width', 2)

            for dx in range(-stroke_width, stroke_width + 1):
                for dy in range(-stroke_width, stroke_width + 1):
                    if dx * dx + dy * dy <= stroke_width * stroke_width:
                        draw.text((x + dx, y + dy), text, font=font, fill=stroke_color)

        # 绘制填充色（最内层）
        draw.text((x, y), text, font=font, fill=fill_color)

    @staticmethod
    def create_neon_effect(text_image: Image.Image,
                           core_color: Tuple[int, int, int] = (255, 255, 255),
                           glow_color: Tuple[int, int, int] = (255, 0, 255),
                           glow_layers: int = 3, glow_spread: int = 8) -> Image.Image:
        """
        创建霓虹灯效果

        Args:
            text_image: 带Alpha通道的文字图层
            core_color: 核心颜色（高亮）
            glow_color: 发光颜色
            glow_layers: 发光层数
            glow_spread: 发光扩散范围

        Returns:
            带霓虹效果的图层
        """
        if text_image.mode != 'RGBA':
            text_image = text_image.convert('RGBA')

        # 获取Alpha通道
        alpha = text_image.split()[-1]

        # 创建结果图层
        result = Image.new('RGBA', text_image.size, (0, 0, 0, 0))

        # 创建多层发光（从外到内）
        for i in range(glow_layers, 0, -1):
            glow_layer = Image.new('RGBA', text_image.size, (*glow_color, 255))
            glow_layer.putalpha(alpha)

            blur_radius = glow_spread * i
            intensity = 200 // (i + 1)

            if blur_radius > 0:
                blurred = glow_layer.filter(ImageFilter.GaussianBlur(blur_radius))

                # 调整透明度
                r, g, b, a = blurred.split()
                a = a.point(lambda x: min(x, intensity))
                blurred = Image.merge('RGBA', (r, g, b, a))

                result = Image.alpha_composite(result, blurred)

        # 添加核心亮色
        core = Image.new('RGBA', text_image.size, (*core_color, 255))
        core.putalpha(alpha)
        result = Image.alpha_composite(result, core)

        return result


def _get_gpu_memory_info() -> Tuple[bool, int, int]:
    """
    获取GPU显存信息
    Returns:
        Tuple[bool, int, int]: (是否足够, 已用显存MB, 总显存MB)
    """
    try:
        result = subprocess.run(
            ['nvidia-smi', '--query-gpu=memory.used,memory.total', '--format=csv,noheader,nounits'],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            lines = result.stdout.strip().split('\n')
            if lines:
                used, total = map(int, lines[0].split(','))
                free = total - used
                return (free > 1000, used, total)  # 要求至少1000MB空闲
    except Exception as e:
        logger.warning(f"无法检测GPU显存: {e}")
    return (True, 0, 0)  # 无法检测时假设足够


def _wait_for_gpu_memory(min_free_mb: int = 1000, timeout: int = 60, check_interval: int = 5) -> bool:
    """
    等待GPU显存达到最小空闲要求

    Args:
        min_free_mb: 最小空闲显存(MB)
        timeout: 超时时间(秒)
        check_interval: 检查间隔(秒)

    Returns:
        bool: 是否达到要求
    """
    start_time = time.time()

    while time.time() - start_time < timeout:
        try:
            result = subprocess.run(
                ['nvidia-smi', '--query-gpu=memory.used,memory.total', '--format=csv,noheader,nounits'],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                lines = result.stdout.strip().split('\n')
                if lines:
                    used, total = map(int, lines[0].split(','))
                    free = total - used

                    if free >= min_free_mb:
                        logger.info(f"GPU显存充足: {free}MB 空闲 (需要 {min_free_mb}MB)")
                        return True
                    else:
                        logger.info(f"等待GPU显存释放: {free}MB 空闲 (需要 {min_free_mb}MB)，已等待 {int(time.time() - start_time)}秒")
        except Exception as e:
            logger.warning(f"检查GPU显存失败: {e}")
            return True  # 无法检测时继续执行

        time.sleep(check_interval)

    logger.warning(f"等待GPU显存超时 ({timeout}秒)")
    return False


@dataclass
class CoverConfig:
    """封面配置"""
    # 封面尺寸（默认竖屏 9:16）
    width: int = 1080
    height: int = 1920

    # 文字配置
    font_size: int = 72
    font_color: Tuple[int, int, int] = (255, 255, 255)  # 白色
    stroke_color: Tuple[int, int, int] = (0, 0, 0)  # 黑色描边
    stroke_width: int = 4

    # 文字位置：'center', 'top', 'bottom'
    text_position: str = 'center'

    # 遮罩层
    overlay_enabled: bool = True
    overlay_color: Tuple[int, int, int, int] = (0, 0, 0, 100)  # 半透明黑色

    # 封面时长（秒）
    cover_duration: float = 2.0

    # 背景帧位置（秒）
    background_frame_time: float = 1.0

    # 字体路径（支持多种备选）- 兼容旧版
    font_paths: Tuple[str, ...] = (
        '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',  # 文泉驿正黑
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',  # Noto Sans CJK
        '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',  # DejaVu Sans
        '/System/Library/Fonts/PingFang.ttc',  # macOS
        'C:/Windows/Fonts/msyh.ttc',  # Windows 微软雅黑
    )

    # ========== 新增字段 ==========

    # 指定字体文件（优先于 font_paths）
    font_file: Optional[str] = None

    # 行间距倍数
    line_spacing: float = 1.2

    # 文字对齐方式
    text_align: str = 'center'  # left, center, right

    # 效果配置
    effects: Optional[CoverEffectConfig] = None

    # 关联的模板UUID
    template_uuid: Optional[str] = None

    # 方向（竖版/横版）
    orientation: str = 'vertical'  # vertical, horizontal

    @classmethod
    def from_json(cls, config_json: str) -> 'CoverConfig':
        """从JSON字符串创建配置"""
        data = json.loads(config_json)
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'CoverConfig':
        """从字典创建配置"""
        config = cls()

        # 基础字段
        for key in ['width', 'height', 'font_size', 'stroke_width', 'text_position',
                    'overlay_enabled', 'cover_duration', 'background_frame_time',
                    'font_file', 'line_spacing', 'text_align', 'template_uuid', 'orientation']:
            if key in data:
                setattr(config, key, data[key])

        # 颜色字段（支持十六进制）
        if 'font_color' in data:
            config.font_color = cls._parse_color(data['font_color'])
        if 'stroke_color' in data:
            config.stroke_color = cls._parse_color(data['stroke_color'])
        if 'overlay_color' in data:
            config.overlay_color = cls._parse_color(data['overlay_color'], with_alpha=True)

        # 效果配置
        if 'effects' in data and data['effects']:
            config.effects = cls._parse_effects(data['effects'])

        # 布局配置
        if 'layout' in data:
            layout = data['layout']
            if 'text_position' in layout:
                config.text_position = layout['text_position']
            if 'orientation' in layout:
                config.orientation = layout['orientation']

        # 字体配置
        if 'font' in data:
            font_config = data['font']
            if 'font_file' in font_config:
                config.font_file = font_config['font_file']
            if 'font_size' in font_config:
                config.font_size = font_config['font_size']
            if 'line_spacing' in font_config:
                config.line_spacing = font_config['line_spacing']

        # 文字样式
        if 'text_style' in data:
            style = data['text_style']
            if 'primary_color' in style:
                config.font_color = cls._parse_color(style['primary_color'])
            if 'effect_config' in style:
                ec = style['effect_config']
                if 'stroke_color' in ec:
                    config.stroke_color = cls._parse_color(ec['stroke_color'])
                if 'stroke_width' in ec:
                    config.stroke_width = ec['stroke_width']

        return config

    @staticmethod
    def _parse_color(color, with_alpha=False):
        """解析颜色值（支持十六进制和RGB元组）"""
        if isinstance(color, str):
            color = color.lstrip('#')
            if len(color) == 6:
                rgb = tuple(int(color[i:i+2], 16) for i in (0, 2, 4))
                return (*rgb, 255) if with_alpha else rgb
            elif len(color) == 8:
                return tuple(int(color[i:i+2], 16) for i in (0, 2, 4, 6))
        elif isinstance(color, (list, tuple)):
            return tuple(color)
        return color

    @staticmethod
    def _parse_effects(effects_data: Dict[str, Any]) -> CoverEffectConfig:
        """解析效果配置"""
        effect_config = CoverEffectConfig()

        # 发光效果
        if 'glow' in effects_data:
            glow = effects_data['glow']
            effect_config.glow_enabled = glow.get('enabled', False)
            if 'color' in glow:
                effect_config.glow_color = CoverConfig._parse_color(glow['color'])
            effect_config.glow_radius = glow.get('radius', 10)
            effect_config.glow_intensity = glow.get('intensity', 0.8)

        # 阴影效果
        if 'shadow' in effects_data:
            shadow = effects_data['shadow']
            effect_config.shadow_enabled = shadow.get('enabled', False)
            if 'color' in shadow:
                color = CoverConfig._parse_color(shadow['color'])
                opacity = int(shadow.get('opacity', 0.6) * 255)
                effect_config.shadow_color = (*color[:3], opacity)
            effect_config.shadow_offset = (shadow.get('offset_x', 5), shadow.get('offset_y', 5))
            effect_config.shadow_blur = shadow.get('blur', 8)

        # 渐变效果
        if 'gradient' in effects_data:
            gradient = effects_data['gradient']
            effect_config.gradient_enabled = gradient.get('enabled', False)
            effect_config.gradient_type = gradient.get('type', 'linear')
            effect_config.gradient_direction = gradient.get('direction', 'vertical')
            if 'colors' in gradient:
                effect_config.gradient_colors = [
                    CoverConfig._parse_color(c) for c in gradient['colors']
                ]

        # 多层描边
        if 'multi_stroke' in effects_data:
            ms = effects_data['multi_stroke']
            effect_config.multi_stroke_enabled = ms.get('enabled', False)
            effect_config.multi_stroke_layers = ms.get('layers', [])

        # 霓虹效果
        if 'neon' in effects_data:
            neon = effects_data['neon']
            effect_config.neon_enabled = neon.get('enabled', False)
            if 'core_color' in neon:
                effect_config.neon_core_color = CoverConfig._parse_color(neon['core_color'])
            if 'glow_color' in neon:
                effect_config.neon_glow_color = CoverConfig._parse_color(neon['glow_color'])
            effect_config.neon_glow_layers = neon.get('glow_layers', 3)
            effect_config.neon_glow_spread = neon.get('glow_spread', 8)

        return effect_config

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        result = {
            'width': self.width,
            'height': self.height,
            'font_size': self.font_size,
            'font_color': self.font_color,
            'stroke_color': self.stroke_color,
            'stroke_width': self.stroke_width,
            'text_position': self.text_position,
            'overlay_enabled': self.overlay_enabled,
            'overlay_color': self.overlay_color,
            'cover_duration': self.cover_duration,
            'font_file': self.font_file,
            'line_spacing': self.line_spacing,
            'text_align': self.text_align,
            'orientation': self.orientation,
        }
        if self.effects:
            result['effects'] = {
                'glow': {
                    'enabled': self.effects.glow_enabled,
                    'color': self.effects.glow_color,
                    'radius': self.effects.glow_radius,
                    'intensity': self.effects.glow_intensity,
                },
                'shadow': {
                    'enabled': self.effects.shadow_enabled,
                    'color': self.effects.shadow_color,
                    'offset': self.effects.shadow_offset,
                    'blur': self.effects.shadow_blur,
                },
                'gradient': {
                    'enabled': self.effects.gradient_enabled,
                    'direction': self.effects.gradient_direction,
                    'colors': self.effects.gradient_colors,
                },
                'multi_stroke': {
                    'enabled': self.effects.multi_stroke_enabled,
                    'layers': self.effects.multi_stroke_layers,
                },
                'neon': {
                    'enabled': self.effects.neon_enabled,
                    'core_color': self.effects.neon_core_color,
                    'glow_color': self.effects.neon_glow_color,
                    'glow_layers': self.effects.neon_glow_layers,
                    'glow_spread': self.effects.neon_glow_spread,
                }
            }
        return result


class CoverGenerator:
    """视频封面生成器"""

    def __init__(self, config: Optional[CoverConfig] = None):
        self.config = config or CoverConfig()
        self._font = None
        self._font_manager = get_font_manager()
        self._load_font()

    def _load_font(self):
        """加载字体"""
        # 优先使用指定的字体文件
        if self.config.font_file:
            try:
                self._font = self._font_manager.get_font(
                    self.config.font_file,
                    self.config.font_size
                )
                logger.info(f"使用指定字体: {self.config.font_file}")
                return
            except Exception as e:
                logger.warning(f"加载指定字体失败 {self.config.font_file}: {e}")

        # 回退到旧的字体路径搜索
        for font_path in self.config.font_paths:
            if os.path.exists(font_path):
                try:
                    self._font = ImageFont.truetype(font_path, self.config.font_size)
                    logger.info(f"封面字体加载成功: {font_path}")
                    return
                except Exception as e:
                    logger.warning(f"加载字体失败 {font_path}: {e}")

        # 使用默认字体
        logger.warning("未找到中文字体，使用默认字体")
        self._font = ImageFont.load_default()

    def extract_frame(self, video_path: str, time_sec: float = 1.0) -> Optional[Image.Image]:
        """从视频中提取指定时间的帧"""
        try:
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                logger.error(f"无法打开视频: {video_path}")
                return None

            fps = cap.get(cv2.CAP_PROP_FPS)
            frame_number = int(time_sec * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)

            ret, frame = cap.read()
            cap.release()

            if not ret:
                logger.error(f"无法读取视频帧: {video_path}")
                return None

            # BGR 转 RGB
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            return Image.fromarray(frame_rgb)

        except Exception as e:
            logger.error(f"提取视频帧失败: {e}")
            return None

    def _wrap_text(self, text: str, max_width: int, draw: ImageDraw.Draw) -> list:
        """自动换行处理"""
        lines = []
        current_line = ""

        for char in text:
            test_line = current_line + char
            bbox = draw.textbbox((0, 0), test_line, font=self._font)
            text_width = bbox[2] - bbox[0]

            if text_width <= max_width:
                current_line = test_line
            else:
                if current_line:
                    lines.append(current_line)
                current_line = char

        if current_line:
            lines.append(current_line)

        return lines

    def _draw_text_with_stroke(self, draw: ImageDraw.Draw, position: Tuple[int, int],
                                text: str, font: ImageFont.FreeTypeFont,
                                fill_color: Tuple[int, int, int],
                                stroke_color: Tuple[int, int, int],
                                stroke_width: int):
        """绘制带描边的文字"""
        x, y = position

        # 绘制描边（8个方向）
        for dx in range(-stroke_width, stroke_width + 1):
            for dy in range(-stroke_width, stroke_width + 1):
                if dx != 0 or dy != 0:
                    draw.text((x + dx, y + dy), text, font=font, fill=stroke_color)

        # 绘制主文字
        draw.text((x, y), text, font=font, fill=fill_color)

    def generate_cover_image(self, background: Image.Image, title: str,
                             output_path: str) -> bool:
        """
        生成封面图片

        Args:
            background: 背景图片
            title: 封面标题文字
            output_path: 输出路径

        Returns:
            bool: 是否成功
        """
        try:
            # 调整背景尺寸
            bg = background.resize((self.config.width, self.config.height), Image.LANCZOS)

            # 添加遮罩层
            if self.config.overlay_enabled:
                overlay = Image.new('RGBA', bg.size, self.config.overlay_color)
                bg = bg.convert('RGBA')
                bg = Image.alpha_composite(bg, overlay)

            # 转换为 RGBA 以支持效果合成
            if bg.mode != 'RGBA':
                bg = bg.convert('RGBA')

            # 计算最大文字宽度（留出边距）
            max_text_width = int(self.config.width * 0.85)

            # 创建临时画布计算换行
            temp_img = Image.new('RGBA', bg.size, (0, 0, 0, 0))
            temp_draw = ImageDraw.Draw(temp_img)

            # 自动换行
            lines = self._wrap_text(title, max_text_width, temp_draw)

            # 计算文字总高度
            line_height = int(self.config.font_size * self.config.line_spacing)
            total_text_height = len(lines) * line_height

            # 计算起始Y坐标
            if self.config.text_position == 'top':
                start_y = int(self.config.height * 0.15)
            elif self.config.text_position == 'bottom':
                start_y = int(self.config.height * 0.7) - total_text_height // 2
            else:  # center
                start_y = (self.config.height - total_text_height) // 2

            # 检查是否使用高级效果
            effects = self.config.effects
            use_advanced_effects = effects and (
                effects.glow_enabled or
                effects.shadow_enabled or
                effects.gradient_enabled or
                effects.neon_enabled or
                effects.multi_stroke_enabled
            )

            if use_advanced_effects:
                # 使用高级效果渲染
                text_layer = self._render_text_with_effects(lines, start_y, line_height)
                bg = Image.alpha_composite(bg, text_layer)
            else:
                # 使用传统描边渲染
                draw = ImageDraw.Draw(bg)
                for i, line in enumerate(lines):
                    bbox = draw.textbbox((0, 0), line, font=self._font)
                    text_width = bbox[2] - bbox[0]

                    # 根据对齐方式计算X坐标
                    if self.config.text_align == 'left':
                        x = int(self.config.width * 0.075)
                    elif self.config.text_align == 'right':
                        x = int(self.config.width * 0.925) - text_width
                    else:  # center
                        x = (self.config.width - text_width) // 2

                    y = start_y + i * line_height

                    self._draw_text_with_stroke(
                        draw, (x, y), line, self._font,
                        self.config.font_color,
                        self.config.stroke_color,
                        self.config.stroke_width
                    )

            # 保存封面图
            bg_rgb = bg.convert('RGB')
            bg_rgb.save(output_path, quality=95)
            logger.info(f"封面图片已保存: {output_path}")
            return True

        except Exception as e:
            logger.error(f"生成封面图片失败: {e}")
            import traceback
            traceback.print_exc()
            return False

    def _render_text_with_effects(self, lines: List[str], start_y: int,
                                   line_height: int) -> Image.Image:
        """
        使用高级效果渲染文字

        Args:
            lines: 文字行列表
            start_y: 起始Y坐标
            line_height: 行高

        Returns:
            带效果的文字图层
        """
        effects = self.config.effects
        size = (self.config.width, self.config.height)

        # 创建结果图层
        result = Image.new('RGBA', size, (0, 0, 0, 0))

        for i, line in enumerate(lines):
            # 计算文字位置
            temp_img = Image.new('RGBA', size, (0, 0, 0, 0))
            temp_draw = ImageDraw.Draw(temp_img)
            bbox = temp_draw.textbbox((0, 0), line, font=self._font)
            text_width = bbox[2] - bbox[0]

            # 根据对齐方式计算X坐标
            if self.config.text_align == 'left':
                x = int(self.config.width * 0.075)
            elif self.config.text_align == 'right':
                x = int(self.config.width * 0.925) - text_width
            else:  # center
                x = (self.config.width - text_width) // 2

            y = start_y + i * line_height
            position = (x, y)

            # 渐变色效果
            if effects.gradient_enabled:
                text_layer = CoverEffects.create_gradient_text(
                    line, self._font, size,
                    effects.gradient_colors,
                    effects.gradient_direction,
                    position
                )
            else:
                # 创建纯色文字图层
                text_layer = Image.new('RGBA', size, (0, 0, 0, 0))
                text_draw = ImageDraw.Draw(text_layer)

                # 多层描边效果
                if effects.multi_stroke_enabled and effects.multi_stroke_layers:
                    CoverEffects.draw_multi_stroke(
                        text_draw, position, line, self._font,
                        effects.multi_stroke_layers,
                        self.config.font_color
                    )
                else:
                    # 普通描边
                    if self.config.stroke_width > 0:
                        self._draw_text_with_stroke(
                            text_draw, position, line, self._font,
                            self.config.font_color,
                            self.config.stroke_color,
                            self.config.stroke_width
                        )
                    else:
                        text_draw.text(position, line, font=self._font,
                                      fill=self.config.font_color)

            # 霓虹效果
            if effects.neon_enabled:
                text_layer = CoverEffects.create_neon_effect(
                    text_layer,
                    effects.neon_core_color,
                    effects.neon_glow_color,
                    effects.neon_glow_layers,
                    effects.neon_glow_spread
                )
            # 发光效果
            elif effects.glow_enabled:
                text_layer = CoverEffects.create_glow_effect(
                    text_layer,
                    effects.glow_color,
                    effects.glow_radius,
                    effects.glow_intensity
                )

            # 阴影效果
            if effects.shadow_enabled:
                text_layer = CoverEffects.create_shadow_effect(
                    text_layer,
                    effects.shadow_color,
                    effects.shadow_offset,
                    effects.shadow_blur
                )

            # 合成到结果图层
            result = Image.alpha_composite(result, text_layer)

        return result

    def generate_cover_from_video(self, video_path: str, title: str,
                                   cover_image_path: str) -> bool:
        """
        从视频生成封面图片

        Args:
            video_path: 视频文件路径
            title: 封面标题
            cover_image_path: 封面图片输出路径

        Returns:
            bool: 是否成功
        """
        # 提取背景帧
        background = self.extract_frame(video_path, self.config.background_frame_time)
        if background is None:
            logger.error("无法提取视频帧作为背景")
            return False

        return self.generate_cover_image(background, title, cover_image_path)

    def add_cover_to_video(self, video_path: str, cover_image_path: str,
                           output_path: str) -> bool:
        """
        将封面帧添加到视频开头

        Args:
            video_path: 原视频路径
            cover_image_path: 封面图片路径
            output_path: 输出视频路径

        Returns:
            bool: 是否成功
        """
        try:
            # 获取视频信息
            probe_cmd = [
                'ffprobe', '-v', 'error',
                '-select_streams', 'v:0',
                '-show_entries', 'stream=width,height,r_frame_rate',
                '-of', 'csv=p=0',
                video_path
            ]
            result = subprocess.run(probe_cmd, capture_output=True, text=True)
            width, height, fps_str = result.stdout.strip().split(',')

            # 解析帧率
            if '/' in fps_str:
                num, den = fps_str.split('/')
                fps = float(num) / float(den)
            else:
                fps = float(fps_str)

            # 临时文件路径
            temp_dir = os.path.dirname(output_path)
            cover_video = os.path.join(temp_dir, f"temp_cover_{os.getpid()}.mp4")
            concat_list = os.path.join(temp_dir, f"temp_concat_{os.getpid()}.txt")

            try:
                # ✅ 方案二：延迟等待 GPU 显存释放
                logger.info("等待GPU显存释放...")
                gpu_ready = _wait_for_gpu_memory(min_free_mb=1000, timeout=60, check_interval=5)

                # 尝试的编码器列表：优先 NVENC，回退 libx264
                encoders_to_try = ['h264_nvenc', 'libx264'] if gpu_ready else ['libx264']
                cover_video_created = False

                for encoder in encoders_to_try:
                    logger.info(f"尝试使用编码器: {encoder}")

                    # 1. 将封面图片转换为视频 (添加静音音频轨道以便与原视频合并时保留音频)
                    cover_cmd = [
                        'ffmpeg', '-y',
                        '-loop', '1',
                        '-i', cover_image_path,
                        '-f', 'lavfi', '-i', 'anullsrc=channel_layout=stereo:sample_rate=48000',  # 添加静音音频
                        '-c:v', encoder,
                        '-c:a', 'aac', '-b:a', '192k',  # 音频编码
                        '-t', str(self.config.cover_duration),
                        '-pix_fmt', 'yuv420p',
                        '-r', str(fps),
                        '-s', f'{width}x{height}',
                        '-shortest',  # 以最短流为准
                    ]

                    # 编码器特定参数
                    if encoder == 'libx264':
                        cover_cmd.extend(['-preset', 'fast', '-crf', '18'])
                    elif encoder == 'h264_nvenc':
                        # 使用 slow 预设获得最高画质 (FFmpeg 4.x 传统命名)
                        cover_cmd.extend(['-preset', 'slow', '-rc', 'vbr', '-cq', '18'])

                    cover_cmd.append(cover_video)

                    try:
                        result = subprocess.run(cover_cmd, check=True, capture_output=True, text=True)
                        cover_video_created = True
                        logger.info(f"✓ 使用 {encoder} 成功生成封面视频")
                        break
                    except subprocess.CalledProcessError as e:
                        error_msg = e.stderr if e.stderr else str(e)
                        # 检查是否是 GPU 相关错误
                        gpu_errors = ['CUDA_ERROR', 'NVENC', 'out of memory', 'Error initializing']
                        is_gpu_error = any(err in error_msg for err in gpu_errors)

                        if is_gpu_error and encoder == 'h264_nvenc':
                            logger.warning(f"NVENC 编码失败 (GPU 显存不足)，尝试 libx264: {error_msg[:200]}")
                            continue
                        else:
                            raise

                if not cover_video_created:
                    logger.error("所有编码器都失败了")
                    return False

                # 2. 创建 concat 文件列表 (使用绝对路径避免路径重复问题)
                with open(concat_list, 'w') as f:
                    f.write(f"file '{os.path.abspath(cover_video)}'\n")
                    f.write(f"file '{os.path.abspath(video_path)}'\n")

                # 3. 合并视频 (使用 -c:v copy 保留视频流，重新编码音频确保兼容性)
                concat_cmd = [
                    'ffmpeg', '-y',
                    '-f', 'concat',
                    '-safe', '0',
                    '-i', concat_list,
                    '-c:v', 'copy',        # 视频流直接复制
                    '-c:a', 'aac',         # 音频流重新编码确保兼容
                    '-b:a', '192k',        # 音频比特率
                    output_path
                ]
                subprocess.run(concat_cmd, check=True, capture_output=True)
                logger.info(f"✓ 封面和原视频已合并，音频轨道已保留")

                logger.info(f"封面已添加到视频: {output_path}")
                return True

            finally:
                # 清理临时文件
                if os.path.exists(cover_video):
                    os.remove(cover_video)
                if os.path.exists(concat_list):
                    os.remove(concat_list)

        except subprocess.CalledProcessError as e:
            logger.error(f"FFmpeg 处理失败: {e.stderr if hasattr(e, 'stderr') and e.stderr else e}")
            return False
        except Exception as e:
            logger.error(f"添加封面到视频失败: {e}")
            return False

    def process_video_with_cover(self, video_path: str, title: str,
                                  output_video_path: str,
                                  cover_image_path: Optional[str] = None) -> dict:
        """
        完整处理流程：生成封面图 + 添加封面到视频

        Args:
            video_path: 原视频路径
            title: 封面标题
            output_video_path: 输出视频路径
            cover_image_path: 封面图片保存路径（可选，默认与视频同目录）

        Returns:
            dict: {
                'success': bool,
                'cover_image_path': str,
                'video_path': str,
                'error': str (如有)
            }
        """
        result = {
            'success': False,
            'cover_image_path': None,
            'video_path': None,
            'error': None
        }

        # 生成封面图片路径
        if cover_image_path is None:
            base_name = os.path.splitext(output_video_path)[0]
            cover_image_path = f"{base_name}_cover.jpg"

        # 1. 生成封面图片
        if not self.generate_cover_from_video(video_path, title, cover_image_path):
            result['error'] = "生成封面图片失败"
            return result

        result['cover_image_path'] = cover_image_path

        # 2. 添加封面到视频
        if not self.add_cover_to_video(video_path, cover_image_path, output_video_path):
            result['error'] = "添加封面到视频失败"
            return result

        result['success'] = True
        result['video_path'] = output_video_path

        logger.info(f"视频封面处理完成: 封面={cover_image_path}, 视频={output_video_path}")
        return result


# ==================== 便捷函数 ====================

def generate_cover(video_path: str, title: str, output_dir: str = None,
                   config: CoverConfig = None) -> dict:
    """
    便捷函数：为视频生成封面

    Args:
        video_path: 视频文件路径
        title: 封面标题
        output_dir: 输出目录（默认与视频同目录）
        config: 封面配置

    Returns:
        dict: 处理结果
    """
    generator = CoverGenerator(config)

    if output_dir is None:
        output_dir = os.path.dirname(video_path)

    base_name = os.path.splitext(os.path.basename(video_path))[0]
    cover_image_path = os.path.join(output_dir, f"{base_name}_cover.jpg")
    output_video_path = os.path.join(output_dir, f"{base_name}_with_cover.mp4")

    return generator.process_video_with_cover(
        video_path, title, output_video_path, cover_image_path
    )


def generate_cover_image_only(video_path: str, title: str,
                               cover_image_path: str,
                               config: CoverConfig = None) -> bool:
    """
    便捷函数：仅生成封面图片（不修改视频）

    Args:
        video_path: 视频文件路径
        title: 封面标题
        cover_image_path: 封面图片输出路径
        config: 封面配置

    Returns:
        bool: 是否成功
    """
    generator = CoverGenerator(config)
    return generator.generate_cover_from_video(video_path, title, cover_image_path)


# ==================== 测试 ====================

if __name__ == '__main__':
    import sys

    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) < 3:
        print("用法: python cover_generator.py <视频路径> <标题>")
        sys.exit(1)

    video_path = sys.argv[1]
    title = sys.argv[2]

    result = generate_cover(video_path, title)
    print(f"处理结果: {result}")
