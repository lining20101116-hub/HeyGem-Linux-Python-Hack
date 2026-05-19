"""
素材管理器 (Asset Manager)
==========================

负责:
1. 管理预制特效和转场素材
2. 读取素材清单文件
3. 提供素材路径查询
4. 素材验证和缓存
"""

import os
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from pathlib import Path

try:
    from y_utils.logger import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("asset_manager")


@dataclass
class AssetInfo:
    """素材信息"""
    id: str
    name: str
    file: str
    asset_type: str  # "transition" 或 "effect"
    duration: float
    tags: List[str] = field(default_factory=list)
    resolution: str = "1080x1920"
    fps: int = 30
    has_alpha: bool = True
    full_path: Optional[str] = None


class AssetManager:
    """
    素材管理器

    负责:
    1. 扫描和加载素材目录
    2. 维护素材清单
    3. 提供素材查询接口
    4. 验证素材有效性
    """

    # 支持的素材格式
    SUPPORTED_FORMATS = ['.webm', '.mov', '.png', '.gif']

    def __init__(self, assets_base_dir: Optional[str] = None):
        """
        初始化素材管理器

        Args:
            assets_base_dir: 素材根目录，默认为 video_effects_system/assets
        """
        if assets_base_dir is None:
            # 默认使用模块下的 assets 目录
            module_dir = Path(__file__).parent.parent
            assets_base_dir = str(module_dir / "assets")

        self.assets_base_dir = Path(assets_base_dir)
        self.transitions_dir = self.assets_base_dir / "transitions"
        self.effects_dir = self.assets_base_dir / "effects"

        # 素材缓存
        self._transition_assets: Dict[str, AssetInfo] = {}
        self._effect_assets: Dict[str, AssetInfo] = {}

        # 初始化时加载素材
        self._ensure_directories()
        self._load_all_assets()

    def _ensure_directories(self):
        """确保素材目录存在"""
        self.assets_base_dir.mkdir(parents=True, exist_ok=True)
        self.transitions_dir.mkdir(parents=True, exist_ok=True)
        self.effects_dir.mkdir(parents=True, exist_ok=True)

        # 创建默认的 manifest.json
        self._create_default_manifest(self.transitions_dir, "transition")
        self._create_default_manifest(self.effects_dir, "effect")

    def _create_default_manifest(self, directory: Path, asset_type: str):
        """创建默认的素材清单文件"""
        manifest_path = directory / "manifest.json"
        if not manifest_path.exists():
            default_manifest = {
                "version": "1.0",
                "type": asset_type,
                "assets": []
            }
            with open(manifest_path, 'w', encoding='utf-8') as f:
                json.dump(default_manifest, f, ensure_ascii=False, indent=2)
            logger.debug(f"[素材管理] 创建默认清单: {manifest_path}")

    def _load_all_assets(self):
        """加载所有素材"""
        self._load_assets_from_directory(self.transitions_dir, "transition")
        self._load_assets_from_directory(self.effects_dir, "effect")

    def _load_assets_from_directory(self, directory: Path, asset_type: str):
        """
        从目录加载素材

        Args:
            directory: 素材目录
            asset_type: 素材类型 ("transition" 或 "effect")
        """
        manifest_path = directory / "manifest.json"
        assets_dict = self._transition_assets if asset_type == "transition" else self._effect_assets

        # 从 manifest.json 加载
        if manifest_path.exists():
            try:
                with open(manifest_path, 'r', encoding='utf-8') as f:
                    manifest = json.load(f)

                for asset_data in manifest.get("assets", []):
                    asset_file = directory / asset_data.get("file", "")
                    if asset_file.exists():
                        asset_info = AssetInfo(
                            id=asset_data.get("id", ""),
                            name=asset_data.get("name", ""),
                            file=asset_data.get("file", ""),
                            asset_type=asset_type,
                            duration=asset_data.get("duration", 1.0),
                            tags=asset_data.get("tags", []),
                            resolution=asset_data.get("resolution", "1080x1920"),
                            fps=asset_data.get("fps", 30),
                            has_alpha=asset_data.get("has_alpha", True),
                            full_path=str(asset_file)
                        )
                        assets_dict[asset_info.id] = asset_info
                        logger.debug(f"[素材管理] 加载素材: {asset_info.id} -> {asset_info.full_path}")

                logger.info(f"[素材管理] 从清单加载了 {len(manifest.get('assets', []))} 个{asset_type}素材")

            except Exception as e:
                logger.warning(f"[素材管理] 加载清单失败: {e}")

        # 扫描目录中未在清单中的素材
        self._scan_unlisted_assets(directory, asset_type, assets_dict)

    def _scan_unlisted_assets(
        self,
        directory: Path,
        asset_type: str,
        assets_dict: Dict[str, AssetInfo]
    ):
        """扫描未在清单中列出的素材文件"""
        listed_files = {a.file for a in assets_dict.values()}

        for file_path in directory.iterdir():
            if file_path.suffix.lower() in self.SUPPORTED_FORMATS:
                if file_path.name not in listed_files:
                    # 自动添加未列出的素材
                    asset_id = file_path.stem
                    asset_info = AssetInfo(
                        id=asset_id,
                        name=asset_id.replace("_", " ").title(),
                        file=file_path.name,
                        asset_type=asset_type,
                        duration=1.0,  # 默认时长
                        tags=self._infer_tags_from_filename(asset_id),
                        full_path=str(file_path)
                    )
                    assets_dict[asset_id] = asset_info
                    logger.debug(f"[素材管理] 自动发现素材: {asset_id}")

    def _infer_tags_from_filename(self, filename: str) -> List[str]:
        """从文件名推断标签"""
        tags = []
        keywords = {
            'glass': ['glass', 'shatter'],
            'glitch': ['glitch', 'digital'],
            'ink': ['ink', 'artistic'],
            'fire': ['fire', 'dramatic'],
            'confetti': ['confetti', 'celebration'],
            'sparkle': ['sparkle', 'magical'],
            'smoke': ['smoke', 'atmospheric'],
            'lightning': ['lightning', 'dramatic'],
            'fade': ['fade', 'smooth'],
            'wipe': ['wipe', 'clean'],
            'zoom': ['zoom', 'dynamic'],
        }

        filename_lower = filename.lower()
        for keyword, tag_list in keywords.items():
            if keyword in filename_lower:
                tags.extend(tag_list)

        return list(set(tags))

    def get_transition_asset(self, transition_type: str) -> Optional[str]:
        """
        获取转场素材路径

        Args:
            transition_type: 转场类型 (如 "glass_shatter", "glitch")

        Returns:
            素材文件完整路径，如果不存在返回None
        """
        # 尝试精确匹配
        if transition_type in self._transition_assets:
            return self._transition_assets[transition_type].full_path

        # 尝试模糊匹配
        for asset_id, asset_info in self._transition_assets.items():
            if transition_type.lower() in asset_id.lower():
                return asset_info.full_path

        logger.warning(f"[素材管理] 未找到转场素材: {transition_type}")
        return None

    def get_effect_asset(self, effect_type: str) -> Optional[str]:
        """
        获取特效素材路径

        Args:
            effect_type: 特效类型 (如 "glass_shatter", "confetti")

        Returns:
            素材文件完整路径，如果不存在返回None
        """
        # 尝试精确匹配
        if effect_type in self._effect_assets:
            return self._effect_assets[effect_type].full_path

        # 尝试模糊匹配
        for asset_id, asset_info in self._effect_assets.items():
            if effect_type.lower() in asset_id.lower():
                return asset_info.full_path

        logger.warning(f"[素材管理] 未找到特效素材: {effect_type}")
        return None

    def get_assets_by_tag(self, tag: str, asset_type: str = "all") -> List[AssetInfo]:
        """
        按标签获取素材列表

        Args:
            tag: 标签
            asset_type: "transition", "effect", 或 "all"

        Returns:
            匹配的素材信息列表
        """
        results = []

        if asset_type in ["transition", "all"]:
            for asset_info in self._transition_assets.values():
                if tag.lower() in [t.lower() for t in asset_info.tags]:
                    results.append(asset_info)

        if asset_type in ["effect", "all"]:
            for asset_info in self._effect_assets.values():
                if tag.lower() in [t.lower() for t in asset_info.tags]:
                    results.append(asset_info)

        return results

    def list_all_transitions(self) -> List[Dict[str, Any]]:
        """列出所有可用的转场素材"""
        return [
            {
                "id": a.id,
                "name": a.name,
                "duration": a.duration,
                "tags": a.tags,
                "available": a.full_path is not None and os.path.exists(a.full_path)
            }
            for a in self._transition_assets.values()
        ]

    def list_all_effects(self) -> List[Dict[str, Any]]:
        """列出所有可用的特效素材"""
        return [
            {
                "id": a.id,
                "name": a.name,
                "duration": a.duration,
                "tags": a.tags,
                "available": a.full_path is not None and os.path.exists(a.full_path)
            }
            for a in self._effect_assets.values()
        ]

    def validate_asset(self, asset_path: str) -> bool:
        """
        验证素材文件有效性

        Args:
            asset_path: 素材文件路径

        Returns:
            是否有效
        """
        if not asset_path or not os.path.exists(asset_path):
            return False

        # 检查文件格式
        ext = os.path.splitext(asset_path)[1].lower()
        if ext not in self.SUPPORTED_FORMATS:
            return False

        # 检查文件大小（不为空）
        if os.path.getsize(asset_path) == 0:
            return False

        return True

    def add_asset(
        self,
        file_path: str,
        asset_id: str,
        name: str,
        asset_type: str,
        duration: float = 1.0,
        tags: List[str] = None,
        copy_to_assets_dir: bool = True
    ) -> bool:
        """
        添加新素材

        Args:
            file_path: 源文件路径
            asset_id: 素材ID
            name: 素材名称
            asset_type: "transition" 或 "effect"
            duration: 素材时长
            tags: 标签列表
            copy_to_assets_dir: 是否复制到素材目录

        Returns:
            是否添加成功
        """
        if not self.validate_asset(file_path):
            logger.error(f"[素材管理] 无效素材文件: {file_path}")
            return False

        target_dir = self.transitions_dir if asset_type == "transition" else self.effects_dir
        target_dict = self._transition_assets if asset_type == "transition" else self._effect_assets

        if copy_to_assets_dir:
            import shutil
            filename = os.path.basename(file_path)
            target_path = target_dir / filename
            shutil.copy2(file_path, target_path)
            full_path = str(target_path)
        else:
            full_path = file_path
            filename = os.path.basename(file_path)

        asset_info = AssetInfo(
            id=asset_id,
            name=name,
            file=filename,
            asset_type=asset_type,
            duration=duration,
            tags=tags or [],
            full_path=full_path
        )

        target_dict[asset_id] = asset_info

        # 更新清单文件
        self._update_manifest(target_dir, asset_type, target_dict)

        logger.info(f"[素材管理] 添加素材: {asset_id} -> {full_path}")
        return True

    def _update_manifest(
        self,
        directory: Path,
        asset_type: str,
        assets_dict: Dict[str, AssetInfo]
    ):
        """更新清单文件"""
        manifest_path = directory / "manifest.json"
        manifest = {
            "version": "1.0",
            "type": asset_type,
            "assets": [
                {
                    "id": a.id,
                    "name": a.name,
                    "file": a.file,
                    "duration": a.duration,
                    "tags": a.tags,
                    "resolution": a.resolution,
                    "fps": a.fps,
                    "has_alpha": a.has_alpha
                }
                for a in assets_dict.values()
            ]
        }

        with open(manifest_path, 'w', encoding='utf-8') as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)

    def reload(self):
        """重新加载所有素材"""
        self._transition_assets.clear()
        self._effect_assets.clear()
        self._load_all_assets()
        logger.info("[素材管理] 重新加载素材完成")

    def get_stats(self) -> Dict[str, Any]:
        """获取素材统计信息"""
        return {
            "transitions_count": len(self._transition_assets),
            "effects_count": len(self._effect_assets),
            "transitions_dir": str(self.transitions_dir),
            "effects_dir": str(self.effects_dir),
            "available_transitions": [
                a.id for a in self._transition_assets.values()
                if a.full_path and os.path.exists(a.full_path)
            ],
            "available_effects": [
                a.id for a in self._effect_assets.values()
                if a.full_path and os.path.exists(a.full_path)
            ]
        }


# 全局单例
_default_manager: Optional[AssetManager] = None


def get_asset_manager() -> AssetManager:
    """获取全局素材管理器单例"""
    global _default_manager
    if _default_manager is None:
        _default_manager = AssetManager()
    return _default_manager
