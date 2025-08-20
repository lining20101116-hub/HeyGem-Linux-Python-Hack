import os
import time
import threading
import queue
import librosa
import soundfile as sf
import numpy as np
from modelscope.hub.snapshot_download import snapshot_download
from faster_whisper import WhisperModel
import pysubs2
import logging
import tempfile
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
    target_sample_rate = 16000  # Whisper 模型期望的采样率
    target_bit_depth = 16  # 目标比特深度 (16位)
    normalize_audio = True  # 是否进行音频归一化
    noise_reduction = True  # 是否进行简单的噪声抑制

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
    
    def _normalize_audio(self, audio_data):
        """音频归一化处理"""
        if self.config.normalize_audio:
            max_val = np.max(np.abs(audio_data))
            if max_val > 0:
                audio_data = audio_data / max_val * 0.9  # 避免削波
        return audio_data
    
    def _apply_noise_reduction(self, audio_data, sr):
        """简单的噪声抑制"""
        if self.config.noise_reduction and len(audio_data) > sr:  # 至少1秒的音频
            try:
                # 使用简单的谱减法进行噪声抑制
                from scipy import signal
                
                # 计算频谱
                f, t, Sxx = signal.spectrogram(audio_data, sr)
                
                # 简单的噪声估计（假设前0.5秒是噪声）
                noise_samples = min(int(0.5 * sr), len(audio_data) // 4)
                if noise_samples > 100:
                    noise_estimate = np.mean(np.abs(audio_data[:noise_samples]))
                    
                    # 应用简单的噪声门限
                    threshold = noise_estimate * 2.0
                    audio_data = np.where(np.abs(audio_data) < threshold, 
                                         audio_data * 0.3,  # 降低噪声部分
                                         audio_data)        # 保留语音部分
            except Exception as e:
                logger.warning(f"⚠️ 噪声抑制失败: {e}")
        
        return audio_data
    
    def _adjust_bit_depth(self, audio_data, original_bit_depth=16):
        """调整比特深度"""
        if original_bit_depth != self.config.target_bit_depth:
            # 将音频数据缩放到目标比特深度范围
            max_val = 2**(self.config.target_bit_depth - 1) - 1
            audio_data = np.clip(audio_data * max_val, -max_val, max_val)
            audio_data = audio_data.astype(np.int16 if self.config.target_bit_depth == 16 else np.int32)
        
        return audio_data
    
    def _preprocess_audio(self, audio_path):
        """完整的音频预处理流程"""
        try:
            # 创建临时文件
            temp_dir = tempfile.gettempdir()
            temp_file = os.path.join(temp_dir, f"processed_{os.path.basename(audio_path)}")
            
            # 使用 librosa 加载音频，保持原始采样率先分析
            y, original_sr = librosa.load(audio_path, sr=None)
            
            logger.info(f"📊 原始音频信息 - 采样率: {original_sr}Hz, 长度: {len(y)/original_sr:.2f}s, 比特深度: 16位")
            
            # 1. 音频归一化
            y = self._normalize_audio(y)
            
            # 2. 噪声抑制
            y = self._apply_noise_reduction(y, original_sr)
            
            # 3. 重采样到目标采样率
            if original_sr != self.config.target_sample_rate:
                y = librosa.resample(y, orig_sr=original_sr, target_sr=self.config.target_sample_rate)
                logger.info(f"🔄 重采样: {original_sr}Hz -> {self.config.target_sample_rate}Hz")
            
            # 4. 调整比特深度
            y = self._adjust_bit_depth(y)
            
            # 5. 保存处理后的音频
            sf.write(temp_file, y, self.config.target_sample_rate, subtype='PCM_16')
            
            # 计算处理后的比特率
            duration = len(y) / self.config.target_sample_rate
            file_size = os.path.getsize(temp_file)
            bitrate = (file_size * 8) / duration / 1000  # kbps
            
            logger.info(f"✅ 音频预处理完成 - 采样率: {self.config.target_sample_rate}Hz, 比特率: {bitrate:.0f}kbps")
            
            return temp_file
            
        except Exception as e:
            logger.warning(f"⚠️ 音频预处理失败，使用原始文件: {e}")
            return audio_path
    
    def _cleanup_temp_file(self, file_path):
        """清理临时文件"""
        try:
            if file_path and os.path.exists(file_path) and "processed_" in os.path.basename(file_path):
                os.remove(file_path)
        except Exception as e:
            logger.warning(f"⚠️ 清理临时文件失败: {e}")
    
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
                processed_audio = None
                try:
                    # 预处理音频
                    processed_audio = self._preprocess_audio(audio_file)
                    
                    # 添加详细的转录参数
                    segments, info = self.model.transcribe(
                        processed_audio,
                        beam_size=10,  # 增加beam size提高准确性
                        language="zh",
                        vad_filter=True,
                        vad_parameters=dict(
                            min_silence_duration_ms=500,
                            speech_pad_ms=200
                        ),
                        word_timestamps=False,
                        temperature=0.0,  # 确定性输出
                        best_of=5,  # 增加候选数量
                        patience=1.0  # 耐心参数
                    )
                    
                    logger.info(f"📝 检测到语言: {info.language}, 概率: {info.language_probability:.2f}")
                    
                    # 生成字幕
                    subs = pysubs2.SSAFile()
                    for seg in segments:
                        start = int(seg.start * 1000)
                        end = int(seg.end * 1000)
                        text = seg.text.strip()
                        if text:  # 只添加非空文本
                            subs.append(pysubs2.SSAEvent(start=start, end=end, text=text))
                            logger.debug(f"⏱️ {start/1000:.2f}-{end/1000:.2f}s: {text}")
                    
                    # 保存字幕
                    subs.save(output_srt, encoding="utf-8")
                    
                    # 存储结果
                    with self.locks[task_id]:
                        self.results[task_id] = {
                            "status": "completed",
                            "output_path": output_srt,
                            "message": "转录成功",
                            "language": info.language,
                            "language_probability": info.language_probability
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
                
                finally:
                    # 清理临时文件
                    if processed_audio and processed_audio != audio_file:
                        self._cleanup_temp_file(processed_audio)
                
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
        "/mnt/public/HeyGem-Linux-Python-Hack/temp/generated_audio.wav",
        "/mnt/public/HeyGem-Linux-Python-Hack/result/36e14770-464d-4e7e-a3a8-0c41409b8301.wav"
    ]
    
    # 提交任务
    task_ids = []
    for audio_file in audio_files:
        if os.path.exists(audio_file):
            task_id = service.submit_task(audio_file)
            task_ids.append(task_id)
            logger.info(f"提交任务: {audio_file} -> {task_id}")
        else:
            logger.warning(f"文件不存在: {audio_file}")
    
    # 等待所有任务完成
    for task_id in task_ids:
        result = service.wait_for_task(task_id)
        if result["status"] == "completed":
            logger.info(f"✅ 任务 {task_id} 完成, 输出: {result['output_path']}")
            if 'language' in result:
                logger.info(f"   检测语言: {result['language']}, 置信度: {result.get('language_probability', 0):.2f}")
        else:
            logger.error(f"❌ 任务 {task_id} 失败: {result['message']}")