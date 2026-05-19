"""
SRT文件解析器 (SRT Parser)
===========================

解析SRT字幕文件，转换为SubtitleSegment列表
支持标准SRT格式和扩展格式（带word_timestamps）
"""

import re
import os
from typing import List, Optional, Dict, Any
from dataclasses import dataclass

from .subtitle_effects import (
    SubtitleEffectType, SubtitlePosition, SubtitleStyle,
    SubtitleSegment, PRESET_STYLES
)

try:
    from y_utils.logger import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("srt_parser")


def parse_srt_timestamp(timestamp: str) -> float:
    """
    解析SRT时间戳格式

    Args:
        timestamp: SRT时间戳字符串，如 "00:01:23,456"

    Returns:
        秒数（浮点数）
    """
    # 支持逗号和点作为毫秒分隔符
    timestamp = timestamp.replace(',', '.')

    parts = timestamp.strip().split(':')
    if len(parts) == 3:
        hours = int(parts[0])
        minutes = int(parts[1])
        seconds = float(parts[2])
        return hours * 3600 + minutes * 60 + seconds
    elif len(parts) == 2:
        minutes = int(parts[0])
        seconds = float(parts[1])
        return minutes * 60 + seconds
    else:
        return float(timestamp)


def parse_srt_file(
    srt_path: str,
    effect_type: SubtitleEffectType = SubtitleEffectType.OUTLINE,
    style_name: str = "douyin_white",
    position: SubtitlePosition = SubtitlePosition.BOTTOM
) -> List[SubtitleSegment]:
    """
    解析SRT文件为SubtitleSegment列表

    Args:
        srt_path: SRT文件路径
        effect_type: 默认特效类型
        style_name: 默认样式名称
        position: 默认位置

    Returns:
        SubtitleSegment列表
    """
    if not os.path.exists(srt_path):
        logger.error(f"SRT文件不存在: {srt_path}")
        return []

    segments = []
    style = PRESET_STYLES.get(style_name, SubtitleStyle())

    try:
        with open(srt_path, 'r', encoding='utf-8-sig') as f:
            content = f.read()
    except UnicodeDecodeError:
        try:
            with open(srt_path, 'r', encoding='gbk') as f:
                content = f.read()
        except:
            logger.error(f"无法读取SRT文件: {srt_path}")
            return []

    # SRT格式：序号 -> 时间戳 -> 文本 -> 空行
    # 正则匹配SRT块
    pattern = r'(\d+)\s*\n(\d{1,2}:\d{2}:\d{2}[,\.]\d{3})\s*-->\s*(\d{1,2}:\d{2}:\d{2}[,\.]\d{3})\s*\n(.*?)(?=\n\n|\n\d+\s*\n|\Z)'

    matches = re.findall(pattern, content, re.DOTALL)

    for match in matches:
        index = int(match[0])
        start_time = parse_srt_timestamp(match[1])
        end_time = parse_srt_timestamp(match[2])
        text = match[3].strip()

        # 移除HTML标签
        text = re.sub(r'<[^>]+>', '', text)
        # 处理多行文本
        text = text.replace('\n', ' ')

        if text:
            segment = SubtitleSegment(
                text=text,
                start_time=start_time,
                end_time=end_time,
                effect_type=effect_type,
                position=position,
                style=style
            )
            segments.append(segment)

    logger.info(f"[SRT解析] 从 {srt_path} 解析了 {len(segments)} 条字幕")
    return segments


