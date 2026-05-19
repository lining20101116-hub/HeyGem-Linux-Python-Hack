# -*- coding: utf-8 -*-
"""
CapCut草稿解析器
===============

解析和修改CapCut的draft_content.json文件。

CapCut草稿文件结构:
- draft_content.json: 主要内容文件
- draft_meta_info.json: 元信息文件
- Resources/: 素材资源目录
"""

import json
import os
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass, field

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


@dataclass
class TextSegment:
    """文本片段数据结构"""
    track_index: int
    segment_index: int
    text: str
    start_time: int  # 微秒
    end_time: int
    path: List[Union[str, int]]  # JSON路径


@dataclass
class VideoSegment:
    """视频片段数据结构"""
    track_index: int
    segment_index: int
    material_id: str  # 素材ID
    source_path: str  # 素材路径
    start_time: int
    end_time: int
    path: List[Union[str, int]]  # JSON路径


@dataclass
class AudioSegment:
    """音频片段数据结构"""
    track_index: int
    segment_index: int
    material_id: str
    source_path: str
    start_time: int
    end_time: int
    path: List[Union[str, int]]


class DraftParser:
    """
    CapCut草稿解析器

    负责解析和修改draft_content.json文件，提供以下功能：
    - 加载和保存草稿文件
    - 查找文本、视频、音频片段
    - 替换文本内容
    - 替换素材路径
    """

    def __init__(self, draft_dir: str):
        """
        初始化解析器

        参数:
            draft_dir: CapCut草稿目录路径
        """
        self.draft_dir = draft_dir
        self.draft_file = os.path.join(draft_dir, "draft_content.json")
        self.meta_file = os.path.join(draft_dir, "draft_meta_info.json")
        self.data: Dict = {}
        self.meta: Dict = {}

    def load(self) -> bool:
        """
        加载草稿文件

        返回:
            bool: 是否成功加载
        """
        if not os.path.exists(self.draft_file):
            logger.error(f"[CapCut] 草稿文件不存在: {self.draft_file}")
            return False

        try:
            with open(self.draft_file, 'r', encoding='utf-8') as f:
                self.data = json.load(f)
            logger.info(f"[CapCut] 成功加载草稿文件: {self.draft_file}")

            # 尝试加载元信息
            if os.path.exists(self.meta_file):
                with open(self.meta_file, 'r', encoding='utf-8') as f:
                    self.meta = json.load(f)
                logger.info(f"[CapCut] 成功加载元信息文件")

            return True
        except json.JSONDecodeError as e:
            logger.error(f"[CapCut] 草稿文件JSON解析失败: {e}")
            return False
        except Exception as e:
            logger.error(f"[CapCut] 加载草稿文件失败: {e}")
            return False

    def save(self, output_dir: str = None) -> str:
        """
        保存草稿文件

        参数:
            output_dir: 输出目录，默认为原目录

        返回:
            str: 保存的文件路径
        """
        target_dir = output_dir or self.draft_dir
        os.makedirs(target_dir, exist_ok=True)

        output_file = os.path.join(target_dir, "draft_content.json")
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

        logger.info(f"[CapCut] 草稿文件已保存: {output_file}")
        return output_file

    def find_text_segments(self) -> List[TextSegment]:
        """
        查找所有文本片段

        返回:
            List[TextSegment]: 文本片段列表
        """
        segments = []
        tracks = self.data.get("tracks", [])

        for t_idx, track in enumerate(tracks):
            track_type = track.get("type", "")
            if track_type != "text":
                continue

            for s_idx, seg in enumerate(track.get("segments", [])):
                # 获取文本内容（CapCut的文本存储在多个可能的位置）
                text = self._extract_text_content(seg)
                if not text:
                    continue

                # 获取时间范围
                timerange = seg.get("target_timerange", {})
                start_time = timerange.get("start", 0)
                duration = timerange.get("duration", 0)

                segments.append(TextSegment(
                    track_index=t_idx,
                    segment_index=s_idx,
                    text=text,
                    start_time=start_time,
                    end_time=start_time + duration,
                    path=self._get_text_path(t_idx, s_idx, seg)
                ))

        logger.info(f"[CapCut] 找到 {len(segments)} 个文本片段")
        return segments

    def _extract_text_content(self, segment: Dict) -> Optional[str]:
        """
        提取片段中的文本内容

        CapCut存储文本的几种方式:
        1. segment.content.text
        2. segment.material_id -> materials.texts[id].content
        3. segment.extra_material_refs -> 引用的文本素材
        """
        # 方式1: 直接在content中
        content = segment.get("content", {})
        if isinstance(content, dict) and "text" in content:
            return content.get("text", "")

        # 方式2: 通过material_id查找
        material_id = segment.get("material_id", "")
        if material_id:
            text_material = self._find_text_material(material_id)
            if text_material:
                return text_material.get("content", "")

        return None

    def _find_text_material(self, material_id: str) -> Optional[Dict]:
        """通过ID查找文本素材"""
        texts = self.data.get("materials", {}).get("texts", [])
        for text in texts:
            if text.get("id") == material_id:
                return text
        return None

    def _get_text_path(self, track_idx: int, seg_idx: int, segment: Dict) -> List[Union[str, int]]:
        """获取文本内容的JSON路径"""
        # 默认路径
        path = ["tracks", track_idx, "segments", seg_idx, "content", "text"]

        # 检查是否通过material_id引用
        material_id = segment.get("material_id", "")
        if material_id:
            texts = self.data.get("materials", {}).get("texts", [])
            for i, text in enumerate(texts):
                if text.get("id") == material_id:
                    return ["materials", "texts", i, "content"]

        return path

    def find_video_segments(self) -> List[VideoSegment]:
        """
        查找所有视频片段

        返回:
            List[VideoSegment]: 视频片段列表
        """
        segments = []
        tracks = self.data.get("tracks", [])

        for t_idx, track in enumerate(tracks):
            track_type = track.get("type", "")
            if track_type != "video":
                continue

            for s_idx, seg in enumerate(track.get("segments", [])):
                material_id = seg.get("material_id", "")
                if not material_id:
                    continue

                # 查找对应的视频素材
                video_material = self._find_video_material(material_id)
                if not video_material:
                    continue

                source_path = video_material.get("path", "")
                timerange = seg.get("target_timerange", {})
                start_time = timerange.get("start", 0)
                duration = timerange.get("duration", 0)

                segments.append(VideoSegment(
                    track_index=t_idx,
                    segment_index=s_idx,
                    material_id=material_id,
                    source_path=source_path,
                    start_time=start_time,
                    end_time=start_time + duration,
                    path=self._get_video_material_path(material_id)
                ))

        logger.info(f"[CapCut] 找到 {len(segments)} 个视频片段")
        return segments

    def _find_video_material(self, material_id: str) -> Optional[Dict]:
        """通过ID查找视频素材"""
        videos = self.data.get("materials", {}).get("videos", [])
        for video in videos:
            if video.get("id") == material_id:
                return video
        return None

    def _get_video_material_path(self, material_id: str) -> List[Union[str, int]]:
        """获取视频素材的JSON路径"""
        videos = self.data.get("materials", {}).get("videos", [])
        for i, video in enumerate(videos):
            if video.get("id") == material_id:
                return ["materials", "videos", i, "path"]
        return []

    def find_audio_segments(self) -> List[AudioSegment]:
        """
        查找所有音频片段

        返回:
            List[AudioSegment]: 音频片段列表
        """
        segments = []
        tracks = self.data.get("tracks", [])

        for t_idx, track in enumerate(tracks):
            track_type = track.get("type", "")
            if track_type != "audio":
                continue

            for s_idx, seg in enumerate(track.get("segments", [])):
                material_id = seg.get("material_id", "")
                if not material_id:
                    continue

                audio_material = self._find_audio_material(material_id)
                if not audio_material:
                    continue

                source_path = audio_material.get("path", "")
                timerange = seg.get("target_timerange", {})
                start_time = timerange.get("start", 0)
                duration = timerange.get("duration", 0)

                segments.append(AudioSegment(
                    track_index=t_idx,
                    segment_index=s_idx,
                    material_id=material_id,
                    source_path=source_path,
                    start_time=start_time,
                    end_time=start_time + duration,
                    path=self._get_audio_material_path(material_id)
                ))

        logger.info(f"[CapCut] 找到 {len(segments)} 个音频片段")
        return segments

    def _find_audio_material(self, material_id: str) -> Optional[Dict]:
        """通过ID查找音频素材"""
        audios = self.data.get("materials", {}).get("audios", [])
        for audio in audios:
            if audio.get("id") == material_id:
                return audio
        return None

    def _get_audio_material_path(self, material_id: str) -> List[Union[str, int]]:
        """获取音频素材的JSON路径"""
        audios = self.data.get("materials", {}).get("audios", [])
        for i, audio in enumerate(audios):
            if audio.get("id") == material_id:
                return ["materials", "audios", i, "path"]
        return []

    def replace_text(self, segment: TextSegment, new_text: str) -> bool:
        """
        替换文本内容（保留样式）

        参数:
            segment: 文本片段
            new_text: 新的文本内容

        返回:
            bool: 是否成功替换
        """
        try:
            obj = self.data
            for key in segment.path[:-1]:
                obj = obj[key]
            obj[segment.path[-1]] = new_text
            logger.info(f"[CapCut] 文本替换成功: '{segment.text}' -> '{new_text}'")
            return True
        except (KeyError, IndexError, TypeError) as e:
            logger.error(f"[CapCut] 文本替换失败: {e}")
            return False

    def replace_video_path(self, segment: VideoSegment, new_path: str) -> bool:
        """
        替换视频素材路径

        参数:
            segment: 视频片段
            new_path: 新的视频路径

        返回:
            bool: 是否成功替换
        """
        if not segment.path:
            logger.error(f"[CapCut] 视频替换失败: 路径为空")
            return False

        try:
            obj = self.data
            for key in segment.path[:-1]:
                obj = obj[key]
            obj[segment.path[-1]] = new_path
            logger.info(f"[CapCut] 视频路径替换成功: '{segment.source_path}' -> '{new_path}'")
            return True
        except (KeyError, IndexError, TypeError) as e:
            logger.error(f"[CapCut] 视频路径替换失败: {e}")
            return False

    def replace_audio_path(self, segment: AudioSegment, new_path: str) -> bool:
        """
        替换音频素材路径

        参数:
            segment: 音频片段
            new_path: 新的音频路径

        返回:
            bool: 是否成功替换
        """
        if not segment.path:
            logger.error(f"[CapCut] 音频替换失败: 路径为空")
            return False

        try:
            obj = self.data
            for key in segment.path[:-1]:
                obj = obj[key]
            obj[segment.path[-1]] = new_path
            logger.info(f"[CapCut] 音频路径替换成功: '{segment.source_path}' -> '{new_path}'")
            return True
        except (KeyError, IndexError, TypeError) as e:
            logger.error(f"[CapCut] 音频路径替换失败: {e}")
            return False

    def get_draft_info(self) -> Dict[str, Any]:
        """
        获取草稿基本信息

        返回:
            Dict: 草稿信息
        """
        return {
            "name": self.meta.get("draft_name", "Unknown"),
            "id": self.meta.get("draft_id", ""),
            "tracks_count": len(self.data.get("tracks", [])),
            "text_segments": len(self.find_text_segments()),
            "video_segments": len(self.find_video_segments()),
            "audio_segments": len(self.find_audio_segments()),
        }
