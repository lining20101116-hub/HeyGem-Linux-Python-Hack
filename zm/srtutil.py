import os
import time
import threading
import queue
from modelscope.hub.snapshot_download import snapshot_download
from faster_whisper import WhisperModel
import pysubs2
import logging
from typing import List, Dict, Any

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("WhisperService")

# =======================
# 配置参数
# =======================
class Config:
    model_id = "keepitsimple/faster-whisper-large-v3"
    revision = "master"
    cache_dir = "./modelscope_models"
    device = "cuda"  # 或 "cpu"
    compute_type = "int8"  # GPU可用"float16"
    max_workers = 3  # 最大并行处理数
    request_timeout = 3600  # 请求超时时间(秒)

# =======================
# Whisper 服务类
# =======================
class WhisperService:
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(WhisperService, cls).__new__(cls)
                cls._instance._initialized = False
            return cls._instance
            
    def __init__(self):
        if self._initialized:
            return
            
        self.config = Config()
        self.model = None
        self.task_queue = queue.Queue()
        self.workers = []
        self.results = {}  # 存储任务结果
        self.locks = {}  # 每个任务的锁
        self._initialized = True
        
        # 确保目录存在
        os.makedirs(self.config.cache_dir, exist_ok=True)
        
        # 下载并加载模型
        self._download_model()
        self._load_model()
        
        # 启动工作线程
        self._start_workers()
    
    def _download_model(self):
        """下载模型"""
        logger.info("🔄 正在从魔搭下载模型...")
        try:
            model_dir = snapshot_download(
                model_id=self.config.model_id,
                revision=self.config.revision,
                cache_dir=self.config.cache_dir
            )
            logger.info(f"✅ 模型已下载到: {model_dir}")
            return model_dir
        except Exception as e:
            logger.error(f"❌ 下载失败: {e}")
            raise
    
    def _load_model(self):
        """加载模型到GPU"""
        logger.info("🔄 加载 Whisper 模型...")
        try:
            model_dir = os.path.join(self.config.cache_dir, self.config.model_id)
            self.model = WhisperModel(
                model_dir,
                device=self.config.device,
                compute_type=self.config.compute_type
            )
            logger.info("✅ 模型加载成功")
        except Exception as e:
            logger.error(f"❌ 模型加载失败: {e}")
            raise
    
    def _worker(self):
        """工作线程函数"""
        while True:
            try:
                # 获取任务
                task_id, audio_file, output_srt = self.task_queue.get(timeout=30)
                if task_id is None:  # 退出信号
                    break
                    
                logger.info(f"🔄 处理任务 {task_id}: {audio_file}")
                
                # 执行转录
                try:
                    segments, _ = self.model.transcribe(
                        audio_file,
                        beam_size=5,
                        language="zh",
                        vad_filter=True,
                        word_timestamps=False
                    )
                    
                    # 生成字幕
                    subs = pysubs2.SSAFile()
                    for seg in segments:
                        start = int(seg.start * 1000)
                        end = int(seg.end * 1000)
                        text = seg.text.strip()
                        subs.append(pysubs2.SSAEvent(start=start, end=end, text=text))
                    
                    # 保存字幕
                    subs.save(output_srt, encoding="utf-8")
                    
                    # 存储结果
                    with self.locks[task_id]:
                        self.results[task_id] = {
                            "status": "completed",
                            "output_path": output_srt,
                            "message": "转录成功"
                        }
                        
                    logger.info(f"✅ 任务 {task_id} 完成: {output_srt}")
                    
                except Exception as e:
                    with self.locks[task_id]:
                        self.results[task_id] = {
                            "status": "error",
                            "output_path": None,
                            "message": f"转录失败: {str(e)}"
                        }
                    logger.error(f"❌ 任务 {task_id} 失败: {e}")
                
                # 标记任务完成
                self.task_queue.task_done()
                
            except queue.Empty:
                # 超时，检查是否应该退出
                continue
    
    def _start_workers(self):
        """启动工作线程"""
        for i in range(self.config.max_workers):
            worker = threading.Thread(target=self._worker, daemon=True, name=f"WhisperWorker-{i}")
            worker.start()
            self.workers.append(worker)
        logger.info(f"✅ 启动 {self.config.max_workers} 个工作线程")
    
    def submit_task(self, audio_file: str, output_srt: str = None) -> str:
        """提交转录任务"""
        if not os.path.exists(audio_file):
            raise FileNotFoundError(f"音频文件不存在: {audio_file}")
            
        # 生成任务ID
        task_id = f"task_{int(time.time()*1000)}_{hash(audio_file)}"
        
        # 设置输出路径
        if output_srt is None:
            base_name = os.path.splitext(os.path.basename(audio_file))[0]
            output_srt = f"{base_name}.srt"
        
        # 初始化任务状态
        with threading.Lock():
            self.results[task_id] = {
                "status": "pending",
                "output_path": output_srt,
                "message": "等待处理",
                "submit_time": time.time()
            }
            self.locks[task_id] = threading.Lock()
        
        # 提交任务到队列
        self.task_queue.put((task_id, audio_file, output_srt))
        
        logger.info(f"✅ 已提交任务 {task_id}")
        return task_id
    
    def get_task_status(self, task_id: str) -> Dict[str, Any]:
        """获取任务状态"""
        if task_id not in self.results:
            return {"status": "not_found", "message": "任务不存在"}
        
        result = self.results[task_id].copy()
        
        # 检查超时
        if result["status"] == "pending" and time.time() - result["submit_time"] > self.config.request_timeout:
            result["status"] = "timeout"
            result["message"] = "任务处理超时"
        
        return result
    
    def wait_for_task(self, task_id: str, timeout: int = None) -> Dict[str, Any]:
        """等待任务完成"""
        if timeout is None:
            timeout = self.config.request_timeout
        
        start_time = time.time()
        while time.time() - start_time < timeout:
            status = self.get_task_status(task_id)
            if status["status"] in ["completed", "error", "timeout"]:
                return status
            time.sleep(0.5)
        
        return {"status": "timeout", "message": "等待任务超时"}

# =======================
# 使用示例
# =======================
if __name__ == "__main__":
    # 初始化服务
    service = WhisperService()
    
    # 示例音频文件列表
    audio_files = [
        "/mnt/public/HeyGem-Linux-Python-Hack/result/audio.mp3",
        "/mnt/public/HeyGem-Linux-Python-Hack/result/36e14770-464d-4e7e-a3a8-0c41409b8301.wav",
        # 添加更多文件...
    ]
    
    # 提交任务
    task_ids = []
    for audio_file in audio_files:
        if os.path.exists(audio_file):
            task_id = service.submit_task(audio_file)
            task_ids.append(task_id)
        else:
            logger.warning(f"文件不存在: {audio_file}")
    
    # 等待所有任务完成
    for task_id in task_ids:
        result = service.wait_for_task(task_id)
        if result["status"] == "completed":
            logger.info(f"任务 {task_id} 完成, 输出: {result['output_path']}")
        else:
            logger.error(f"任务 {task_id} 失败: {result['message']}")