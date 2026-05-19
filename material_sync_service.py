# -*- coding: utf-8 -*-
"""
素材同步服务模块
实现自动扫描、智能路径匹配和素材管理功能
"""
import os
import re
import uuid
import hashlib
import threading
import time
import configparser
from typing import List, Dict, Optional, Tuple
from datetime import datetime

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


def is_running_in_wsl() -> bool:
    """检测当前是否在WSL环境中运行"""
    try:
        with open('/proc/version', 'r') as f:
            content = f.read().lower()
            return 'microsoft' in content or 'wsl' in content
    except:
        return False


def convert_path_for_runtime(path: str) -> str:
    """
    根据运行环境自动转换路径

    WSL环境: E:/shipin/sucai -> /mnt/e/shipin/sucai
    Windows环境: 保持Windows格式

    Args:
        path: 输入路径

    Returns:
        转换后的路径
    """
    if not path:
        return path

    path = path.strip()

    # 如果已经是WSL路径格式，直接返回
    if path.startswith('/mnt/'):
        return path

    running_in_wsl = is_running_in_wsl()

    # 检测 Windows 路径格式
    windows_path_pattern = re.match(r'^([A-Za-z]):[/\\](.*)$', path)

    if windows_path_pattern:
        drive_letter = windows_path_pattern.group(1).lower()
        rest_path = windows_path_pattern.group(2).replace('\\', '/')

        if running_in_wsl:
            return f"/mnt/{drive_letter}/{rest_path}"
        else:
            return f"{drive_letter.upper()}:/{rest_path}"

    return path.replace('\\', '/')


