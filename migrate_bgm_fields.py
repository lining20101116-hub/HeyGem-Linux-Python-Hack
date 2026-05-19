#!/usr/bin/env python3
"""
数据库迁移脚本：为GroupedTask表添加BGM相关字段
"""

import sys
sys.path.insert(0, '.')

from database import engine
from sqlalchemy import text

def migrate():
    """执行数据库迁移"""

    migrations = [
        # GroupedTask 表添加BGM字段
        """ALTER TABLE grouped_tasks
           ADD COLUMN bgm_enabled ENUM('true', 'false') NOT NULL DEFAULT 'false'""",
        """ALTER TABLE grouped_tasks
           ADD COLUMN bgm_path VARCHAR(500) DEFAULT NULL""",
        """ALTER TABLE grouped_tasks
           ADD COLUMN bgm_volume VARCHAR(10) NOT NULL DEFAULT '0.20'""",
        """ALTER TABLE grouped_tasks
           ADD COLUMN bgm_fade_in VARCHAR(10) NOT NULL DEFAULT '1.5'""",
        """ALTER TABLE grouped_tasks
           ADD COLUMN bgm_fade_out VARCHAR(10) NOT NULL DEFAULT '2.5'""",
        """ALTER TABLE grouped_tasks
           ADD COLUMN bgm_smart_duck ENUM('true', 'false') NOT NULL DEFAULT 'false'""",
    ]

    with engine.connect() as conn:
        for sql in migrations:
            try:
                conn.execute(text(sql))
                conn.commit()
                print(f"✓ 执行成功: {sql[:60]}...")
            except Exception as e:
                if "Duplicate column name" in str(e):
                    print(f"- 字段已存在，跳过: {sql[:60]}...")
                else:
                    print(f"✗ 执行失败: {e}")

    print("\n迁移完成!")


if __name__ == '__main__':
    migrate()
