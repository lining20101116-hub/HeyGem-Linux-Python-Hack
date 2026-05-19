"""
音频尾部静音处理模块

解决网感效果处理后片尾无声问题

功能:
1. 方案一：后处理静音检测裁剪 - 使用FFmpeg silencedetect检测并裁剪末尾静音
2. 方案二：音视频时长对齐 - 预处理确保音视频时长一致
3. 方案三：智能波形分析 - 使用音频能量分析定位有效边界
"""

import os
import subprocess
import json
import re
import struct
import wave
from typing import Optional, Tuple, List, Dict, Any
from dataclasses import dataclass
from datetime import datetime

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


@dataclass
class SilenceInfo:
    """静音区域信息"""
    start: float  # 开始时间(秒)
    end: float    # 结束时间(秒)
    duration: float  # 持续时间(秒)


@dataclass
class TrimResult:
    """裁剪结果"""
    success: bool
    output_path: str
    original_duration: float
    trimmed_duration: float
    removed_duration: float
    method: str  # silence_detect / duration_align / waveform_analysis
    message: str


class AudioTailTrimmer:
    """音频尾部静音处理器"""

    # 默认静音检测参数
    DEFAULT_SILENCE_THRESHOLD = -50  # dB，低于此值视为静音
    DEFAULT_MIN_SILENCE_DURATION = 0.3  # 秒，最小静音持续时间
    DEFAULT_TAIL_BUFFER = 0.1  # 秒，保留的尾部缓冲区

    TEMP_DIR = "temp/audio_trim"

    def __init__(self, ffmpeg_path: str = "ffmpeg", ffprobe_path: str = "ffprobe"):
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path
        os.makedirs(self.TEMP_DIR, exist_ok=True)

    # ==================== 方案一：静音检测裁剪 ====================

    def detect_silence(self, video_path: str,
                       threshold_db: float = None,
                       min_duration: float = None) -> List[SilenceInfo]:
        """
        检测视频中的静音区域

        Args:
            video_path: 视频文件路径
            threshold_db: 静音阈值(dB)，默认-50dB
            min_duration: 最小静音持续时间(秒)，默认0.3秒

        Returns:
            静音区域列表
        """
        if threshold_db is None:
            threshold_db = self.DEFAULT_SILENCE_THRESHOLD
        if min_duration is None:
            min_duration = self.DEFAULT_MIN_SILENCE_DURATION

        try:
            cmd = [
                self.ffmpeg_path,
                '-i', video_path,
                '-af', f'silencedetect=noise={threshold_db}dB:d={min_duration}',
                '-f', 'null',
                '-'
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            stderr = result.stderr

            # 解析静音检测输出
            silences = []
            silence_start = None

            # 匹配 silence_start 和 silence_end
            for line in stderr.split('\n'):
                if 'silence_start:' in line:
                    match = re.search(r'silence_start:\s*([\d.]+)', line)
                    if match:
                        silence_start = float(match.group(1))
                elif 'silence_end:' in line and silence_start is not None:
                    match = re.search(r'silence_end:\s*([\d.]+)', line)
                    if match:
                        silence_end = float(match.group(1))
                        duration_match = re.search(r'silence_duration:\s*([\d.]+)', line)
                        duration = float(duration_match.group(1)) if duration_match else silence_end - silence_start

                        silences.append(SilenceInfo(
                            start=silence_start,
                            end=silence_end,
                            duration=duration
                        ))
                        silence_start = None

            # 处理未闭合的静音（视频末尾的静音）
            if silence_start is not None:
                video_duration = self.get_video_duration(video_path)
                if video_duration > 0:
                    silences.append(SilenceInfo(
                        start=silence_start,
                        end=video_duration,
                        duration=video_duration - silence_start
                    ))

            return silences

        except subprocess.TimeoutExpired:
            logger.error(f"静音检测超时: {video_path}")
            return []
        except Exception as e:
            logger.error(f"静音检测失败: {e}")
            return []

    def detect_tail_silence(self, video_path: str,
                            threshold_db: float = None,
                            min_duration: float = None) -> Optional[SilenceInfo]:
        """
        检测视频末尾的静音区域

        Args:
            video_path: 视频文件路径
            threshold_db: 静音阈值(dB)
            min_duration: 最小静音持续时间(秒)

        Returns:
            末尾静音信息，如果没有则返回None
        """
        silences = self.detect_silence(video_path, threshold_db, min_duration)

        if not silences:
            return None

        video_duration = self.get_video_duration(video_path)
        if video_duration <= 0:
            return None

        # 获取最后一个静音区域
        last_silence = silences[-1]

        # 检查是否延续到视频末尾（允许0.1秒误差）
        if abs(last_silence.end - video_duration) < 0.1:
            return last_silence

        return None

    def trim_tail_silence(self, video_path: str, output_path: str = None,
                          threshold_db: float = None,
                          min_duration: float = None,
                          tail_buffer: float = None) -> TrimResult:
        """
        方案一：检测并裁剪末尾静音

        Args:
            video_path: 输入视频路径
            output_path: 输出视频路径（可选，默认覆盖原文件）
            threshold_db: 静音阈值(dB)
            min_duration: 最小静音持续时间(秒)
            tail_buffer: 保留的尾部缓冲区(秒)

        Returns:
            裁剪结果
        """
        if tail_buffer is None:
            tail_buffer = self.DEFAULT_TAIL_BUFFER

        original_duration = self.get_video_duration(video_path)

        if original_duration <= 0:
            return TrimResult(
                success=False,
                output_path=video_path,
                original_duration=0,
                trimmed_duration=0,
                removed_duration=0,
                method="silence_detect",
                message="无法获取视频时长"
            )

        # 检测末尾静音
        tail_silence = self.detect_tail_silence(video_path, threshold_db, min_duration)

        if not tail_silence:
            logger.info(f"[静音检测] 未检测到末尾静音: {video_path}")
            return TrimResult(
                success=True,
                output_path=video_path,
                original_duration=original_duration,
                trimmed_duration=original_duration,
                removed_duration=0,
                method="silence_detect",
                message="未检测到末尾静音，无需裁剪"
            )

        # 计算裁剪点（保留缓冲区）
        trim_point = tail_silence.start + tail_buffer

        # 如果静音太短（小于0.5秒），不裁剪
        if tail_silence.duration < 0.5:
            logger.info(f"[静音检测] 末尾静音太短({tail_silence.duration:.2f}s)，跳过裁剪")
            return TrimResult(
                success=True,
                output_path=video_path,
                original_duration=original_duration,
                trimmed_duration=original_duration,
                removed_duration=0,
                method="silence_detect",
                message=f"末尾静音太短({tail_silence.duration:.2f}s)，跳过裁剪"
            )

        logger.info(f"[静音检测] 检测到末尾静音: {tail_silence.start:.2f}s - {tail_silence.end:.2f}s ({tail_silence.duration:.2f}s)")
        logger.info(f"[静音检测] 裁剪点: {trim_point:.2f}s")

        # 执行裁剪
        if output_path is None:
            # 临时文件
            temp_output = os.path.join(self.TEMP_DIR, f"trimmed_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4")
        else:
            temp_output = output_path

        success = self._trim_video(video_path, temp_output, 0, trim_point)

        if success:
            # 如果没有指定输出路径，替换原文件
            if output_path is None:
                import shutil
                shutil.move(temp_output, video_path)
                final_output = video_path
            else:
                final_output = temp_output

            trimmed_duration = self.get_video_duration(final_output)
            removed_duration = original_duration - trimmed_duration

            logger.info(f"[静音检测] 裁剪成功: 移除了 {removed_duration:.2f}s 的末尾静音")

            return TrimResult(
                success=True,
                output_path=final_output,
                original_duration=original_duration,
                trimmed_duration=trimmed_duration,
                removed_duration=removed_duration,
                method="silence_detect",
                message=f"成功裁剪末尾静音 {removed_duration:.2f}s"
            )
        else:
            return TrimResult(
                success=False,
                output_path=video_path,
                original_duration=original_duration,
                trimmed_duration=original_duration,
                removed_duration=0,
                method="silence_detect",
                message="裁剪失败"
            )

    # ==================== 方案二：音视频时长对齐 ====================

    def get_stream_durations(self, video_path: str) -> Dict[str, float]:
        """
        获取视频和音频流的时长

        Returns:
            {"video": 视频时长, "audio": 音频时长, "container": 容器时长}
        """
        try:
            cmd = [
                self.ffprobe_path,
                '-v', 'quiet',
                '-print_format', 'json',
                '-show_format',
                '-show_streams',
                video_path
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            data = json.loads(result.stdout)

            durations = {
                "video": 0,
                "audio": 0,
                "container": float(data.get('format', {}).get('duration', 0))
            }

            for stream in data.get('streams', []):
                stream_duration = float(stream.get('duration', 0))
                if stream.get('codec_type') == 'video':
                    durations['video'] = max(durations['video'], stream_duration)
                elif stream.get('codec_type') == 'audio':
                    durations['audio'] = max(durations['audio'], stream_duration)

            return durations

        except Exception as e:
            logger.error(f"获取流时长失败: {e}")
            return {"video": 0, "audio": 0, "container": 0}

    def align_audio_video_duration(self, video_path: str, output_path: str = None) -> TrimResult:
        """
        方案二：对齐音视频时长

        如果音频比视频短，会在音频末尾补静音
        如果视频比音频短，会裁剪视频到音频时长

        Args:
            video_path: 输入视频路径
            output_path: 输出视频路径

        Returns:
            处理结果
        """
        durations = self.get_stream_durations(video_path)

        video_duration = durations['video']
        audio_duration = durations['audio']
        container_duration = durations['container']

        if video_duration == 0 or audio_duration == 0:
            return TrimResult(
                success=False,
                output_path=video_path,
                original_duration=container_duration,
                trimmed_duration=container_duration,
                removed_duration=0,
                method="duration_align",
                message="无法获取音视频流时长"
            )

        diff = abs(video_duration - audio_duration)

        # 如果差异小于0.1秒，认为已对齐
        if diff < 0.1:
            logger.info(f"[时长对齐] 音视频时长已对齐 (差异: {diff:.3f}s)")
            return TrimResult(
                success=True,
                output_path=video_path,
                original_duration=container_duration,
                trimmed_duration=container_duration,
                removed_duration=0,
                method="duration_align",
                message="音视频时长已对齐，无需处理"
            )

        logger.info(f"[时长对齐] 视频: {video_duration:.2f}s, 音频: {audio_duration:.2f}s, 差异: {diff:.2f}s")

        if output_path is None:
            temp_output = os.path.join(self.TEMP_DIR, f"aligned_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4")
        else:
            temp_output = output_path

        # 取较短的时长作为目标
        target_duration = min(video_duration, audio_duration)

        success = self._trim_video(video_path, temp_output, 0, target_duration)

        if success:
            if output_path is None:
                import shutil
                shutil.move(temp_output, video_path)
                final_output = video_path
            else:
                final_output = temp_output

            trimmed_duration = self.get_video_duration(final_output)
            removed_duration = container_duration - trimmed_duration

            logger.info(f"[时长对齐] 对齐成功: {container_duration:.2f}s -> {trimmed_duration:.2f}s")

            return TrimResult(
                success=True,
                output_path=final_output,
                original_duration=container_duration,
                trimmed_duration=trimmed_duration,
                removed_duration=removed_duration,
                method="duration_align",
                message=f"音视频时长已对齐，裁剪了 {removed_duration:.2f}s"
            )
        else:
            return TrimResult(
                success=False,
                output_path=video_path,
                original_duration=container_duration,
                trimmed_duration=container_duration,
                removed_duration=0,
                method="duration_align",
                message="时长对齐处理失败"
            )

    # ==================== 方案三：智能波形分析 ====================

    def analyze_audio_energy(self, video_path: str, window_size: float = 0.1) -> List[Tuple[float, float]]:
        """
        分析音频能量曲线

        Args:
            video_path: 视频文件路径
            window_size: 分析窗口大小(秒)

        Returns:
            [(时间点, 能量值), ...]
        """
        try:
            # 提取音频为WAV
            temp_wav = os.path.join(self.TEMP_DIR, "temp_audio.wav")

            cmd = [
                self.ffmpeg_path, '-y',
                '-i', video_path,
                '-vn',
                '-acodec', 'pcm_s16le',
                '-ar', '16000',
                '-ac', '1',
                temp_wav
            ]

            result = subprocess.run(cmd, capture_output=True, timeout=60)

            if not os.path.exists(temp_wav):
                logger.error("音频提取失败")
                return []

            # 分析WAV文件
            energy_curve = []

            with wave.open(temp_wav, 'rb') as wav:
                sample_rate = wav.getframerate()
                n_channels = wav.getnchannels()
                sample_width = wav.getsampwidth()
                n_frames = wav.getnframes()

                window_frames = int(window_size * sample_rate)

                for i in range(0, n_frames, window_frames):
                    wav.setpos(i)
                    frames = wav.readframes(min(window_frames, n_frames - i))

                    if len(frames) == 0:
                        break

                    # 计算RMS能量
                    samples = struct.unpack(f'<{len(frames)//sample_width}h', frames)
                    rms = (sum(s*s for s in samples) / len(samples)) ** 0.5 if samples else 0

                    time_point = i / sample_rate
                    energy_curve.append((time_point, rms))

            # 清理临时文件
            if os.path.exists(temp_wav):
                os.remove(temp_wav)

            return energy_curve

        except Exception as e:
            logger.error(f"音频能量分析失败: {e}")
            return []

    def find_audio_end_by_energy(self, video_path: str,
                                  energy_threshold: float = 100,
                                  min_silence_duration: float = 0.5) -> Optional[float]:
        """
        通过能量分析找到有效音频的结束点

        Args:
            video_path: 视频文件路径
            energy_threshold: 能量阈值，低于此值视为静音
            min_silence_duration: 最小静音持续时间

        Returns:
            有效音频结束时间点(秒)，如果无法确定则返回None
        """
        energy_curve = self.analyze_audio_energy(video_path)

        if not energy_curve:
            return None

        # 从后向前找到最后一个高能量点
        last_active_time = None

        for time_point, energy in reversed(energy_curve):
            if energy > energy_threshold:
                last_active_time = time_point
                break

        if last_active_time is None:
            # 整个音频都是静音
            return 0

        # 检查从last_active_time到末尾的静音时长
        video_duration = self.get_video_duration(video_path)
        tail_silence_duration = video_duration - last_active_time

        if tail_silence_duration >= min_silence_duration:
            logger.info(f"[波形分析] 检测到末尾静音: {last_active_time:.2f}s - {video_duration:.2f}s ({tail_silence_duration:.2f}s)")
            return last_active_time
        else:
            logger.info(f"[波形分析] 末尾静音太短 ({tail_silence_duration:.2f}s)，无需裁剪")
            return None

    def trim_by_waveform_analysis(self, video_path: str, output_path: str = None,
                                   energy_threshold: float = 100,
                                   min_silence_duration: float = 0.5,
                                   tail_buffer: float = None) -> TrimResult:
        """
        方案三：通过波形分析裁剪末尾静音

        Args:
            video_path: 输入视频路径
            output_path: 输出视频路径
            energy_threshold: 能量阈值
            min_silence_duration: 最小静音持续时间
            tail_buffer: 保留的尾部缓冲区(秒)

        Returns:
            裁剪结果
        """
        if tail_buffer is None:
            tail_buffer = self.DEFAULT_TAIL_BUFFER

        original_duration = self.get_video_duration(video_path)

        if original_duration <= 0:
            return TrimResult(
                success=False,
                output_path=video_path,
                original_duration=0,
                trimmed_duration=0,
                removed_duration=0,
                method="waveform_analysis",
                message="无法获取视频时长"
            )

        # 通过波形分析找到音频结束点
        audio_end = self.find_audio_end_by_energy(video_path, energy_threshold, min_silence_duration)

        if audio_end is None:
            logger.info(f"[波形分析] 未检测到需要裁剪的末尾静音")
            return TrimResult(
                success=True,
                output_path=video_path,
                original_duration=original_duration,
                trimmed_duration=original_duration,
                removed_duration=0,
                method="waveform_analysis",
                message="未检测到需要裁剪的末尾静音"
            )

        # 计算裁剪点（加上缓冲区）
        trim_point = audio_end + tail_buffer

        if output_path is None:
            temp_output = os.path.join(self.TEMP_DIR, f"waveform_trimmed_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4")
        else:
            temp_output = output_path

        success = self._trim_video(video_path, temp_output, 0, trim_point)

        if success:
            if output_path is None:
                import shutil
                shutil.move(temp_output, video_path)
                final_output = video_path
            else:
                final_output = temp_output

            trimmed_duration = self.get_video_duration(final_output)
            removed_duration = original_duration - trimmed_duration

            logger.info(f"[波形分析] 裁剪成功: 移除了 {removed_duration:.2f}s 的末尾静音")

            return TrimResult(
                success=True,
                output_path=final_output,
                original_duration=original_duration,
                trimmed_duration=trimmed_duration,
                removed_duration=removed_duration,
                method="waveform_analysis",
                message=f"成功裁剪末尾静音 {removed_duration:.2f}s"
            )
        else:
            return TrimResult(
                success=False,
                output_path=video_path,
                original_duration=original_duration,
                trimmed_duration=original_duration,
                removed_duration=0,
                method="waveform_analysis",
                message="波形分析裁剪失败"
            )

    # ==================== 综合处理方法 ====================

    def auto_trim_tail_silence(self, video_path: str, output_path: str = None,
                                method: str = "auto") -> TrimResult:
        """
        自动裁剪末尾静音（综合使用多种方案）

        Args:
            video_path: 输入视频路径
            output_path: 输出视频路径
            method: 处理方法
                - "auto": 自动选择（推荐）
                - "silence_detect": 仅使用静音检测
                - "duration_align": 仅使用时长对齐
                - "waveform": 仅使用波形分析
                - "all": 依次尝试所有方法

        Returns:
            裁剪结果
        """
        logger.info(f"[自动裁剪] 开始处理: {video_path}")
        logger.info(f"[自动裁剪] 方法: {method}")

        if method == "silence_detect":
            return self.trim_tail_silence(video_path, output_path)
        elif method == "duration_align":
            return self.align_audio_video_duration(video_path, output_path)
        elif method == "waveform":
            return self.trim_by_waveform_analysis(video_path, output_path)
        elif method == "all" or method == "auto":
            # 依次尝试：先静音检测，如果没效果再用波形分析
            result = self.trim_tail_silence(video_path, output_path)

            if result.removed_duration > 0:
                return result

            # 静音检测没有裁剪，尝试波形分析
            logger.info("[自动裁剪] 静音检测无结果，尝试波形分析...")
            result = self.trim_by_waveform_analysis(video_path, output_path)

            if result.removed_duration > 0:
                return result

            # 最后检查时长对齐
            logger.info("[自动裁剪] 波形分析无结果，检查时长对齐...")
            result = self.align_audio_video_duration(video_path, output_path)

            return result
        else:
            return TrimResult(
                success=False,
                output_path=video_path,
                original_duration=0,
                trimmed_duration=0,
                removed_duration=0,
                method="unknown",
                message=f"未知的处理方法: {method}"
            )

    # ==================== 工具方法 ====================

    def get_video_duration(self, video_path: str) -> float:
        """获取视频时长"""
        try:
            cmd = [
                self.ffprobe_path,
                '-v', 'quiet',
                '-show_entries', 'format=duration',
                '-of', 'json',
                video_path
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            data = json.loads(result.stdout)
            return float(data.get('format', {}).get('duration', 0))

        except Exception as e:
            logger.error(f"获取视频时长失败: {e}")
            return 0

    def _trim_video(self, input_path: str, output_path: str,
                    start: float, end: float) -> bool:
        """裁剪视频"""
        try:
            cmd = [
                self.ffmpeg_path, '-y',
                '-i', input_path,
                '-ss', str(start),
                '-t', str(end - start),
                '-c:v', 'libx264',
                '-c:a', 'aac',
                '-avoid_negative_ts', 'make_zero',
                output_path
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            return result.returncode == 0 and os.path.exists(output_path)

        except Exception as e:
            logger.error(f"视频裁剪失败: {e}")
            return False

    def cleanup_temp_files(self):
        """清理临时文件"""
        try:
            import shutil
            if os.path.exists(self.TEMP_DIR):
                for f in os.listdir(self.TEMP_DIR):
                    fp = os.path.join(self.TEMP_DIR, f)
                    if os.path.isfile(fp):
                        os.remove(fp)
        except Exception as e:
            logger.warning(f"清理临时文件失败: {e}")


# ==================== 便捷函数 ====================

_trimmer = None

def get_trimmer() -> AudioTailTrimmer:
    """获取裁剪器单例"""
    global _trimmer
    if _trimmer is None:
        _trimmer = AudioTailTrimmer()
    return _trimmer


def trim_tail_silence(video_path: str, output_path: str = None,
                       method: str = "auto") -> TrimResult:
    """
    裁剪视频末尾静音（便捷函数）

    Args:
        video_path: 输入视频路径
        output_path: 输出视频路径（可选）
        method: 处理方法 (auto/silence_detect/duration_align/waveform/all)

    Returns:
        裁剪结果
    """
    return get_trimmer().auto_trim_tail_silence(video_path, output_path, method)


def detect_tail_silence(video_path: str) -> Optional[SilenceInfo]:
    """检测末尾静音（便捷函数）"""
    return get_trimmer().detect_tail_silence(video_path)


if __name__ == '__main__':
    import sys
    import logging

    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) > 1:
        video_path = sys.argv[1]
        method = sys.argv[2] if len(sys.argv) > 2 else "auto"

        print(f"\n{'='*60}")
        print(f"处理视频: {video_path}")
        print(f"方法: {method}")
        print(f"{'='*60}")

        result = trim_tail_silence(video_path, method=method)

        print(f"\n结果:")
        print(f"  成功: {result.success}")
        print(f"  方法: {result.method}")
        print(f"  原始时长: {result.original_duration:.2f}s")
        print(f"  处理后时长: {result.trimmed_duration:.2f}s")
        print(f"  移除时长: {result.removed_duration:.2f}s")
        print(f"  消息: {result.message}")
    else:
        print("用法: python audio_tail_trimmer.py <video_path> [method]")
        print("方法: auto, silence_detect, duration_align, waveform, all")
