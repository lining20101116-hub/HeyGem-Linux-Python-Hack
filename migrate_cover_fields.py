#!/usr/bin/env python3
"""
数据库迁移脚本：添加封面相关字段
"""

import sys
sys.path.insert(0, '.')

from database import engine
from sqlalchemy import text

def migrate():
    """执行数据库迁移"""

    migrations = [
        # GroupedTask 表添加封面字段
        """ALTER TABLE grouped_tasks
           ADD COLUMN cover_enabled ENUM('true', 'false') NOT NULL DEFAULT 'false'""",
        """ALTER TABLE grouped_tasks
           ADD COLUMN cover_title VARCHAR(200) DEFAULT NULL""",
        """ALTER TABLE grouped_tasks
           ADD COLUMN cover_position VARCHAR(20) NOT NULL DEFAULT 'center'""",
        """ALTER TABLE grouped_tasks
           ADD COLUMN cover_duration VARCHAR(10) NOT NULL DEFAULT '2.0'""",
        """ALTER TABLE grouped_tasks
           ADD COLUMN cover_image_path VARCHAR(500) DEFAULT NULL""",

        # GroupedMixVideo 表添加封面字段
        """ALTER TABLE grouped_mix_videos
           ADD COLUMN cover_enabled ENUM('true', 'false') NOT NULL DEFAULT 'false'""",
        """ALTER TABLE grouped_mix_videos
           ADD COLUMN cover_title VARCHAR(200) DEFAULT NULL""",
        """ALTER TABLE grouped_mix_videos
           ADD COLUMN cover_position VARCHAR(20) NOT NULL DEFAULT 'center'""",
        """ALTER TABLE grouped_mix_videos
           ADD COLUMN cover_duration VARCHAR(10) NOT NULL DEFAULT '2.0'""",
        """ALTER TABLE grouped_mix_videos
           ADD COLUMN cover_image_path VARCHAR(500) DEFAULT NULL""",
    ]

    with engine.connect() as conn:
        for sql in migrations:
            try:
                conn.execute(text(sql))
                conn.commit()
                print(f"✓ 执行成功: {sql[:50]}...")
            except Exception as e:
                if "Duplicate column name" in str(e):
                    print(f"- 字段已存在，跳过: {sql[:50]}...")
                else:
                    print(f"✗ 执行失败: {e}")

    print("\n迁移完成!")


if __name__ == '__main__':
    migrate()
