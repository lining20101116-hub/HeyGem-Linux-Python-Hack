import gc
import os
import time
import threading
import queue
import tempfile
import uuid
import librosa
import soundfile as sf
import numpy as np
from modelscope.hub.snapshot_download import snapshot_download
import torch
from faster_whisper import WhisperModel
import pysubs2
import logging
from typing import List, Dict, Any
from flask import Flask, request, send_file, jsonify, Response
import json

# =======================
# 配置日志
# =======================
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
    compute_type = "int8"  # 推荐 GPU 使用 "float16"，CPU 可用 "int8"
    max_workers = 3
    request_timeout = 3600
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
        self.results = {}
        self.locks = {}
        self._initialized = True

        os.makedirs(self.config.cache_dir, exist_ok=True)
        self._download_model()
        self._load_model()
        self._start_workers()

    def _download_model(self):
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
            
            logger.info(f"📊 原始音频信息 - 采样率: {original_sr}Hz, 长度: {len(y)/original_sr:.2f}s")
            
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
            if file_path and os.path.exists(file_path) and ("processed_" in os.path.basename(file_path) or "temp_" in os.path.basename(file_path)):
                os.remove(file_path)
        except Exception as e:
            logger.warning(f"⚠️ 清理临时文件失败: {e}")
    def _split_text_into_lines(self, text: str, max_chars: int = 12) -> List[str]:
        """
        将一段文本按最大字符数切分为多行，优先在标点/空格处断开，且移除所有标点。
        """
        # 1. 移除所有标点符号
        PUNCTUATION = '，。！？；：""''（）【】《》〈〉‘’“”…—–.!?,:;()[]{} \n\r\t'
        cleaned = ''.join(ch for ch in text if ch not in PUNCTUATION)

        if not cleaned:
            return []

        lines = []
        current = ""

        for char in cleaned:
            # 如果加上这个字会超长，就先提交当前行
            if len(current) + 1 > max_chars:
                lines.append(current)
                current = char
            else:
                current += char

        if current:
            lines.append(current)

        return lines
    def _worker(self):
        while True:
            try:
                task_data = self.task_queue.get(timeout=30)
                if task_data is None:
                    break
                    
                task_id, audio_file, output_srt, is_temp_file = task_data
                
                logger.info(f"🔄 处理任务 {task_id}: {audio_file}")
                
                # 预处理音频
                processed_audio = None
                try:
                    processed_audio = self._preprocess_audio(audio_file)
                    
                    # 使用优化后的转录参数
                    segments, info = self.model.transcribe(
                        processed_audio,
                        beam_size=10,  # 增加beam size提高准确性
                        language="zh",
                        vad_filter=True,
                        vad_parameters=dict(
                            min_silence_duration_ms=300,
                            speech_pad_ms=200
                        ),
                        word_timestamps=True,
                        temperature=0.0,  # 确定性输出
                        best_of=5,  # 增加候选数量
                        patience=1.0  # 耐心参数
                    )

                    logger.info(f"📝 检测到语言: {info.language}, 概率: {info.language_probability:.2f}")

                    subs = pysubs2.SSAFile()
                    for seg in segments:
                        if not hasattr(seg, "words") or not seg.words:
                            text = seg.text.strip()
                            if text:
                                lines = self._split_text_into_lines(text, max_chars=12)
                                total_duration = seg.end - seg.start  # 秒
                                if len(lines) == 0:
                                    continue
                                # 平均分配时间（简单策略）
                                avg_duration_per_line = total_duration / len(lines)
                                for i, line in enumerate(lines):
                                    if not line.strip():
                                        continue
                                    start = int((seg.start + i * avg_duration_per_line) * 1000)
                                    end = int((seg.start + (i + 1) * avg_duration_per_line) * 1000)
                                    # 防止 end 超过 seg.end
                                    if i == len(lines) - 1:
                                        end = int(seg.end * 1000)
                                    subs.append(pysubs2.SSAEvent(start=start, end=end, text=line))
                            continue
                        # 定义要移除的标点（用于清洗显示文本）
                        PUNCTUATION_TO_REMOVE = set('，。！？；：""''（）【】《》〈〉‘’“”…—–.!?,:;()[]{}')

                        # 定义用于判断“是否应断句”的结束标点（保留原逻辑）
                        END_PUNCTUATION = {
                            '。', '！', '？', '…', '；', '：', '”', '’', '）', '】', '}', ']', ')',
                            '.', '!', '?', '"', '}', ']', ')'
                        }
                        # 按词切分，组合成小粒度字幕
                        max_duration = 4000  # 最大持续时间（ms）
                        max_chars = 20       # 最大字符数
                        current_text = ""
                        current_start = None
                        current_end = None

                        for word_info in seg.words:
                            raw_word = word_info.word  # 原始带标点的词
                            start_ms = int(word_info.start * 1000)
                            end_ms = int(word_info.end * 1000)

                            # 清洗：移除所有标点，仅保留文字内容
                            cleaned_word = ''.join(ch for ch in raw_word if ch not in PUNCTUATION_TO_REMOVE)

                            # 跳过纯标点词（如单独的 "，" 或 "。"）
                            if not cleaned_word.strip():
                                # 但仍可能触发断句（比如遇到句号）
                                if raw_word.strip() and any(ch in END_PUNCTUATION for ch in raw_word):
                                    should_split = True
                                else:
                                    continue
                            else:
                                # 判断是否需要断句
                                should_split = (
                                    (current_start is not None and (end_ms - current_start) > max_duration) or
                                    (current_text and len(current_text + cleaned_word) > max_chars) or
                                    (raw_word.strip() and any(ch in END_PUNCTUATION for ch in raw_word))
                                )

                            if should_split:
                                if current_text.strip():
                                    subs.append(pysubs2.SSAEvent(
                                        start=current_start,
                                        end=current_end,
                                        text=current_text.strip()
                                    ))
                                # 开启新片段
                                current_text = cleaned_word
                                current_start = start_ms
                                current_end = end_ms
                            else:
                                if current_start is None:
                                    current_start = start_ms
                                current_text += cleaned_word
                                current_end = end_ms

                        # 添加最后一段
                        if current_text.strip():
                            subs.append(pysubs2.SSAEvent(
                                start=current_start,
                                end=current_end,
                                text=current_text.strip()
                            ))

                    os.makedirs(os.path.dirname(output_srt), exist_ok=True)
                    subs.save(output_srt, encoding="utf-8")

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
                    if is_temp_file and os.path.exists(audio_file):
                        try:
                            os.unlink(audio_file)
                            logger.info(f"已删除原始临时文件: {audio_file}")
                        except Exception as e:
                            logger.error(f"删除原始临时文件失败: {e}")
                    
                    # 清理预处理后的临时文件
                    if processed_audio and processed_audio != audio_file and os.path.exists(processed_audio):
                        try:
                            os.unlink(processed_audio)
                            logger.info(f"已删除预处理临时文件: {processed_audio}")
                        except Exception as e:
                            logger.error(f"删除预处理临时文件失败: {e}")

                self.task_queue.task_done()

            except queue.Empty:
                continue

    def _start_workers(self):
        for i in range(self.config.max_workers):
            worker = threading.Thread(target=self._worker, daemon=True, name=f"WhisperWorker-{i}")
            worker.start()
            self.workers.append(worker)
        logger.info(f"✅ 启动 {self.config.max_workers} 个工作线程")

    def submit_task(self, audio_file: str, output_srt: str = None, is_temp_file: bool = False) -> str:
        if not os.path.exists(audio_file):
            raise FileNotFoundError(f"音频文件不存在: {audio_file}")

        # 使用UUID生成更唯一的任务ID
        task_id = f"task_{int(time.time()*1000)}_{uuid.uuid4().hex[:8]}"
        
        if output_srt is None:
            base_name = os.path.splitext(os.path.basename(audio_file))[0]
            output_srt = os.path.abspath(f"./output/{base_name}.srt")

        with threading.Lock():
            self.results[task_id] = {
                "status": "pending",
                "output_path": output_srt,
                "message": "等待处理",
                "submit_time": time.time()
            }
            self.locks[task_id] = threading.Lock()

        self.task_queue.put((task_id, audio_file, output_srt, is_temp_file))
        logger.info(f"✅ 已提交任务 {task_id}")
        return task_id

    def get_task_status(self, task_id: str) -> Dict[str, Any]:
        if task_id not in self.results:
            return {"status": "not_found", "message": "任务不存在"}

        result = self.results[task_id].copy()
        if result["status"] == "pending" and time.time() - result["submit_time"] > self.config.request_timeout:
            result["status"] = "timeout"
            result["message"] = "任务处理超时"
        return result

    def wait_for_task(self, task_id: str, timeout: int = None) -> Dict[str, Any]:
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
# Flask HTTP 接口
# =======================
app = Flask(__name__)
whisper_service = WhisperService()

