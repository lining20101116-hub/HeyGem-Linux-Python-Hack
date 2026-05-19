# -*- coding: utf-8 -*-
"""
人声分离核心模块 - Demucs封装

提供高质量的人声/音轨分离功能，基于Demucs模型
支持2-stem（人声+伴奏）和4-stem（人声+鼓+贝斯+其他）分离模式
"""

import os
import torch
import torchaudio
import threading
import time as time_module
from pathlib import Path
from typing import List, Optional, Tuple, Dict, Callable
from dataclasses import dataclass

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

# 延迟导入Demucs（避免启动时加载）
_demucs_imported = False
def _ensure_demucs_imported():
    global _demucs_imported
    if not _demucs_imported:
        try:
            global get_model, apply_model
            from demucs.pretrained import get_model
            from demucs.apply import apply_model
            _demucs_imported = True
            logger.info("[VocalSeparation] Demucs模块导入成功")
        except ImportError as e:
            logger.error(f"[VocalSeparation] 无法导入Demucs: {e}")
            logger.error("请先安装: pip install demucs")
            raise


@dataclass
class SeparationResult:
    """人声分离结果"""
    success: bool
    vocals_path: Optional[str] = None
    accompaniment_path: Optional[str] = None
    drums_path: Optional[str] = None
    bass_path: Optional[str] = None
    other_path: Optional[str] = None
    error_message: Optional[str] = None
    processing_time: float = 0.0  # 秒


class ProgressSimulator:
    """
    进度模拟器 - 在长时间运行的任务期间模拟进度更新

    由于Demucs的apply_model不支持进度回调，使用此类在后台线程中
    模拟平滑的进度更新。
    """

    def __init__(
        self,
        callback: Callable[[int], None],
        start_progress: int,
        end_progress: int,
        estimated_duration: float,
        update_interval: float = 2.0
    ):
        """
        Args:
            callback: 进度回调函数
            start_progress: 起始进度 (0-100)
            end_progress: 结束进度 (0-100)
            estimated_duration: 预估处理时间（秒）
            update_interval: 更新间隔（秒）
        """
        self.callback = callback
        self.start_progress = start_progress
        self.end_progress = end_progress
        self.estimated_duration = max(estimated_duration, 5.0)  # 最少5秒
        self.update_interval = update_interval
        self._stop_event = threading.Event()
        self._thread = None
        self._current_progress = start_progress

    def start(self):
        """启动进度模拟"""
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        """停止进度模拟"""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def _run(self):
        """后台线程运行进度模拟"""
        start_time = time_module.time()
        progress_range = self.end_progress - self.start_progress

        while not self._stop_event.is_set():
            elapsed = time_module.time() - start_time
            # 使用缓动函数让进度更自然（开始快，接近结束时变慢）
            progress_ratio = min(elapsed / self.estimated_duration, 0.95)
            # 使用ease-out效果
            eased_ratio = 1 - (1 - progress_ratio) ** 2

            new_progress = int(self.start_progress + progress_range * eased_ratio)

            if new_progress != self._current_progress:
                self._current_progress = new_progress
                try:
                    self.callback(new_progress)
                except Exception as e:
                    logger.warning(f"[ProgressSimulator] 进度回调失败: {e}")

            self._stop_event.wait(self.update_interval)


