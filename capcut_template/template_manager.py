# -*- coding: utf-8 -*-
"""
CapCut模板管理器
===============

管理CapCut模板的验证、复制和元信息更新。

主要功能:
- 自动检测CapCut草稿目录
- 验证模板有效性
- 复制模板为新草稿
- 更新草稿元信息
"""

import os
import json
import shutil
import uuid
from typing import Dict, List, Tuple, Optional, Any
from datetime import datetime

from .draft_parser import DraftParser
from .placeholder_replacer import PlaceholderReplacer

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


class TemplateManager:
    """
    CapCut模板管理器

    负责模板的扫描、验证、复制等操作。
    """

    # 默认输出目录
    DEFAULT_OUTPUT_ROOT = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "result", "capcut_drafts"
    )

    def __init__(self, capcut_drafts_root: str = None):
        """
        初始化模板管理器

        参数:
            capcut_drafts_root: CapCut草稿根目录
                Windows默认: C:/Users/{user}/AppData/Local/CapCut/User Data/Projects/com.lveditor.draft
        """
        self.drafts_root = capcut_drafts_root or self._detect_capcut_drafts()
        if self.drafts_root:
            logger.info(f"[CapCut] 草稿根目录: {self.drafts_root}")
        else:
            logger.warning("[CapCut] 未检测到CapCut草稿目录")

    def _detect_capcut_drafts(self) -> Optional[str]:
        """
        自动检测CapCut草稿目录

        返回:
            str: 检测到的草稿目录路径，未找到返回None
        """
        user_home = os.path.expanduser("~")

        # CapCut 国际版可能的目录位置
        candidates = [
            # CapCut 国际版 Windows
            os.path.join(user_home, "AppData", "Local", "CapCut", "User Data", "Projects", "com.lveditor.draft"),
            # CapCut 另一个可能位置
            os.path.join(user_home, "Documents", "CapCut", "Projects"),
            # 剪映 Windows
            os.path.join(user_home, "AppData", "Local", "JianyingPro", "User Data", "Projects", "com.lveditor.draft"),
            # 剪映 另一个可能位置
            os.path.join(user_home, "Documents", "JianyingPro Drafts"),
        ]

        for path in candidates:
            if os.path.exists(path) and os.path.isdir(path):
                logger.debug(f"[CapCut] 检测到草稿目录: {path}")
                return path

        return None

    def list_available_drafts(self) -> List[Dict[str, Any]]:
        """
        列出所有可用的草稿

        返回:
            List[Dict]: 草稿信息列表
        """
        drafts = []

        if not self.drafts_root or not os.path.exists(self.drafts_root):
            return drafts

        for item in os.listdir(self.drafts_root):
            item_path = os.path.join(self.drafts_root, item)
            if not os.path.isdir(item_path):
                continue

            draft_file = os.path.join(item_path, "draft_content.json")
            meta_file = os.path.join(item_path, "draft_meta_info.json")

            if os.path.exists(draft_file):
                draft_info = {
                    "path": item_path,
                    "name": item,
                    "has_meta": os.path.exists(meta_file),
                    "modified_time": datetime.fromtimestamp(
                        os.path.getmtime(draft_file)
                    ).isoformat()
                }

                # 尝试读取元信息
                if os.path.exists(meta_file):
                    try:
                        with open(meta_file, 'r', encoding='utf-8') as f:
                            meta = json.load(f)
                            draft_info["name"] = meta.get("draft_name", item)
                            draft_info["draft_id"] = meta.get("draft_id", "")
                    except Exception:
                        pass

                drafts.append(draft_info)

        logger.info(f"[CapCut] 发现 {len(drafts)} 个草稿")
        return drafts

    def validate_template(self, template_path: str) -> Tuple[bool, str, Dict[str, List]]:
        """
        验证模板有效性

        检查:
        1. draft_content.json 是否存在
        2. 文件是否可解析
        3. 是否包含占位符

        参数:
            template_path: 模板草稿目录路径

        返回:
            Tuple[bool, str, Dict]: (是否有效, 错误/成功信息, 占位符字典)
        """
        # 检查路径存在
        if not os.path.exists(template_path):
            return False, f"路径不存在: {template_path}", {}

        if not os.path.isdir(template_path):
            return False, f"路径不是目录: {template_path}", {}

        # 检查draft_content.json
        draft_file = os.path.join(template_path, "draft_content.json")
        if not os.path.exists(draft_file):
            return False, "draft_content.json 文件不存在", {}

        try:
            # 加载并解析
            parser = DraftParser(template_path)
            if not parser.load():
                return False, "无法解析草稿文件", {}

            # 扫描占位符
            replacer = PlaceholderReplacer(parser)
            text_placeholders = replacer.scan_placeholders()
            video_placeholders = replacer.scan_video_placeholders()

            # 合并占位符信息
            all_placeholders = {
                "text": list(text_placeholders.keys()),
                "video": list(video_placeholders.keys()),
            }

            total_count = len(text_placeholders) + len(video_placeholders)

            if total_count == 0:
                return False, "未检测到占位符（如 {{TITLE}}, {{VIDEO_1}}）", {}

            # 获取草稿基本信息
            draft_info = parser.get_draft_info()

            msg = f"模板有效，检测到 {len(text_placeholders)} 个文本占位符，{len(video_placeholders)} 个视频占位符"
            logger.info(f"[CapCut] {msg}")

            return True, msg, {
                "text_placeholders": text_placeholders,
                "video_placeholders": video_placeholders,
                "summary": all_placeholders,
                "draft_info": draft_info
            }

        except json.JSONDecodeError as e:
            return False, f"JSON解析错误: {str(e)}", {}
        except Exception as e:
            logger.error(f"[CapCut] 验证模板失败: {e}")
            return False, f"解析错误: {str(e)}", {}

    def duplicate_template(
        self,
        source_path: str,
        new_name: str,
        output_root: str = None
    ) -> Tuple[bool, str, str]:
        """
        复制模板为新草稿

        参数:
            source_path: 源模板路径
            new_name: 新草稿名称
            output_root: 输出根目录（默认为 result/capcut_drafts）

        返回:
            Tuple[bool, str, str]: (是否成功, 消息, 新草稿路径)
        """
        # 验证源路径
        if not os.path.exists(source_path):
            return False, f"源模板不存在: {source_path}", ""

        # 确定输出目录
        output_root = output_root or self.DEFAULT_OUTPUT_ROOT
        os.makedirs(output_root, exist_ok=True)

        # 生成唯一目录名（避免冲突）
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = self._sanitize_filename(new_name)
        new_dir_name = f"{safe_name}_{timestamp}"
        new_draft_path = os.path.join(output_root, new_dir_name)

        try:
            # 复制整个目录
            shutil.copytree(source_path, new_draft_path)
            logger.info(f"[CapCut] 复制模板到: {new_draft_path}")

            # 更新元信息
            self._update_draft_meta(new_draft_path, new_name)

            return True, "模板复制成功", new_draft_path

        except Exception as e:
            # 清理失败的复制
            if os.path.exists(new_draft_path):
                try:
                    shutil.rmtree(new_draft_path)
                except Exception:
                    pass

            logger.error(f"[CapCut] 复制模板失败: {e}")
            return False, f"复制失败: {str(e)}", ""

    def _update_draft_meta(self, draft_dir: str, new_name: str) -> bool:
        """
        更新草稿元信息

        参数:
            draft_dir: 草稿目录
            new_name: 新名称

        返回:
            bool: 是否成功更新
        """
        meta_file = os.path.join(draft_dir, "draft_meta_info.json")

        try:
            # 读取现有元信息或创建新的
            if os.path.exists(meta_file):
                with open(meta_file, 'r', encoding='utf-8') as f:
                    meta = json.load(f)
            else:
                meta = {}

            # 更新关键字段
            meta["draft_name"] = new_name
            meta["draft_id"] = str(uuid.uuid4())
            meta["tm_draft_create"] = int(datetime.now().timestamp() * 1000000)
            meta["tm_draft_modified"] = meta["tm_draft_create"]

            # 保存
            with open(meta_file, 'w', encoding='utf-8') as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)

            logger.debug(f"[CapCut] 更新元信息: {new_name}")
            return True

        except Exception as e:
            logger.warning(f"[CapCut] 更新元信息失败: {e}")
            return False

    def _sanitize_filename(self, name: str) -> str:
        """
        清理文件名，移除不安全字符

        参数:
            name: 原始名称

        返回:
            str: 安全的文件名
        """
        # 移除或替换不安全字符
        unsafe_chars = '<>:"/\\|?*'
        result = name
        for char in unsafe_chars:
            result = result.replace(char, '_')

        # 移除前后空白
        result = result.strip()

        # 限制长度
        if len(result) > 100:
            result = result[:100]

        # 如果结果为空，使用默认名称
        if not result:
            result = "unnamed_template"

        return result

    def get_template_preview(self, template_path: str) -> Dict[str, Any]:
        """
        获取模板预览信息

        参数:
            template_path: 模板路径

        返回:
            Dict: 模板预览信息
        """
        preview = {
            "path": template_path,
            "valid": False,
            "name": "",
            "placeholders": {},
            "tracks_info": {},
            "error": None
        }

        try:
            parser = DraftParser(template_path)
            if not parser.load():
                preview["error"] = "无法加载草稿文件"
                return preview

            # 基本信息
            draft_info = parser.get_draft_info()
            preview["name"] = draft_info.get("name", "Unknown")
            preview["tracks_info"] = {
                "tracks_count": draft_info.get("tracks_count", 0),
                "text_segments": draft_info.get("text_segments", 0),
                "video_segments": draft_info.get("video_segments", 0),
                "audio_segments": draft_info.get("audio_segments", 0),
            }

            # 占位符
            replacer = PlaceholderReplacer(parser)
            preview["placeholders"] = {
                "text": list(replacer.scan_placeholders().keys()),
                "video": list(replacer.scan_video_placeholders().keys()),
            }

            preview["valid"] = True

        except Exception as e:
            preview["error"] = str(e)

        return preview

    def copy_resources(
        self,
        source_path: str,
        dest_path: str,
        resource_mapping: Dict[str, str]
    ) -> Tuple[int, List[str]]:
        """
        复制并更新资源文件

        用于将外部资源（如视频、图片）复制到草稿目录。

        参数:
            source_path: 草稿目录
            dest_path: 目标草稿目录
            resource_mapping: 资源映射 {占位符: 源文件路径}

        返回:
            Tuple[int, List[str]]: (成功复制数, 失败的资源列表)
        """
        copied = 0
        failed = []

        resources_dir = os.path.join(dest_path, "Resources")
        os.makedirs(resources_dir, exist_ok=True)

        for placeholder, source_file in resource_mapping.items():
            if not os.path.exists(source_file):
                failed.append(f"{placeholder}: 文件不存在 - {source_file}")
                continue

            try:
                # 获取文件名
                filename = os.path.basename(source_file)
                dest_file = os.path.join(resources_dir, filename)

                # 避免覆盖，添加序号
                if os.path.exists(dest_file):
                    base, ext = os.path.splitext(filename)
                    counter = 1
                    while os.path.exists(dest_file):
                        dest_file = os.path.join(resources_dir, f"{base}_{counter}{ext}")
                        counter += 1

                # 复制文件
                shutil.copy2(source_file, dest_file)
                copied += 1
                logger.debug(f"[CapCut] 复制资源: {source_file} -> {dest_file}")

            except Exception as e:
                failed.append(f"{placeholder}: {str(e)}")

        logger.info(f"[CapCut] 资源复制完成: 成功 {copied} 个, 失败 {len(failed)} 个")
        return copied, failed

    def clean_old_drafts(
        self,
        output_root: str = None,
        days_old: int = 7,
        dry_run: bool = True
    ) -> Tuple[int, List[str]]:
        """
        清理旧的生成草稿

        参数:
            output_root: 输出目录
            days_old: 清理多少天前的草稿
            dry_run: 是否只预览不实际删除

        返回:
            Tuple[int, List[str]]: (清理数量, 清理的路径列表)
        """
        output_root = output_root or self.DEFAULT_OUTPUT_ROOT
        if not os.path.exists(output_root):
            return 0, []

        cutoff_time = datetime.now().timestamp() - (days_old * 24 * 3600)
        to_clean = []

        for item in os.listdir(output_root):
            item_path = os.path.join(output_root, item)
            if not os.path.isdir(item_path):
                continue

            # 检查修改时间
            mtime = os.path.getmtime(item_path)
            if mtime < cutoff_time:
                to_clean.append(item_path)

        if not dry_run:
            for path in to_clean:
                try:
                    shutil.rmtree(path)
                    logger.info(f"[CapCut] 已清理: {path}")
                except Exception as e:
                    logger.warning(f"[CapCut] 清理失败: {path} - {e}")

        return len(to_clean), to_clean


def get_default_template_manager() -> TemplateManager:
    """
    获取默认模板管理器实例

    返回:
        TemplateManager: 模板管理器单例
    """
    if not hasattr(get_default_template_manager, '_instance'):
        get_default_template_manager._instance = TemplateManager()
    return get_default_template_manager._instance