# 确保输出目录存在
os.makedirs("./output", exist_ok=True)


@app.route('/transcribe/stream', methods=['POST'])
def transcribe_stream():
    """
    接口一：接收音频流，返回 SRT 字幕文件
    Content-Type: audio/*
    """
    temp_path = None
    try:
        if 'audio' in request.files:
            audio_file = request.files['audio']
            # 创建临时文件保存上传的音频
            fd, temp_path = tempfile.mkstemp(suffix='.wav')
            os.close(fd)
            audio_file.save(temp_path)
        else:
            audio_data = request.get_data()
            if not audio_data:
                return jsonify({"error": "无音频数据"}), 400

            # 创建临时文件
            fd, temp_path = tempfile.mkstemp(suffix='.wav')
            os.close(fd)
            with open(temp_path, 'wb') as f:
                f.write(audio_data)

        if not temp_path or not os.path.exists(temp_path):
            return jsonify({"error": "处理音频数据失败"}), 500

        # 提交任务，标记为临时文件
        task_id = whisper_service.submit_task(temp_path, is_temp_file=True)

        # 等待完成
        result = whisper_service.wait_for_task(task_id, timeout=3600)

        if result["status"] == "completed":
            srt_path = result["output_path"]
            if os.path.exists(srt_path):
                return send_file(
                    srt_path,
                    mimetype="text/plain",
                    as_attachment=True,
                    download_name=os.path.basename(srt_path)
                )
            else:
                return jsonify({"error": "字幕文件未生成"}), 500
        else:
            return jsonify({"error": result["message"]}), 500

    except Exception as e:
        logger.error(f"处理音频流失败: {e}")
        return jsonify({"error": f"处理失败: {str(e)}"}), 500
    finally:
        # 确保临时文件被清理
        if temp_path and os.path.exists(temp_path):
            try:
                os.unlink(temp_path)
            except Exception as e:
                logger.error(f"清理临时文件失败: {e}")