class MaterialSyncService:
    """素材同步服务"""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self._initialized = True
        self._sync_thread = None
        self._stop_event = threading.Event()
        self._file_index = {}  # 文件名 -> 路径列表的索引
        self._last_scan_time = None

        # 加载配置
        self._load_config()

    def _load_config(self):
        """加载素材配置"""
        try:
            config = configparser.ConfigParser()
            config.read('config/config.ini')

            if config.has_section('MATERIALS'):
                base_dir_config = config.get('MATERIALS', 'base_dir', fallback='E:/shipin/sucai')
                # 自动转换路径格式（根据运行环境）
                self.base_dir = convert_path_for_runtime(base_dir_config)
                self.auto_sync = config.getboolean('MATERIALS', 'auto_sync', fallback=True)
                self.sync_interval = config.getint('MATERIALS', 'sync_interval', fallback=300)
                self.scan_depth = config.getint('MATERIALS', 'scan_depth', fallback=3)
                self.video_extensions = [
                    ext.strip().lower()
                    for ext in config.get('MATERIALS', 'video_extensions',
                                         fallback='.mp4,.avi,.mov,.mkv,.wmv,.flv').split(',')
                ]
                self.smart_match = config.getboolean('MATERIALS', 'smart_match', fallback=True)
            else:
                # 默认配置（自动转换路径）
                self.base_dir = convert_path_for_runtime('E:/shipin/sucai')
                self.auto_sync = True
                self.sync_interval = 300
                self.scan_depth = 3
                self.video_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.wmv', '.flv']
                self.smart_match = True

            logger.info(f"素材同步服务配置已加载: base_dir={self.base_dir}, auto_sync={self.auto_sync}, 运行环境={'WSL' if is_running_in_wsl() else 'Windows'}")
        except Exception as e:
            logger.error(f"加载素材配置失败: {e}")
            # 使用默认值（自动转换路径）
            self.base_dir = convert_path_for_runtime('E:/shipin/sucai')
            self.auto_sync = True
            self.sync_interval = 300
            self.scan_depth = 3
            self.video_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.wmv', '.flv']
            self.smart_match = True

    def start(self):
        """启动同步服务"""
        if not self.auto_sync:
            logger.info("素材自动同步已禁用")
            return

        if self._sync_thread and self._sync_thread.is_alive():
            logger.warning("素材同步服务已在运行")
            return

        self._stop_event.clear()
        self._sync_thread = threading.Thread(target=self._sync_worker, daemon=True)
        self._sync_thread.start()
        logger.info("素材同步服务已启动")

    def stop(self):
        """停止同步服务"""
        self._stop_event.set()
        if self._sync_thread:
            self._sync_thread.join(timeout=5)
        logger.info("素材同步服务已停止")

    def _sync_worker(self):
        """同步工作线程"""
        # 启动时立即执行一次扫描
        self._perform_scan()

        while not self._stop_event.is_set():
            # 等待下次同步间隔
            if self._stop_event.wait(timeout=self.sync_interval):
                break

            # 执行扫描
            self._perform_scan()

    def _perform_scan(self):
        """执行目录扫描"""
        try:
            logger.info(f"开始扫描素材目录: {self.base_dir}")
            start_time = time.time()

            # 扫描目录
            scanned_files = self.scan_directory(self.base_dir, self.scan_depth)

            # 构建文件索引
            self._build_file_index(scanned_files)

            # 同步到数据库
            sync_result = self._sync_to_database(scanned_files)

            self._last_scan_time = datetime.now()
            elapsed = time.time() - start_time

            logger.info(f"素材扫描完成: 发现 {len(scanned_files)} 个视频文件, "
                       f"新增 {sync_result['added']} 个, 更新 {sync_result['updated']} 个, "
                       f"耗时 {elapsed:.2f}秒")
        except Exception as e:
            logger.error(f"素材扫描失败: {e}")
            import traceback
            traceback.print_exc()

    def scan_directory(self, base_path: str, max_depth: int = 3) -> List[Dict]:
        """
        扫描目录获取所有视频文件

        Args:
            base_path: 基础路径
            max_depth: 最大扫描深度

        Returns:
            视频文件信息列表
        """
        video_files = []

        if not os.path.exists(base_path):
            logger.warning(f"素材目录不存在: {base_path}")
            return video_files

        def scan_recursive(path: str, current_depth: int):
            if current_depth > max_depth:
                return

            try:
                for entry in os.scandir(path):
                    if entry.is_file():
                        ext = os.path.splitext(entry.name)[1].lower()
                        if ext in self.video_extensions:
                            stat = entry.stat()
                            video_files.append({
                                'file_name': entry.name,
                                'file_path': entry.path,
                                'file_size': stat.st_size,
                                'modified_time': datetime.fromtimestamp(stat.st_mtime),
                                'directory': os.path.dirname(entry.path),
                                'directory_name': os.path.basename(os.path.dirname(entry.path))
                            })
                    elif entry.is_dir():
                        scan_recursive(entry.path, current_depth + 1)
            except PermissionError:
                logger.warning(f"无权限访问目录: {path}")
            except Exception as e:
                logger.error(f"扫描目录出错 {path}: {e}")

        scan_recursive(base_path, 0)
        return video_files

    def _build_file_index(self, files: List[Dict]):
        """构建文件名索引"""
        self._file_index.clear()
        for file_info in files:
            file_name = file_info['file_name']
            if file_name not in self._file_index:
                self._file_index[file_name] = []
            self._file_index[file_name].append(file_info['file_path'])

    def _sync_to_database(self, files: List[Dict]) -> Dict:
        """
        同步文件到数据库

        Returns:
            同步结果统计
        """
        result = {'added': 0, 'updated': 0, 'errors': 0}

        try:
            from database import get_db_session, Material

            db = get_db_session()
            try:
                # 获取现有素材的文件名集合
                existing_materials = db.query(Material).all()
                existing_by_name = {m.file_name: m for m in existing_materials}
                existing_by_path = {m.file_path: m for m in existing_materials}

                for file_info in files:
                    file_name = file_info['file_name']
                    file_path = file_info['file_path']

                    # 检查是否已存在相同路径的记录
                    if file_path in existing_by_path:
                        # 路径相同,跳过
                        continue

                    # 检查是否存在相同文件名但路径不同的记录
                    if file_name in existing_by_name:
                        existing = existing_by_name[file_name]
                        # 如果原路径不存在,更新为新路径
                        if not os.path.exists(existing.file_path):
                            logger.info(f"更新素材路径: {file_name}")
                            logger.info(f"  旧路径: {existing.file_path}")
                            logger.info(f"  新路径: {file_path}")
                            existing.file_path = file_path
                            existing.file_size = file_info['file_size']
                            existing.updated_at = datetime.now()
                            result['updated'] += 1
                        continue

                    # 新素材,添加到数据库
                    # 注意:这里只建立索引,不自动创建素材记录
                    # 因为素材需要关联到用户和分组,自动创建可能导致孤立记录
                    # 实际创建由API或手动触发

                db.commit()
            finally:
                db.close()

        except Exception as e:
            logger.error(f"同步素材到数据库失败: {e}")
            result['errors'] += 1

        return result

    def find_file_by_name(self, file_name: str) -> Optional[str]:
        """
        根据文件名查找实际路径

        Args:
            file_name: 文件名

        Returns:
            找到的文件路径,未找到返回None
        """
        # 先从缓存索引查找
        if file_name in self._file_index:
            paths = self._file_index[file_name]
            for path in paths:
                if os.path.exists(path):
                    return path

        # 缓存中未找到,实时搜索
        return self._search_file_in_directory(file_name, self.base_dir)

    def _search_file_in_directory(self, file_name: str, base_path: str) -> Optional[str]:
        """在目录中搜索文件"""
        if not os.path.exists(base_path):
            return None

        for root, dirs, files in os.walk(base_path):
            # 限制搜索深度
            depth = root[len(base_path):].count(os.sep)
            if depth >= self.scan_depth:
                continue

            if file_name in files:
                return os.path.join(root, file_name)

        return None

    def resolve_material_path(self, original_path: str) -> Optional[str]:
        """
        解析素材路径,如果原路径不存在则尝试智能匹配

        Args:
            original_path: 原始路径

        Returns:
            有效的文件路径,未找到返回None
        """
        # 原路径存在,直接返回
        if original_path and os.path.exists(original_path):
            return original_path

        # 智能匹配未启用
        if not self.smart_match:
            return None

        # 提取文件名进行搜索
        if original_path:
            file_name = os.path.basename(original_path)
            found_path = self.find_file_by_name(file_name)
            if found_path:
                logger.info(f"智能匹配成功: {file_name}")
                logger.info(f"  原路径: {original_path}")
                logger.info(f"  匹配路径: {found_path}")
                return found_path

        return None

    def update_material_path_in_db(self, material_uuid: str, new_path: str) -> bool:
        """
        更新数据库中素材的路径

        Args:
            material_uuid: 素材UUID
            new_path: 新路径

        Returns:
            是否更新成功
        """
        try:
            from database import get_db_session, Material

            db = get_db_session()
            try:
                material = db.query(Material).filter(
                    Material.material_uuid == material_uuid
                ).first()

                if material:
                    old_path = material.file_path
                    material.file_path = new_path
                    material.updated_at = datetime.now()
                    db.commit()
                    logger.info(f"已更新素材路径: {material.file_name}")
                    logger.info(f"  旧路径: {old_path}")
                    logger.info(f"  新路径: {new_path}")
                    return True
                return False
            finally:
                db.close()
        except Exception as e:
            logger.error(f"更新素材路径失败: {e}")
            return False

    def check_material_integrity(self) -> Dict:
        """
        检查所有素材的完整性

        Returns:
            检查结果
        """
        result = {
            'total': 0,
            'valid': 0,
            'missing': 0,
            'recovered': 0,
            'unrecoverable': 0,
            'details': []
        }

        try:
            from database import get_db_session, Material

            db = get_db_session()
            try:
                materials = db.query(Material).all()
                result['total'] = len(materials)

                for material in materials:
                    if os.path.exists(material.file_path):
                        result['valid'] += 1
                    else:
                        result['missing'] += 1

                        # 尝试智能匹配
                        new_path = self.find_file_by_name(material.file_name)
                        if new_path:
                            # 更新路径
                            material.file_path = new_path
                            material.updated_at = datetime.now()
                            result['recovered'] += 1
                            result['details'].append({
                                'uuid': material.material_uuid,
                                'file_name': material.file_name,
                                'old_path': material.file_path,
                                'new_path': new_path,
                                'status': 'recovered'
                            })
                        else:
                            result['unrecoverable'] += 1
                            result['details'].append({
                                'uuid': material.material_uuid,
                                'file_name': material.file_name,
                                'old_path': material.file_path,
                                'new_path': None,
                                'status': 'unrecoverable'
                            })

                db.commit()
            finally:
                db.close()

        except Exception as e:
            logger.error(f"检查素材完整性失败: {e}")

        return result

    def get_directory_groups(self) -> List[Dict]:
        """
        获取按目录分组的素材信息

        Returns:
            目录分组列表
        """
        groups = {}

        files = self.scan_directory(self.base_dir, self.scan_depth)
        for file_info in files:
            dir_name = file_info['directory_name']
            if dir_name not in groups:
                groups[dir_name] = {
                    'name': dir_name,
                    'path': file_info['directory'],
                    'files': [],
                    'count': 0,
                    'total_size': 0
                }
            groups[dir_name]['files'].append(file_info)
            groups[dir_name]['count'] += 1
            groups[dir_name]['total_size'] += file_info['file_size']

        return list(groups.values())

    def force_scan(self):
        """强制执行一次扫描"""
        self._perform_scan()

    def get_status(self) -> Dict:
        """获取服务状态"""
        return {
            'running': self._sync_thread is not None and self._sync_thread.is_alive(),
            'base_dir': self.base_dir,
            'auto_sync': self.auto_sync,
            'sync_interval': self.sync_interval,
            'last_scan_time': self._last_scan_time.isoformat() if self._last_scan_time else None,
            'indexed_files': len(self._file_index),
            'smart_match': self.smart_match
        }


# 全局单例
_material_sync_service = None


def get_material_sync_service() -> MaterialSyncService:
    """获取素材同步服务实例"""
    global _material_sync_service
    if _material_sync_service is None:
        _material_sync_service = MaterialSyncService()
    return _material_sync_service


def start_material_sync_service():
    """启动素材同步服务"""
    service = get_material_sync_service()
    service.start()


def resolve_material_path(original_path: str) -> Optional[str]:
    """
    解析素材路径的便捷函数

    Args:
        original_path: 原始路径

    Returns:
        有效的文件路径
    """
    service = get_material_sync_service()
    return service.resolve_material_path(original_path)