class DemucsSeparator:
    """
    Demucs人声/音轨分离器

    支持的模型：
    - mdx_extra_q: 高质量模型（推荐，稍慢）
    - mdx_extra: 标准质量模型（较快）
    - htdemucs: Hybrid Transformer Demucs（平衡）

    支持的分离模式：
    - 2stem: 人声 + 伴奏
    - 4stem: 人声 + 鼓 + 贝斯 + 其他
    """

    # 支持的音频格式
    SUPPORTED_FORMATS = {'.wav', '.mp3', '.flac', '.ogg', '.m4a', '.aac'}

    def __init__(
        self,
        model_name: str = 'mdx_extra_q',
        device: Optional[str] = None,
        overlap: float = 0.25,
        split: bool = True
    ):
        """
        初始化分离器

        Args:
            model_name: Demucs模型名称
            device: 'cuda' 或 'cpu'，None则自动检测
            overlap: 分段推理的重叠比例（0-1）
            split: 是否启用分段推理（长音频建议True）
        """
        _ensure_demucs_imported()

        if device is None:
            device = 'cuda' if torch.cuda.is_available() else 'cpu'

        self.device = device
        self.model_name = model_name
        self.overlap = overlap
        self.split = split
        self.model = None  # 延迟加载
        self.stem_names = None

        logger.info(f"[VocalSeparation] 初始化分离器: model={model_name}, device={device}")

    def _load_model(self):
        """延迟加载Demucs模型"""
        if self.model is None:
            logger.info(f"[VocalSeparation] 正在加载模型: {self.model_name}")
            try:
                self.model = get_model(self.model_name)
                self.model.to(self.device)
                self.model.eval()
                self.stem_names = list(self.model.sources)
                logger.info(f"[VocalSeparation] 模型加载成功, stems: {self.stem_names}")
            except Exception as e:
                logger.error(f"[VocalSeparation] 模型加载失败: {e}")
                raise

    def separate_file(
        self,
        input_path: str,
        output_dir: str,
        separation_mode: str = '2stem',
        progress_callback: Optional[callable] = None
    ) -> SeparationResult:
        """
        对单个音频文件进行人声分离

        Args:
            input_path: 输入音频文件路径
            output_dir: 输出目录
            separation_mode: '2stem' 或 '4stem'
            progress_callback: 进度回调函数 callback(progress: int)

        Returns:
            SeparationResult
        """
        import time
        start_time = time.time()

        try:
            # 验证输入文件
            input_path = Path(input_path)
            if not input_path.exists():
                return SeparationResult(
                    success=False,
                    error_message=f"输入文件不存在: {input_path}"
                )

            if input_path.suffix.lower() not in self.SUPPORTED_FORMATS:
                return SeparationResult(
                    success=False,
                    error_message=f"不支持的文件格式: {input_path.suffix}"
                )

            # 创建输出目录
            output_dir = Path(output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)

            # 加载模型
            self._load_model()

            if progress_callback:
                progress_callback(10)  # 模型加载完成

            # 读取音频
            logger.info(f"[VocalSeparation] 正在读取音频: {input_path}")
            wav, sr = torchaudio.load(str(input_path))
            wav = wav.to(self.device)
            wav = wav.unsqueeze(0)  # (C, T) -> (1, C, T)

            # 计算音频时长用于估算处理时间
            audio_duration = wav.shape[-1] / sr  # 秒
            # 估算处理时间：约 0.5-1秒每秒音频（GPU），2-4秒每秒音频（CPU）
            if self.device == 'cuda':
                estimated_time = audio_duration * 0.8  # GPU处理较快
            else:
                estimated_time = audio_duration * 3.0  # CPU处理较慢
            estimated_time = max(estimated_time, 10.0)  # 最少10秒

            if progress_callback:
                progress_callback(20)  # 音频读取完成

            # 执行分离（使用进度模拟器在后台更新进度）
            logger.info(f"[VocalSeparation] 正在分离音频 (mode={separation_mode}), 预估时间: {estimated_time:.1f}秒")

            progress_simulator = None
            if progress_callback:
                progress_simulator = ProgressSimulator(
                    callback=progress_callback,
                    start_progress=20,
                    end_progress=85,
                    estimated_duration=estimated_time,
                    update_interval=2.0
                )
                progress_simulator.start()

            try:
                with torch.no_grad():
                    sources = apply_model(
                        self.model,
                        wav,
                        device=self.device,
                        split=self.split,
                        overlap=self.overlap
                    )[0]
            finally:
                if progress_simulator:
                    progress_simulator.stop()

            if progress_callback:
                progress_callback(85)  # 分离完成

            # sources: (stems, channels, time)
            base_name = input_path.stem
            result = SeparationResult(success=True)

            if separation_mode == '2stem':
                # 2轨模式：人声 + 伴奏
                result = self._save_2stem(sources, base_name, output_dir, sr)
            else:
                # 4轨模式：人声 + 鼓 + 贝斯 + 其他
                result = self._save_4stem(sources, base_name, output_dir, sr)

            if progress_callback:
                progress_callback(100)  # 完成

            result.processing_time = time.time() - start_time
            logger.info(f"[VocalSeparation] 分离成功，耗时: {result.processing_time:.2f}秒")

            return result

        except Exception as e:
            logger.error(f"[VocalSeparation] 分离失败: {e}")
            import traceback
            traceback.print_exc()
            return SeparationResult(
                success=False,
                error_message=str(e),
                processing_time=time.time() - start_time
            )

    def _save_2stem(
        self,
        sources: torch.Tensor,
        base_name: str,
        output_dir: Path,
        sample_rate: int
    ) -> SeparationResult:
        """保存2轨分离结果（人声 + 伴奏）"""
        if 'vocals' not in self.stem_names:
            raise ValueError(f"模型不支持vocals分离，可用stems: {self.stem_names}")

        vocals_idx = self.stem_names.index('vocals')
        vocals = sources[vocals_idx]

        # 计算伴奏（所有非人声stem相加）
        accompaniment = None
        for i, name in enumerate(self.stem_names):
            if i == vocals_idx:
                continue
            if accompaniment is None:
                accompaniment = sources[i].clone()
            else:
                accompaniment += sources[i]

        # 保存人声
        vocals_path = output_dir / f"{base_name}_vocals.wav"
        torchaudio.save(str(vocals_path), vocals.cpu(), sample_rate)
        logger.info(f"[VocalSeparation] 保存人声: {vocals_path}")

        # 保存伴奏
        accompaniment_path = output_dir / f"{base_name}_accompaniment.wav"
        torchaudio.save(str(accompaniment_path), accompaniment.cpu(), sample_rate)
        logger.info(f"[VocalSeparation] 保存伴奏: {accompaniment_path}")

        return SeparationResult(
            success=True,
            vocals_path=str(vocals_path),
            accompaniment_path=str(accompaniment_path)
        )

    def _save_4stem(
        self,
        sources: torch.Tensor,
        base_name: str,
        output_dir: Path,
        sample_rate: int
    ) -> SeparationResult:
        """保存4轨分离结果（人声 + 鼓 + 贝斯 + 其他）"""
        result = SeparationResult(success=True)

        for source_tensor, stem_name in zip(sources, self.stem_names):
            out_path = output_dir / f"{base_name}_{stem_name}.wav"
            torchaudio.save(str(out_path), source_tensor.cpu(), sample_rate)
            logger.info(f"[VocalSeparation] 保存{stem_name}: {out_path}")

            # 设置结果路径
            if stem_name == 'vocals':
                result.vocals_path = str(out_path)
            elif stem_name == 'drums':
                result.drums_path = str(out_path)
            elif stem_name == 'bass':
                result.bass_path = str(out_path)
            elif stem_name == 'other':
                result.other_path = str(out_path)

        # 生成伴奏文件（非人声的所有stem合并）
        vocals_idx = self.stem_names.index('vocals') if 'vocals' in self.stem_names else -1
        if vocals_idx >= 0:
            accompaniment = None
            for i, name in enumerate(self.stem_names):
                if i == vocals_idx:
                    continue
                if accompaniment is None:
                    accompaniment = sources[i].clone()
                else:
                    accompaniment += sources[i]

            accompaniment_path = output_dir / f"{base_name}_accompaniment.wav"
            torchaudio.save(str(accompaniment_path), accompaniment.cpu(), sample_rate)
            result.accompaniment_path = str(accompaniment_path)
            logger.info(f"[VocalSeparation] 保存伴奏: {accompaniment_path}")

        return result

    def get_audio_duration(self, audio_path: str) -> float:
        """获取音频时长（秒）"""
        try:
            import subprocess
            import json

            cmd = [
                'ffprobe',
                '-v', 'quiet',
                '-print_format', 'json',
                '-show_format',
                audio_path
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            data = json.loads(result.stdout)
            duration = float(data.get('format', {}).get('duration', 0))
            return duration
        except Exception as e:
            logger.warning(f"[VocalSeparation] 无法获取音频时长: {e}")
            return 0.0

    def cleanup(self):
        """清理GPU资源"""
        if self.model is not None and self.device == 'cuda':
            del self.model
            self.model = None
            torch.cuda.empty_cache()
            logger.info("[VocalSeparation] GPU资源已清理")


# 全局单例
_separator_instance = None

def get_separator(model_name: str = 'mdx_extra_q') -> DemucsSeparator:
    """获取分离器单例"""
    global _separator_instance
    if _separator_instance is None:
        _separator_instance = DemucsSeparator(model_name=model_name)
    return _separator_instance


def separate_audio(
    input_path: str,
    output_dir: str,
    separation_mode: str = '2stem',
    model_name: str = 'mdx_extra_q',
    progress_callback: Optional[callable] = None
) -> SeparationResult:
    """
    便捷函数：分离音频文件

    Args:
        input_path: 输入音频路径
        output_dir: 输出目录
        separation_mode: '2stem' 或 '4stem'
        model_name: Demucs模型名称
        progress_callback: 进度回调

    Returns:
        SeparationResult
    """
    separator = get_separator(model_name)
    return separator.separate_file(
        input_path=input_path,
        output_dir=output_dir,
        separation_mode=separation_mode,
        progress_callback=progress_callback
    )


if __name__ == '__main__':
    # 测试代码
    import sys

    if len(sys.argv) > 1:
        test_file = sys.argv[1]
        test_output = sys.argv[2] if len(sys.argv) > 2 else './test_output'

        print(f"测试文件: {test_file}")
        print(f"输出目录: {test_output}")

        def progress_cb(p):
            print(f"进度: {p}%")

        result = separate_audio(
            test_file,
            test_output,
            separation_mode='2stem',
            progress_callback=progress_cb
        )

        print(f"\n结果: {'成功' if result.success else '失败'}")
        if result.success:
            print(f"人声: {result.vocals_path}")
            print(f"伴奏: {result.accompaniment_path}")
            print(f"耗时: {result.processing_time:.2f}秒")
        else:
            print(f"错误: {result.error_message}")
    else:
        print("用法: python vocal_separation_core.py <音频文件> [输出目录]")
