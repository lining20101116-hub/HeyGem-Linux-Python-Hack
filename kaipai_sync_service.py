"""
开拍模板同步服务
启动时同步一次，然后每小时同步一次
"""
import threading
import time
from typing import Tuple
from sqlalchemy.orm import Session
from database import get_db_session, get_active_kaipai_config, create_or_update_kaipai_recipe
from kaipai.recipe_list_api import make_request, process_response

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


def sync_kaipai_recipes(db: Session) -> Tuple[bool, str]:
    """
    同步开拍模板
    
    Args:
        db: 数据库会话
        
    Returns:
        (success, message): 成功标志和消息
    """
    try:
        # 获取激活的开拍配置
        config = get_active_kaipai_config(db)
        if not config:
            return False, "未找到激活的开拍配置"
        
        logger.info("开始同步开拍模板...")
        
        # 调用API获取模板列表
        response = make_request(config.access_token, config.mt_web_access_token)
        data = process_response(response)
        
        if not data:
            return False, "获取开拍模板失败"
        
        # 检查响应数据结构
        if 'meta' in data and data['meta'].get('code') != 0:
            error_msg = data['meta'].get('error', '未知错误')
            return False, f"API返回错误: {error_msg}"
        
        # 获取模板列表
        recipe_list = data.get('response', {}).get('list', [])
        
        if not recipe_list:
            return False, "未获取到模板数据"
        
        # 同步数据到数据库
        synced_count = 0
        updated_count = 0
        
        for recipe_data in recipe_list:
            try:
                recipe = create_or_update_kaipai_recipe(db, recipe_data)
                if recipe:
                    if hasattr(recipe, '_was_updated'):
                        updated_count += 1
                    else:
                        synced_count += 1
            except Exception as e:
                logger.error(f"同步模板 {recipe_data.get('id')} 失败: {e}")
                continue
        
        message = f"同步完成: 新增 {synced_count} 个模板, 更新 {updated_count} 个模板"
        logger.info(message)
        
        return True, message
        
    except Exception as e:
        error_msg = f"同步开拍模板异常: {str(e)}"
        logger.error(error_msg)
        return False, error_msg


def sync_kaipai_recipes_task():
    """定时同步任务"""
    while True:
        try:
            db = get_db_session()
            try:
                sync_kaipai_recipes(db)
            finally:
                db.close()
        except Exception as e:
            logger.error(f"定时同步任务执行失败: {e}")
        
        # 等待1小时
        time.sleep(3600)


def start_kaipai_sync_service():
    """
    启动开拍模板同步服务
    1. 立即执行一次同步
    2. 启动后台定时任务（每小时执行一次）
    """
    logger.info("启动开拍模板同步服务...")
    
    # 立即执行一次同步
    try:
        db = get_db_session()
        try:
            success, message = sync_kaipai_recipes(db)
            if success:
                logger.info(f"初始同步成功: {message}")
            else:
                logger.warning(f"初始同步失败: {message}")
        finally:
            db.close()
    except Exception as e:
        logger.error(f"初始同步异常: {e}")
    
    # 启动后台定时任务
    sync_thread = threading.Thread(target=sync_kaipai_recipes_task, daemon=True)
    sync_thread.start()
    logger.info("开拍模板定时同步任务已启动（每小时执行一次）")


if __name__ == "__main__":
    # 测试同步
    db = get_db_session()
    try:
        success, message = sync_kaipai_recipes(db)
        print(f"同步结果: {success}")
        print(f"消息: {message}")
    finally:
        db.close()

