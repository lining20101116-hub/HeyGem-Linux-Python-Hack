# -*- coding: utf-8 -*-
"""
CapCut模板模块
=============

提供CapCut草稿文件的解析、占位符替换和模板管理功能。

核心组件:
- DraftParser: 草稿文件解析器
- PlaceholderReplacer: 占位符替换引擎
- TemplateManager: 模板管理器
- task_processor: 任务处理器

使用示例:
    from capcut_template import (
        DraftParser, PlaceholderReplacer, TemplateManager,
        submit_capcut_task
    )

    # 验证模板
    manager = TemplateManager()
    valid, msg, placeholders = manager.validate_template("/path/to/draft")

    # 复制并填充模板
    if valid:
        new_draft = manager.duplicate_template("/path/to/draft", "新项目")
        parser = DraftParser(new_draft)
        parser.load()

        replacer = PlaceholderReplacer(parser)
        replacer.replace_by_mapping({
            "TITLE": "视频标题",
            "SUBTITLE_1": "字幕内容"
        })
        parser.save()
"""

from .draft_parser import DraftParser, TextSegment, VideoSegment
from .placeholder_replacer import PlaceholderReplacer
from .template_manager import TemplateManager
from .task_processor import (
    process_capcut_task,
    submit_capcut_task,
    capcut_executor
)

__version__ = "1.0.0"

__all__ = [
    # 解析器
    'DraftParser',
    'TextSegment',
    'VideoSegment',

    # 替换器
    'PlaceholderReplacer',

    # 管理器
    'TemplateManager',

    # 任务处理
    'process_capcut_task',
    'submit_capcut_task',
    'capcut_executor',

    # 版本
    '__version__'
]
