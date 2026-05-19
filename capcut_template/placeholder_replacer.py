# -*- coding: utf-8 -*-
"""
占位符替换引擎
=============

识别和替换CapCut草稿中的占位符。

支持的占位符格式:
- {{TYPE}}: 如 {{TITLE}}, {{BGM}}
- {{TYPE_N}}: 如 {{VIDEO_1}}, {{SUBTITLE_2}}
- 自定义占位符: {{PRODUCT_NAME}}, {{SLOGAN}}
"""

import re
from typing import Dict, List, Tuple, Optional, Set
from .draft_parser import DraftParser, TextSegment, VideoSegment, AudioSegment

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


class PlaceholderReplacer:
    """
    占位符替换器

    负责扫描模板中的占位符并执行替换操作。
    """

    # 占位符正则模式：{{TYPE_N}} 或 {{TYPE}}
    # 支持: {{TITLE}}, {{VIDEO_1}}, {{SUBTITLE_2}}, {{PRODUCT_NAME}}
    PLACEHOLDER_PATTERN = re.compile(r'\{\{(\w+)(?:_(\d+))?\}\}')

    def __init__(self, parser: DraftParser):
        """
        初始化替换器

        参数:
            parser: DraftParser实例
        """
        self.parser = parser

    def scan_placeholders(self) -> Dict[str, List[TextSegment]]:
        """
        扫描模板中的所有占位符

        返回:
            Dict[str, List[TextSegment]]: 占位符到片段列表的映射
            例如: {"TITLE_1": [TextSegment], "SUBTITLE_1": [TextSegment, TextSegment]}
        """
        placeholders: Dict[str, List[TextSegment]] = {}

        for segment in self.parser.find_text_segments():
            text = segment.text.strip()
            match = self.PLACEHOLDER_PATTERN.match(text)

            if match:
                placeholder_type = match.group(1)
                index = match.group(2) or "1"
                key = f"{placeholder_type}_{index}"

                if key not in placeholders:
                    placeholders[key] = []
                placeholders[key].append(segment)
                logger.debug(f"[CapCut] 发现占位符: {text} -> {key}")

        logger.info(f"[CapCut] 共扫描到 {len(placeholders)} 种占位符")
        return placeholders

    def scan_video_placeholders(self) -> Dict[str, List[VideoSegment]]:
        """
        扫描视频素材中的占位符（通过文件名识别）

        视频占位符通常通过文件名识别:
        - {{VIDEO_1}}.mp4
        - placeholder_video_1.mp4
        - _VIDEO_1_.mp4

        返回:
            Dict[str, List[VideoSegment]]: 占位符到视频片段的映射
        """
        placeholders: Dict[str, List[VideoSegment]] = {}
        video_placeholder_pattern = re.compile(r'(?:\{\{)?(?:placeholder_)?(?:_)?(\w+)(?:_(\d+))?(?:_)?(?:\}\})?\.(?:mp4|mov|avi|mkv)$', re.IGNORECASE)

        for segment in self.parser.find_video_segments():
            source_path = segment.source_path
            filename = source_path.split('/')[-1].split('\\')[-1]

            match = video_placeholder_pattern.match(filename)
            if match:
                placeholder_type = match.group(1).upper()
                index = match.group(2) or "1"

                # 只识别VIDEO类型的占位符
                if placeholder_type == "VIDEO":
                    key = f"VIDEO_{index}"
                    if key not in placeholders:
                        placeholders[key] = []
                    placeholders[key].append(segment)
                    logger.debug(f"[CapCut] 发现视频占位符: {filename} -> {key}")

        logger.info(f"[CapCut] 共扫描到 {len(placeholders)} 种视频占位符")
        return placeholders

    def get_all_placeholder_keys(self) -> Set[str]:
        """
        获取所有占位符的键名

        返回:
            Set[str]: 占位符键名集合
        """
        text_keys = set(self.scan_placeholders().keys())
        video_keys = set(self.scan_video_placeholders().keys())
        return text_keys | video_keys

    def replace_by_mapping(self, mapping: Dict[str, str]) -> Tuple[int, List[str]]:
        """
        按映射表替换文本占位符

        参数:
            mapping: 占位符到新值的映射
                     例如: {"TITLE": "新标题", "SUBTITLE_1": "字幕内容"}

        返回:
            Tuple[int, List[str]]: (成功替换数, 未找到的占位符列表)
        """
        replaced = 0
        not_found: List[str] = []

        for segment in self.parser.find_text_segments():
            original = segment.text.strip()
            match = self.PLACEHOLDER_PATTERN.match(original)

            if not match:
                continue

            placeholder_type = match.group(1)
            index = match.group(2) or "1"

            # 尝试多种key格式查找
            possible_keys = [
                f"{placeholder_type}_{index}",  # TITLE_1
                placeholder_type,                # TITLE
                original,                        # {{TITLE}}
                f"{{{{{placeholder_type}_{index}}}}}",  # {{TITLE_1}}
                f"{{{{{placeholder_type}}}}}"    # {{TITLE}}
            ]

            new_value = None
            for key in possible_keys:
                if key in mapping:
                    new_value = mapping[key]
                    break

            if new_value is not None:
                if self.parser.replace_text(segment, new_value):
                    replaced += 1
            else:
                if original not in not_found:
                    not_found.append(original)

        logger.info(f"[CapCut] 文本替换完成: 成功 {replaced} 个, 未找到 {len(not_found)} 个")
        return replaced, not_found

    def replace_video_by_mapping(self, mapping: Dict[str, str]) -> Tuple[int, List[str]]:
        """
        按映射表替换视频素材

        参数:
            mapping: 占位符到视频路径的映射
                     例如: {"VIDEO_1": "/path/to/video.mp4"}

        返回:
            Tuple[int, List[str]]: (成功替换数, 未找到的占位符列表)
        """
        replaced = 0
        not_found: List[str] = []

        video_placeholders = self.scan_video_placeholders()

        for key, segments in video_placeholders.items():
            if key in mapping:
                new_path = mapping[key]
                for segment in segments:
                    if self.parser.replace_video_path(segment, new_path):
                        replaced += 1
            else:
                not_found.append(key)

        logger.info(f"[CapCut] 视频替换完成: 成功 {replaced} 个, 未找到 {len(not_found)} 个")
        return replaced, not_found

    def replace_audio_by_path(self, new_bgm_path: str) -> bool:
        """
        替换BGM音频

        查找并替换第一个音频轨道的音频文件。

        参数:
            new_bgm_path: 新的BGM文件路径

        返回:
            bool: 是否成功替换
        """
        audio_segments = self.parser.find_audio_segments()
        if not audio_segments:
            logger.warning("[CapCut] 未找到音频片段，无法替换BGM")
            return False

        # 替换第一个音频（通常是BGM）
        segment = audio_segments[0]
        return self.parser.replace_audio_path(segment, new_bgm_path)

    def replace_all(self, mapping: Dict[str, str]) -> Dict[str, any]:
        """
        执行所有类型的替换

        参数:
            mapping: 统一的映射表，包含文本和视频占位符
                     例如: {
                         "TITLE": "新标题",
                         "VIDEO_1": "/path/to/video.mp4",
                         "BGM_PATH": "/path/to/bgm.mp3"
                     }

        返回:
            Dict: 替换结果统计
        """
        result = {
            "text_replaced": 0,
            "text_not_found": [],
            "video_replaced": 0,
            "video_not_found": [],
            "bgm_replaced": False
        }

        # 文本替换
        text_replaced, text_not_found = self.replace_by_mapping(mapping)
        result["text_replaced"] = text_replaced
        result["text_not_found"] = text_not_found

        # 视频替换
        video_replaced, video_not_found = self.replace_video_by_mapping(mapping)
        result["video_replaced"] = video_replaced
        result["video_not_found"] = video_not_found

        # BGM替换
        if "BGM_PATH" in mapping or "BGM" in mapping:
            bgm_path = mapping.get("BGM_PATH") or mapping.get("BGM")
            result["bgm_replaced"] = self.replace_audio_by_path(bgm_path)

        return result

    def validate_mapping(self, mapping: Dict[str, str]) -> Tuple[bool, List[str], List[str]]:
        """
        验证映射表是否覆盖所有必需的占位符

        参数:
            mapping: 占位符映射表

        返回:
            Tuple[bool, List[str], List[str]]: (是否完全覆盖, 缺失的占位符, 多余的占位符)
        """
        required_keys = self.get_all_placeholder_keys()
        provided_keys = set(mapping.keys())

        # 标准化键名
        normalized_required = set()
        for key in required_keys:
            normalized_required.add(key)
            # 添加无下标版本
            base = key.rsplit('_', 1)[0]
            if base != key:
                normalized_required.add(base)

        missing = []
        for key in required_keys:
            if key not in provided_keys:
                # 检查是否有无下标版本
                base = key.rsplit('_', 1)[0]
                if base not in provided_keys:
                    missing.append(key)

        extra = list(provided_keys - normalized_required - {"BGM_PATH", "BGM"})

        is_valid = len(missing) == 0
        return is_valid, missing, extra
