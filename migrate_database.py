#!/usr/bin/env python3
"""
数据库迁移脚本
添加新的列到现有表中
"""

import sys
import configparser
import pymysql
try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

def migrate_database():
    """执行数据库迁移"""
    try:
        # 读取配置
        config = configparser.ConfigParser()
        config.read('config/config.ini')
        
        host = config.get('DATABASE', 'host')
        port = config.getint('DATABASE', 'port')
        user = config.get('DATABASE', 'user')
        password = config.get('DATABASE', 'password')
        database = config.get('DATABASE', 'name')
        
        # 连接数据库
        connection = pymysql.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=database,
            charset='utf8mb4'
        )
        
        try:
            with connection.cursor() as cursor:
                print("🔧 开始数据库迁移...")
                
                # 检查并添加 models.audio_file_path 列
                cursor.execute("""
                    SELECT COUNT(*) 
                    FROM information_schema.columns 
                    WHERE table_schema = %s 
                    AND table_name = 'models' 
                    AND column_name = 'audio_file_path'
                """, (database,))
                
                if cursor.fetchone()[0] == 0:
                    print("📝 添加 models.audio_file_path 列...")
                    cursor.execute("""
                        ALTER TABLE models 
                        ADD COLUMN audio_file_path VARCHAR(500) NULL 
                        AFTER model_name
                    """)
                    print("✅ models.audio_file_path 列添加成功")
                else:
                    print("ℹ️  models.audio_file_path 列已存在")
                
                # 检查并添加 tasks.model_uuid 列
                cursor.execute("""
                    SELECT COUNT(*)
                    FROM information_schema.columns
                    WHERE table_schema = %s
                    AND table_name = 'tasks'
                    AND column_name = 'model_uuid'
                """, (database,))

                if cursor.fetchone()[0] == 0:
                    print("📝 添加 tasks.model_uuid 列...")
                    cursor.execute("""
                        ALTER TABLE tasks
                        ADD COLUMN model_uuid CHAR(36) NULL
                        AFTER user_id
                    """)
                    print("✅ tasks.model_uuid 列添加成功")
                else:
                    print("ℹ️  tasks.model_uuid 列已存在")

                # 检查并添加 tasks.subtitle_option 列
                cursor.execute("""
                    SELECT COUNT(*)
                    FROM information_schema.columns
                    WHERE table_schema = %s
                    AND table_name = 'tasks'
                    AND column_name = 'subtitle_option'
                """, (database,))

                if cursor.fetchone()[0] == 0:
                    print("📝 添加 tasks.subtitle_option 列...")
                    cursor.execute("""
                        ALTER TABLE tasks
                        ADD COLUMN subtitle_option ENUM('无', '白', '黑') DEFAULT '无'
                        AFTER content
                    """)
                    print("✅ tasks.subtitle_option 列添加成功")
                else:
                    print("ℹ️  tasks.subtitle_option 列已存在")

                # 检查并添加 batch_processes.synthesis_started 列
                cursor.execute("""
                    SELECT COUNT(*)
                    FROM information_schema.columns
                    WHERE table_schema = %s
                    AND table_name = 'batch_processes'
                    AND column_name = 'synthesis_started'
                """, (database,))

                if cursor.fetchone()[0] == 0:
                    print("📝 添加 batch_processes.synthesis_started 列...")
                    cursor.execute("""
                        ALTER TABLE batch_processes
                        ADD COLUMN synthesis_started INT DEFAULT 0
                        AFTER material_groups_created
                    """)
                    print("✅ batch_processes.synthesis_started 列添加成功")
                else:
                    print("ℹ️  batch_processes.synthesis_started 列已存在")

                # 检查并添加 groups 表的唯一约束
                print("�� 检查 groups 表...")
                
                # 检查是否存在重复的分组名称（同一用户下）
                cursor.execute("""
                    SELECT user_id, name, COUNT(*) as count
                    FROM `groups`
                    GROUP BY user_id, name
                    HAVING COUNT(*) > 1
                """)

                duplicates = cursor.fetchall()
                if duplicates:
                    print(f"⚠️  发现 {len(duplicates)} 组重复的分组名称，正在清理...")
                    for user_id, name, count in duplicates:
                        # 保留最新的分组，删除其他重复的分组
                        cursor.execute("""
                            DELETE FROM `groups`
                            WHERE user_id = %s AND name = %s
                            AND id NOT IN (
                                SELECT id FROM (
                                    SELECT id FROM `groups`
                                    WHERE user_id = %s AND name = %s
                                    ORDER BY created_time DESC
                                    LIMIT 1
                                ) as latest
                            )
                        """, (user_id, name, user_id, name))
                        print(f"   清理用户 {user_id} 的分组 '{name}'，删除了 {count-1} 个重复项")

                # 检查是否已存在唯一约束
                cursor.execute("""
                    SELECT COUNT(*)
                    FROM information_schema.table_constraints
                    WHERE table_schema = %s
                    AND table_name = 'groups'
                    AND constraint_name = 'uq_user_group_name'
                """, (database,))

                constraint_exists = cursor.fetchone()[0] > 0

                if not constraint_exists:
                    print("🔧 添加 groups 表的唯一约束...")
                    cursor.execute("""
                        ALTER TABLE `groups`
                        ADD CONSTRAINT uq_user_group_name
                        UNIQUE (user_id, name)
                    """)
                    print("✅ 成功添加唯一约束 uq_user_group_name")
                else:
                    print("✅ 唯一约束 uq_user_group_name 已存在")
                
                connection.commit()
                print("✅ groups 表迁移完成")

                # 检查并添加 grouped_mix_videos.material_folder_path 列
                cursor.execute("""
                    SELECT COUNT(*)
                    FROM information_schema.columns
                    WHERE table_schema = %s
                    AND table_name = 'grouped_mix_videos'
                    AND column_name = 'material_folder_path'
                """, (database,))

                if cursor.fetchone()[0] == 0:
                    print("📝 添加 grouped_mix_videos.material_folder_path 列...")
                    cursor.execute("""
                        ALTER TABLE grouped_mix_videos
                        ADD COLUMN material_folder_path VARCHAR(500) NULL
                        AFTER material_group_uuid
                    """)
                    print("✅ grouped_mix_videos.material_folder_path 列添加成功")
                else:
                    print("ℹ️  grouped_mix_videos.material_folder_path 列已存在")

                # 修改 material_group_uuid 为可空（如果还不是的话）
                cursor.execute("""
                    SELECT IS_NULLABLE
                    FROM information_schema.columns
                    WHERE table_schema = %s
                    AND table_name = 'grouped_mix_videos'
                    AND column_name = 'material_group_uuid'
                """, (database,))

                result = cursor.fetchone()
                if result and result[0] == 'NO':
                    print("📝 修改 grouped_mix_videos.material_group_uuid 为可空...")
                    cursor.execute("""
                        ALTER TABLE grouped_mix_videos
                        MODIFY COLUMN material_group_uuid CHAR(36) NULL
                    """)
                    print("✅ grouped_mix_videos.material_group_uuid 已修改为可空")
                else:
                    print("ℹ️  grouped_mix_videos.material_group_uuid 已经是可空")

                connection.commit()

                # 检查并添加 batch_processes.material_assignment 列
                cursor.execute("""
                    SELECT COUNT(*)
                    FROM information_schema.columns
                    WHERE table_schema = %s
                    AND table_name = 'batch_processes'
                    AND column_name = 'material_assignment'
                """, (database,))

                if cursor.fetchone()[0] == 0:
                    print("📝 添加 batch_processes.material_assignment 列...")
                    cursor.execute("""
                        ALTER TABLE batch_processes
                        ADD COLUMN material_assignment VARCHAR(20) DEFAULT 'all'
                        AFTER articles_path
                    """)
                    print("✅ batch_processes.material_assignment 列添加成功")
                else:
                    print("ℹ️  batch_processes.material_assignment 列已存在")

                # 修改 batch_processes.materials_path 为 TEXT 类型以支持 JSON 格式路径列表
                cursor.execute("""
                    SELECT DATA_TYPE
                    FROM information_schema.columns
                    WHERE table_schema = %s
                    AND table_name = 'batch_processes'
                    AND column_name = 'materials_path'
                """, (database,))

                result = cursor.fetchone()
                if result and result[0].lower() != 'text':
                    print("📝 修改 batch_processes.materials_path 为 TEXT 类型...")
                    cursor.execute("""
                        ALTER TABLE batch_processes
                        MODIFY COLUMN materials_path TEXT NOT NULL
                    """)
                    print("✅ batch_processes.materials_path 已修改为 TEXT 类型")
                else:
                    print("ℹ️  batch_processes.materials_path 已经是 TEXT 类型")

                connection.commit()
            connection.commit()
            print("🎉 数据库迁移完成！")
            return True

        finally:
            connection.close()
            
    except Exception as e:
        logger.error(f"Database migration failed: {str(e)}")
        print(f"❌ 数据库迁移失败: {str(e)}")
        return False

def main():
    """主函数"""
    print("🚀 HeyGem 数据库迁移工具")
    print("=" * 50)
    
    if migrate_database():
        print("\n✅ 迁移成功！现在可以重新启动应用程序。")
        return True
    else:
        print("\n❌ 迁移失败！请检查错误信息。")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