def parse_srt_string(
    srt_content: str,
    effect_type: SubtitleEffectType = SubtitleEffectType.OUTLINE,
    style_name: str = "douyin_white",
    position: SubtitlePosition = SubtitlePosition.BOTTOM
) -> List[SubtitleSegment]:
    """
    解析SRT字符串内容

    Args:
        srt_content: SRT格式字符串
        effect_type: 默认特效类型
        style_name: 默认样式名称
        position: 默认位置

    Returns:
        SubtitleSegment列表
    """
    segments = []
    style = PRESET_STYLES.get(style_name, SubtitleStyle())

    pattern = r'(\d+)\s*\n(\d{1,2}:\d{2}:\d{2}[,\.]\d{3})\s*-->\s*(\d{1,2}:\d{2}:\d{2}[,\.]\d{3})\s*\n(.*?)(?=\n\n|\n\d+\s*\n|\Z)'

    matches = re.findall(pattern, srt_content, re.DOTALL)

    for match in matches:
        start_time = parse_srt_timestamp(match[1])
        end_time = parse_srt_timestamp(match[2])
        text = match[3].strip()

        text = re.sub(r'<[^>]+>', '', text)
        text = text.replace('\n', ' ')

        if text:
            segment = SubtitleSegment(
                text=text,
                start_time=start_time,
                end_time=end_time,
                effect_type=effect_type,
                position=position,
                style=style
            )
            segments.append(segment)

    return segments


def parse_word_timestamps(
    word_data: List[Dict[str, Any]],
    effect_type: SubtitleEffectType = SubtitleEffectType.KARAOKE,
    style_name: str = "douyin_yellow"
) -> List[SubtitleSegment]:
    """
    解析单词级时间戳数据（用于卡拉OK效果）

    Args:
        word_data: 单词时间戳列表，格式如：
            [{"word": "你好", "start": 0.0, "end": 0.5}, ...]
        effect_type: 特效类型（默认卡拉OK）
        style_name: 样式名称

    Returns:
        SubtitleSegment列表（每个segment包含word_timestamps参数）
    """
    if not word_data:
        return []

    style = PRESET_STYLES.get(style_name, SubtitleStyle())

    # 将单词按句子分组（根据标点符号或时间间隔）
    sentences = []
    current_sentence = []

    for i, word in enumerate(word_data):
        current_sentence.append(word)

        # 检测句子结束
        text = word.get('word', '')
        is_end = any(text.endswith(p) for p in ['。', '！', '？', '.', '!', '?', '，', ','])

        # 或者与下一个单词间隔超过1秒
        if i < len(word_data) - 1:
            gap = word_data[i + 1].get('start', 0) - word.get('end', 0)
            is_end = is_end or gap > 1.0
        else:
            is_end = True

        if is_end and current_sentence:
            sentences.append(current_sentence)
            current_sentence = []

    # 为每个句子创建segment
    segments = []
    for sentence in sentences:
        if not sentence:
            continue

        text = ''.join(w.get('word', '') for w in sentence)
        start_time = sentence[0].get('start', 0)
        end_time = sentence[-1].get('end', start_time + 1)

        segment = SubtitleSegment(
            text=text,
            start_time=start_time,
            end_time=end_time,
            effect_type=effect_type,
            style=style,
            params={'word_timestamps': sentence}
        )
        segments.append(segment)

    logger.info(f"[词级时间戳] 解析了 {len(segments)} 个句子段落")
    return segments


def merge_short_segments(
    segments: List[SubtitleSegment],
    min_duration: float = 0.5,
    max_gap: float = 0.3
) -> List[SubtitleSegment]:
    """
    合并过短的字幕段落

    Args:
        segments: 字幕段落列表
        min_duration: 最小时长（秒）
        max_gap: 可合并的最大间隔（秒）

    Returns:
        合并后的段落列表
    """
    if not segments:
        return []

    merged = []
    current = segments[0]

    for next_seg in segments[1:]:
        gap = next_seg.start_time - current.end_time
        current_duration = current.duration

        # 如果当前段落太短，且与下一段间隔不大，则合并
        if current_duration < min_duration and gap <= max_gap:
            # 合并文本
            current = SubtitleSegment(
                text=current.text + ' ' + next_seg.text,
                start_time=current.start_time,
                end_time=next_seg.end_time,
                effect_type=current.effect_type,
                position=current.position,
                style=current.style
            )
        else:
            merged.append(current)
            current = next_seg

    merged.append(current)
    return merged
