"""
字幕特效数据结构 (Subtitle Effects Data Structures)
===================================================

定义字幕特效类型和数据结构
"""

from dataclasses import dataclass, field
from typing import Tuple, Optional, List, Dict, Any
from enum import Enum


class SubtitleEffectType(Enum):
    """字幕特效类型枚举"""
    # 基础效果
    STATIC = "static"          # 静态字幕（无动画）
    OUTLINE = "outline"        # 描边字幕

    # 动画效果
    POP_IN = "pop_in"          # 弹出效果（从小到大）
    SHAKE = "shake"            # 震动效果（随机抖动）
    ENERGY = "energy"          # 能量字（发光描边）
    FADE = "fade"              # 渐显渐隐
    STRETCH = "stretch"        # 拉伸挤压
    TYPEWRITER = "typewriter"  # 打字机效果（逐字出现）
    SLIDE_IN = "slide_in"      # 滑入效果

    # 高级2D效果（新增）
    KARAOKE = "karaoke"        # 卡拉OK逐字高亮
    WAVE = "wave"              # 波浪文字（正弦波位移）
    RAINBOW = "rainbow"        # 彩虹渐变（HSV循环）
    ENERGY_PULSE = "energy_pulse"  # 能量波动（呼吸发光）


class SubtitlePosition(Enum):
    """字幕位置枚举"""
    TOP = "top"                # 顶部
    CENTER = "center"          # 中心
    BOTTOM = "bottom"          # 底部
    CUSTOM = "custom"          # 自定义位置


@dataclass
class SubtitleStyle:
    """字幕样式配置"""
    font_size: int = 48                          # 字体大小
    font_color: Tuple[int, int, int] = (255, 255, 255)  # 字体颜色 RGB
    stroke_color: Tuple[int, int, int] = (0, 0, 0)      # 描边颜色
    stroke_width: int = 3                        # 描边宽度
    shadow_color: Tuple[int, int, int, int] = (0, 0, 0, 128)  # 阴影颜色 RGBA
    shadow_offset: Tuple[int, int] = (2, 2)      # 阴影偏移
    font_name: str = "msyh.ttc"                  # 字体名称（微软雅黑）
    bold: bool = True                            # 是否加粗
    glow_color: Optional[Tuple[int, int, int]] = None  # 发光颜色（用于能量字效果）
    glow_radius: int = 10                        # 发光半径


@dataclass
class SubtitleSegment:
    """字幕片段配置"""
    text: str                                    # 字幕文本
    start_time: float                            # 开始时间（秒）
    end_time: float                              # 结束时间（秒）
    effect_type: SubtitleEffectType = SubtitleEffectType.OUTLINE  # 特效类型
    position: SubtitlePosition = SubtitlePosition.BOTTOM  # 位置
    custom_position: Optional[Tuple[int, int]] = None  # 自定义位置 (x, y)
    style: SubtitleStyle = field(default_factory=SubtitleStyle)  # 样式
    params: Dict[str, Any] = field(default_factory=dict)  # 额外参数

    @property
    def duration(self) -> float:
        """获取字幕持续时间"""
        return self.end_time - self.start_time


# 预设样式
PRESET_STYLES = {
    "default": SubtitleStyle(),

    "douyin_white": SubtitleStyle(
        font_size=56,
        font_color=(255, 255, 255),
        stroke_color=(0, 0, 0),
        stroke_width=4,
        bold=True
    ),

    "douyin_yellow": SubtitleStyle(
        font_size=56,
        font_color=(255, 230, 0),
        stroke_color=(0, 0, 0),
        stroke_width=4,
        bold=True
    ),

    "energy_blue": SubtitleStyle(
        font_size=60,
        font_color=(100, 200, 255),
        stroke_color=(0, 50, 100),
        stroke_width=5,
        bold=True,
        glow_color=(100, 200, 255),
        glow_radius=15
    ),

    "energy_red": SubtitleStyle(
        font_size=60,
        font_color=(255, 100, 100),
        stroke_color=(100, 0, 0),
        stroke_width=5,
        bold=True,
        glow_color=(255, 100, 100),
        glow_radius=15
    ),

    "neon_green": SubtitleStyle(
        font_size=52,
        font_color=(0, 255, 128),
        stroke_color=(0, 80, 40),
        stroke_width=3,
        bold=True,
        glow_color=(0, 255, 128),
        glow_radius=12
    ),

    "minimal_white": SubtitleStyle(
        font_size=42,
        font_color=(255, 255, 255),
        stroke_color=(0, 0, 0),
        stroke_width=2,
        bold=False
    ),
}


def get_preset_style(name: str) -> SubtitleStyle:
    """获取预设样式"""
    return PRESET_STYLES.get(name, PRESET_STYLES["default"])
