# -*- coding: utf-8 -*-
"""
服务控制管理器 (service_control_manager.py)
==========================================

提供统一的服务控制接口，支持：
- 主服务状态监控
- GPU模型控制（启动/暂停/重启）
- 任务处理器控制
- 后台Worker控制

状态说明：
- running: 正常运行中
- paused: 已暂停（不接收新任务，现有任务继续）
- stopped: 已停止
- starting: 启动中
- stopping: 停止中
"""

import threading
from datetime import datetime
from typing import Dict, Optional, List, Any
from enum import Enum
from dataclasses import dataclass, field

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


class ServiceStatus(Enum):
    """服务状态枚举"""
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"
    STARTING = "starting"
    STOPPING = "stopping"
    ERROR = "error"


class ServiceType(Enum):
    """服务类型枚举"""
    MAIN_SERVICE = "main_service"
    GPU_MODEL = "gpu_model"
    TASK_PROCESSOR = "task_processor"
    WORKER = "worker"


@dataclass
class ServiceState:
    """服务状态数据类"""
    name: str
    type: ServiceType
    status: ServiceStatus = ServiceStatus.STOPPED
    description: str = ""
    last_status_change: datetime = field(default_factory=datetime.now)
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "type": self.type.value,
            "status": self.status.value,
            "description": self.description,
            "last_status_change": self.last_status_change.isoformat(),
            "error_message": self.error_message,
            "metadata": self.metadata
        }


