# -*- coding: utf-8 -*-
"""
字幕特效模块 (Subtitle Effects Module)
=======================================

提供字幕渲染和特效支持功能

主要组件:
- SubtitleRenderer: 字幕渲染器，基于Pillow实现
- SubtitleEffectType: 特效类型枚举
- SubtitleSegment: 字幕段数据结构
- SRTServerClient: srt_server API客户端
- parse_srt_file: SRT文件解析函数

使用示例:
    from video_effects_system.subtitle import (
        SubtitleRenderer, SubtitleConfig,
        SubtitleEffectType, SubtitleSegment, SubtitleStyle,
        parse_srt_file, transcribe_audio_to_srt
    )

    # 方式1: 从SRT文件解析字幕并渲染
    segments = parse_srt_file("subtitles.srt", effect_type=SubtitleEffectType.KARAOKE)
    renderer = SubtitleRenderer()
    success, msg = renderer.render_subtitle_overlay("video.mp4", segments, "output.mp4")

    # 方式2: 自动识别生成字幕
    srt_path = transcribe_audio_to_srt("audio.mp3")
    if srt_path:
        segments = parse_srt_file(srt_path)

    # 方式3: 手动创建字幕段
    segment = SubtitleSegment(
        text="Hello World",
        start_time=0.0,
        end_time=3.0,
        effect_type=SubtitleEffectType.WAVE,
        style=SubtitleStyle(font_size=60, font_color=(255, 255, 0))
    )
"""

from .subtitle_effects import (
    SubtitleEffectType,
    SubtitlePosition,
    SubtitleStyle,
    SubtitleSegment,
    PRESET_STYLES,
    get_preset_style,
    CaptionTemplate,
    CAPTION_TEMPLATES,
    get_caption_template
)

from .subtitle_renderer import (
    SubtitleRenderer,
    SubtitleConfig,
    FontManager,
    render_subtitles_to_video
)

from .srt_parser import (
    parse_srt_file,
    parse_srt_string,
    parse_srt_timestamp,
    parse_word_timestamps,
    merge_short_segments
)

from .srt_client import (
    SRTServerClient,
    TranscriptionResult,
    transcribe_audio_to_srt,
    transcribe_video_to_subtitles
)


# 版本号
__version__ = "1.0.0"

# 导出列表
__all__ = [
    # 数据结构
    'SubtitleEffectType',
    'SubtitlePosition',
    'SubtitleStyle',
    'SubtitleSegment',
    'PRESET_STYLES',
    'get_preset_style',
    'CaptionTemplate',
    'CAPTION_TEMPLATES',
    'get_caption_template',

    # 渲染器
    'SubtitleRenderer',
    'SubtitleConfig',
    'FontManager',
    'render_subtitles_to_video',

    # SRT解析
    'parse_srt_file',
    'parse_srt_string',
    'parse_srt_timestamp',
    'parse_word_timestamps',
    'merge_short_segments',

    # API客户端
    'SRTServerClient',
    'TranscriptionResult',
    'transcribe_audio_to_srt',
    'transcribe_video_to_subtitles',

    # 版本
    '__version__'
]


def get_available_effects() -> list:
    """获取所有可用的字幕特效类型"""
    return [e.value for e in SubtitleEffectType]


def get_available_styles() -> list:
    """获取所有可用的预设样式"""
    return list(PRESET_STYLES.keys())