@app.route('/transcribe/file', methods=['POST'])
def transcribe_file():
    """
    接口二：接收 JSON，包含 audio_path 和 output_srt（可选）
    返回 JSON 结果
    """
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "请求体必须是 JSON"}), 400

        audio_path = data.get("audio_path")
        output_srt = data.get("output_srt")

        if not audio_path:
            return jsonify({"error": "缺少 audio_path 参数"}), 400

        if not os.path.exists(audio_path):
            return jsonify({"error": f"音频文件不存在: {audio_path}"}), 404

        task_id = whisper_service.submit_task(audio_path, output_srt)
        result = whisper_service.wait_for_task(task_id, timeout=3600)

        response_data = {
            "task_id": task_id,
            "status": result["status"],
            "output_path": result.get("output_path"),
            "message": result["message"]
        }
        
        # 添加语言信息
        if "language" in result:
            response_data["language"] = result["language"]
            response_data["language_probability"] = result.get("language_probability", 0)
        if torch.cuda.is_available():
            try:
                torch.cuda.empty_cache()
                gc.collect()
                allocated = torch.cuda.memory_allocated() / 1024 / 1024
                logger.info(f"🧹 已清理GPU缓存，当前使用: {allocated:.1f}MB")
            except Exception as e:
                logger.warning(f"⚠️ 清理GPU内存失败: {e}")
        return jsonify(response_data)

    except Exception as e:
        logger.error(f"处理文件请求失败: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/task/<task_id>', methods=['GET'])
def get_task_status(task_id):
    """获取任务状态"""
    try:
        status = whisper_service.get_task_status(task_id)
        return jsonify(status)
    except Exception as e:
        logger.error(f"获取任务状态失败: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/health', methods=['GET'])
def health():
    """健康检查"""
    return jsonify({
        "status": "healthy", 
        "model_loaded": whisper_service.model is not None,
        "config": {
            "target_sample_rate": whisper_service.config.target_sample_rate,
            "target_bit_depth": whisper_service.config.target_bit_depth,
            "normalize_audio": whisper_service.config.normalize_audio,
            "noise_reduction": whisper_service.config.noise_reduction
        }
    })


# =======================
# 启动服务
# =======================
if __name__ == "__main__":
    print("🚀 启动 Whisper HTTP 服务...")
    print("👉 接口1 (音频流): POST /transcribe/stream")
    print("👉 接口2 (本地文件): POST /transcribe/file")
    print("👉 任务状态: GET /task/<task_id>")
    print("👉 健康检查: GET /health")
    print("✅ 音频预处理功能已启用:")
    print(f"   - 目标采样率: {Config.target_sample_rate}Hz")
    print(f"   - 目标比特深度: {Config.target_bit_depth}位")
    print(f"   - 音频归一化: {Config.normalize_audio}")
    print(f"   - 噪声抑制: {Config.noise_reduction}")
    
    app.run(host="0.0.0.0", port=8883, threaded=True)