class ServiceControlManager:
    """
    服务控制管理器

    统一管理所有服务的状态和控制操作
    """

    def __init__(self):
        self._services: Dict[str, ServiceState] = {}
        self._lock = threading.RLock()
        self._pause_flags: Dict[str, bool] = {}  # 暂停标志
        self._initialized = False

    def initialize(self):
        """初始化服务注册"""
        if self._initialized:
            return

        with self._lock:
            # 注册主服务
            self._register_service(
                "main_service",
                ServiceType.MAIN_SERVICE,
                "主服务 (FastAPI)",
                status=ServiceStatus.RUNNING
            )

            # 注册GPU模型服务
            gpu_models = [
                ("index-tts-vllm", "TTS语音合成服务"),
                ("digital-human-worker", "数字人视频合成"),
                ("zm-srt-server", "SRT字幕服务"),
                ("vocal-separation", "人声分离服务"),
            ]
            for name, desc in gpu_models:
                self._register_service(name, ServiceType.GPU_MODEL, desc)

            # 注册任务处理器
            processors = [
                ("vocal_separation_processor", "人声分离处理器"),
                ("grouped_task_processor", "分组任务处理器"),
                ("video_task_processor", "视频任务处理器"),
            ]
            for name, desc in processors:
                self._register_service(name, ServiceType.TASK_PROCESSOR, desc)

            # 注册后台Worker
            workers = [
                ("video_synthesis_worker", "视频合成Worker"),
                ("material_sync_worker", "素材同步Worker"),
                ("cleanup_worker", "清理服务Worker"),
            ]
            for name, desc in workers:
                self._register_service(name, ServiceType.WORKER, desc)

            self._initialized = True
            logger.info("[ServiceControlManager] 服务控制管理器初始化完成")

    def _register_service(
        self,
        name: str,
        service_type: ServiceType,
        description: str,
        status: ServiceStatus = ServiceStatus.STOPPED
    ):
        """注册服务"""
        self._services[name] = ServiceState(
            name=name,
            type=service_type,
            description=description,
            status=status
        )
        self._pause_flags[name] = False

    def get_all_services(self) -> List[Dict]:
        """获取所有服务状态"""
        with self._lock:
            return [s.to_dict() for s in self._services.values()]

    def get_services_by_type(self, service_type: ServiceType) -> List[Dict]:
        """按类型获取服务"""
        with self._lock:
            return [
                s.to_dict() for s in self._services.values()
                if s.type == service_type
            ]

    def get_service(self, name: str) -> Optional[Dict]:
        """获取单个服务状态"""
        with self._lock:
            if name in self._services:
                return self._services[name].to_dict()
            return None

    def update_service_status(
        self,
        name: str,
        status: ServiceStatus,
        error_message: Optional[str] = None,
        metadata: Optional[Dict] = None
    ):
        """更新服务状态"""
        with self._lock:
            if name in self._services:
                service = self._services[name]
                service.status = status
                service.last_status_change = datetime.now()
                service.error_message = error_message
                if metadata:
                    service.metadata.update(metadata)
                logger.info(f"[ServiceControlManager] 服务状态更新: {name} -> {status.value}")

    def is_paused(self, name: str) -> bool:
        """检查服务是否已暂停"""
        return self._pause_flags.get(name, False)

    def start_service(self, name: str) -> Dict[str, Any]:
        """启动服务"""
        with self._lock:
            if name not in self._services:
                return {"success": False, "message": f"服务不存在: {name}"}

            service = self._services[name]

            if service.status == ServiceStatus.RUNNING:
                return {"success": True, "message": f"服务已在运行中: {name}"}

            # 执行启动逻辑
            result = self._do_start_service(name, service.type)

            if result["success"]:
                service.status = ServiceStatus.RUNNING
                service.last_status_change = datetime.now()
                service.error_message = None
                self._pause_flags[name] = False

            return result

    def pause_service(self, name: str, pause_type: str = "soft") -> Dict[str, Any]:
        """
        暂停服务

        Args:
            name: 服务名称
            pause_type:
                - "soft": 不接收新任务，现有任务继续完成
                - "hard": 暂停当前处理（如果支持）
        """
        with self._lock:
            if name not in self._services:
                return {"success": False, "message": f"服务不存在: {name}"}

            service = self._services[name]

            if service.status == ServiceStatus.PAUSED:
                return {"success": True, "message": f"服务已处于暂停状态: {name}"}

            if service.status != ServiceStatus.RUNNING:
                return {"success": False, "message": f"只能暂停运行中的服务: {name}"}

            # 执行暂停逻辑
            result = self._do_pause_service(name, service.type, pause_type)

            if result["success"]:
                service.status = ServiceStatus.PAUSED
                service.last_status_change = datetime.now()
                service.metadata["pause_type"] = pause_type
                self._pause_flags[name] = True

            return result

    def resume_service(self, name: str) -> Dict[str, Any]:
        """恢复服务"""
        with self._lock:
            if name not in self._services:
                return {"success": False, "message": f"服务不存在: {name}"}

            service = self._services[name]

            if service.status != ServiceStatus.PAUSED:
                return {"success": False, "message": f"只能恢复暂停中的服务: {name}"}

            # 执行恢复逻辑
            result = self._do_resume_service(name, service.type)

            if result["success"]:
                service.status = ServiceStatus.RUNNING
                service.last_status_change = datetime.now()
                service.metadata.pop("pause_type", None)
                self._pause_flags[name] = False

            return result

    def stop_service(self, name: str, graceful: bool = True) -> Dict[str, Any]:
        """停止服务"""
        with self._lock:
            if name not in self._services:
                return {"success": False, "message": f"服务不存在: {name}"}

            service = self._services[name]

            if service.status == ServiceStatus.STOPPED:
                return {"success": True, "message": f"服务已停止: {name}"}

            # 执行停止逻辑
            result = self._do_stop_service(name, service.type, graceful)

            if result["success"]:
                service.status = ServiceStatus.STOPPED
                service.last_status_change = datetime.now()
                self._pause_flags[name] = False

            return result

    def restart_service(self, name: str) -> Dict[str, Any]:
        """重启服务"""
        stop_result = self.stop_service(name, graceful=True)
        if not stop_result["success"]:
            return stop_result

        import time
        time.sleep(1)  # 等待服务完全停止

        return self.start_service(name)

    def pause_all(self, service_type: Optional[ServiceType] = None) -> Dict[str, Any]:
        """暂停所有服务（或指定类型）"""
        results = []
        with self._lock:
            for name, service in self._services.items():
                if service_type and service.type != service_type:
                    continue
                if service.status == ServiceStatus.RUNNING:
                    result = self.pause_service(name)
                    results.append({"name": name, **result})

        success_count = sum(1 for r in results if r.get("success"))
        return {
            "success": True,
            "message": f"已暂停 {success_count}/{len(results)} 个服务",
            "details": results
        }

    def resume_all(self, service_type: Optional[ServiceType] = None) -> Dict[str, Any]:
        """恢复所有服务（或指定类型）"""
        results = []
        with self._lock:
            for name, service in self._services.items():
                if service_type and service.type != service_type:
                    continue
                if service.status == ServiceStatus.PAUSED:
                    result = self.resume_service(name)
                    results.append({"name": name, **result})

        success_count = sum(1 for r in results if r.get("success"))
        return {
            "success": True,
            "message": f"已恢复 {success_count}/{len(results)} 个服务",
            "details": results
        }

    def restart_all(self, service_type: Optional[ServiceType] = None) -> Dict[str, Any]:
        """重启所有服务（或指定类型）"""
        results = []
        with self._lock:
            for name, service in self._services.items():
                if service_type and service.type != service_type:
                    continue
                if service.status in [ServiceStatus.RUNNING, ServiceStatus.PAUSED]:
                    result = self.restart_service(name)
                    results.append({"name": name, **result})

        success_count = sum(1 for r in results if r.get("success"))
        return {
            "success": True,
            "message": f"已重启 {success_count}/{len(results)} 个服务",
            "details": results
        }

    def get_summary(self) -> Dict[str, Any]:
        """获取服务状态摘要"""
        with self._lock:
            summary = {
                "total": len(self._services),
                "by_status": {},
                "by_type": {}
            }

            for service in self._services.values():
                # 按状态统计
                status_key = service.status.value
                if status_key not in summary["by_status"]:
                    summary["by_status"][status_key] = 0
                summary["by_status"][status_key] += 1

                # 按类型统计
                type_key = service.type.value
                if type_key not in summary["by_type"]:
                    summary["by_type"][type_key] = {"total": 0, "running": 0, "paused": 0}
                summary["by_type"][type_key]["total"] += 1
                if service.status == ServiceStatus.RUNNING:
                    summary["by_type"][type_key]["running"] += 1
                elif service.status == ServiceStatus.PAUSED:
                    summary["by_type"][type_key]["paused"] += 1

            return summary

    # ==================== 具体服务控制逻辑 ====================

    def _do_start_service(self, name: str, service_type: ServiceType) -> Dict[str, Any]:
        """执行启动服务"""
        try:
            if service_type == ServiceType.GPU_MODEL:
                return self._start_gpu_model(name)
            elif service_type == ServiceType.TASK_PROCESSOR:
                return self._start_task_processor(name)
            elif service_type == ServiceType.WORKER:
                return self._start_worker(name)
            else:
                return {"success": False, "message": "不支持启动此类型服务"}
        except Exception as e:
            logger.error(f"[ServiceControlManager] 启动服务失败: {name}, {e}")
            return {"success": False, "message": str(e)}

    def _do_pause_service(self, name: str, service_type: ServiceType, pause_type: str) -> Dict[str, Any]:
        """执行暂停服务"""
        try:
            if service_type == ServiceType.GPU_MODEL:
                return self._pause_gpu_model(name, pause_type)
            elif service_type == ServiceType.TASK_PROCESSOR:
                return self._pause_task_processor(name, pause_type)
            elif service_type == ServiceType.WORKER:
                return self._pause_worker(name, pause_type)
            else:
                return {"success": False, "message": "不支持暂停此类型服务"}
        except Exception as e:
            logger.error(f"[ServiceControlManager] 暂停服务失败: {name}, {e}")
            return {"success": False, "message": str(e)}

    def _do_resume_service(self, name: str, service_type: ServiceType) -> Dict[str, Any]:
        """执行恢复服务"""
        try:
            if service_type == ServiceType.GPU_MODEL:
                return self._resume_gpu_model(name)
            elif service_type == ServiceType.TASK_PROCESSOR:
                return self._resume_task_processor(name)
            elif service_type == ServiceType.WORKER:
                return self._resume_worker(name)
            else:
                return {"success": False, "message": "不支持恢复此类型服务"}
        except Exception as e:
            logger.error(f"[ServiceControlManager] 恢复服务失败: {name}, {e}")
            return {"success": False, "message": str(e)}

    def _do_stop_service(self, name: str, service_type: ServiceType, graceful: bool) -> Dict[str, Any]:
        """执行停止服务"""
        try:
            if service_type == ServiceType.GPU_MODEL:
                return self._stop_gpu_model(name, graceful)
            elif service_type == ServiceType.TASK_PROCESSOR:
                return self._stop_task_processor(name, graceful)
            elif service_type == ServiceType.WORKER:
                return self._stop_worker(name, graceful)
            else:
                return {"success": False, "message": "不支持停止此类型服务"}
        except Exception as e:
            logger.error(f"[ServiceControlManager] 停止服务失败: {name}, {e}")
            return {"success": False, "message": str(e)}

    # ==================== GPU模型控制 ====================

    def _start_gpu_model(self, name: str) -> Dict[str, Any]:
        """启动GPU模型"""
        try:
            from gpu_model_manager import get_model_manager
            manager = get_model_manager()
            lifecycle_mgr = manager['lifecycle_mgr']
            success = lifecycle_mgr.load_model(name, reason="service_control")
            return {"success": success, "message": "模型加载成功" if success else "模型加载失败"}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def _pause_gpu_model(self, name: str, pause_type: str) -> Dict[str, Any]:
        """暂停GPU模型（设置暂停标志）"""
        # GPU模型的暂停通过设置标志实现，让调用方检查
        self._pause_flags[name] = True
        return {"success": True, "message": f"GPU模型已暂停: {name}"}

    def _resume_gpu_model(self, name: str) -> Dict[str, Any]:
        """恢复GPU模型"""
        self._pause_flags[name] = False
        return {"success": True, "message": f"GPU模型已恢复: {name}"}

    def _stop_gpu_model(self, name: str, graceful: bool) -> Dict[str, Any]:
        """停止GPU模型"""
        try:
            from gpu_model_manager import get_model_manager
            manager = get_model_manager()
            lifecycle_mgr = manager['lifecycle_mgr']
            success = lifecycle_mgr.unload_model(name, reason="service_control", graceful=graceful)
            return {"success": success, "message": "模型卸载成功" if success else "模型卸载失败"}
        except Exception as e:
            return {"success": False, "message": str(e)}

    # ==================== 任务处理器控制 ====================

    def _start_task_processor(self, name: str) -> Dict[str, Any]:
        """启动任务处理器"""
        if name == "vocal_separation_processor":
            try:
                from vocal_separation_processor import get_vocal_separation_processor
                processor = get_vocal_separation_processor()
                processor.start()
                return {"success": True, "message": "人声分离处理器已启动"}
            except Exception as e:
                return {"success": False, "message": str(e)}
        return {"success": True, "message": f"处理器启动: {name}"}

    def _pause_task_processor(self, name: str, pause_type: str) -> Dict[str, Any]:
        """暂停任务处理器"""
        self._pause_flags[name] = True
        return {"success": True, "message": f"处理器已暂停: {name}"}

    def _resume_task_processor(self, name: str) -> Dict[str, Any]:
        """恢复任务处理器"""
        self._pause_flags[name] = False
        return {"success": True, "message": f"处理器已恢复: {name}"}

    def _stop_task_processor(self, name: str, graceful: bool) -> Dict[str, Any]:
        """停止任务处理器"""
        if name == "vocal_separation_processor":
            try:
                from vocal_separation_processor import get_vocal_separation_processor
                processor = get_vocal_separation_processor()
                processor.stop()
                return {"success": True, "message": "人声分离处理器已停止"}
            except Exception as e:
                return {"success": False, "message": str(e)}
        return {"success": True, "message": f"处理器停止: {name}"}

    # ==================== Worker控制 ====================

    def _start_worker(self, name: str) -> Dict[str, Any]:
        """启动Worker"""
        self._pause_flags[name] = False
        return {"success": True, "message": f"Worker启动: {name}"}

    def _pause_worker(self, name: str, pause_type: str) -> Dict[str, Any]:
        """暂停Worker"""
        self._pause_flags[name] = True
        return {"success": True, "message": f"Worker已暂停: {name}"}

    def _resume_worker(self, name: str) -> Dict[str, Any]:
        """恢复Worker"""
        self._pause_flags[name] = False
        return {"success": True, "message": f"Worker已恢复: {name}"}

    def _stop_worker(self, name: str, graceful: bool) -> Dict[str, Any]:
        """停止Worker"""
        return {"success": True, "message": f"Worker停止: {name}"}


# 全局单例
_manager_instance = None
_manager_lock = threading.Lock()


def get_service_control_manager() -> ServiceControlManager:
    """获取服务控制管理器单例"""
    global _manager_instance
    if _manager_instance is None:
        with _manager_lock:
            if _manager_instance is None:
                _manager_instance = ServiceControlManager()
                _manager_instance.initialize()
    return _manager_instance
