"""
GPU预测性加载器数据库表初始化脚本
"""

import os
import pymysql
from configparser import ConfigParser

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


def get_db_config():
    """从配置文件获取数据库配置"""
    config = ConfigParser()
    config_path = "config/config.ini"

    if os.path.exists(config_path):
        config.read(config_path, encoding='utf-8')

    return {
        'host': config.get('DATABASE', 'host', fallback='localhost'),
        'port': config.getint('DATABASE', 'port', fallback=3306),
        'user': config.get('DATABASE', 'user', fallback='root'),
        'password': config.get('DATABASE', 'password', fallback=''),
        'database': config.get('DATABASE', 'name', fallback='heygem_management'),
        'charset': 'utf8mb4'
    }


def init_preload_tables():
    """初始化预加载统计表"""
    sql_file = "sql/create_gpu_preload_tables.sql"

    if not os.path.exists(sql_file):
        logger.error(f"SQL文件不存在: {sql_file}")
        return False

    try:
        # 读取SQL文件
        with open(sql_file, 'r', encoding='utf-8') as f:
            sql_content = f.read()

        # 连接数据库
        db_config = get_db_config()
        connection = pymysql.connect(**db_config)

        try:
            with connection.cursor() as cursor:
                # 分割SQL语句（按分号分割）
                sql_statements = [stmt.strip() for stmt in sql_content.split(';') if stmt.strip()]

                # 执行每个SQL语句
                for sql in sql_statements:
                    if sql:
                        logger.info(f"执行SQL: {sql[:100]}...")
                        cursor.execute(sql)

                connection.commit()
                logger.info("[GPU预加载器] 数据库表初始化成功")
                return True
        finally:
            connection.close()

    except Exception as e:
        logger.error(f"[GPU预加载器] 数据库表初始化失败: {e}")
        return False


if __name__ == "__main__":
    print("=== GPU预测性加载器数据库表初始化 ===\n")
    success = init_preload_tables()

    if success:
        print("✅ 数据库表初始化成功！")
        print("\n已创建以下表:")
        print("  1. gpu_preload_page_visits - 页面访问记录表")
        print("  2. gpu_preload_tasks - 预加载任务记录表")
        print("  3. gpu_preload_hits - 预加载命中统计表")
        print("  4. gpu_preload_stats_summary - 预加载统计摘要表")
    else:
        print("❌ 数据库表初始化失败，请检查日志")
