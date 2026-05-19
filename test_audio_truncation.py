#!/usr/bin/env python3
"""
测试音频裁剪逻辑的脚本
"""
import os
import sys
import tempfile
import subprocess
import time

# 添加项目根目录到Python路径
sys.path.append('/mnt/public/HeyGem-Linux-Python-Hack')

from api.training_api import adjust_audio_duration, get_audio_duration, truncate_audio, extend_audio

def create_test_audio(duration_seconds: float, output_path: str) -> bool:
    """创建一个指定时长的测试音频文件"""
    try:
        # 使用 ffmpeg 生成一个静音音频文件
        command = f'ffmpeg -f lavfi -i "anullsrc=channel_layout=stereo:sample_rate=44100" -t {duration_seconds} -c:a pcm_s16le "{output_path}"'
        result = subprocess.run(command, shell=True, capture_output=True, text=True)
        return result.returncode == 0
    except Exception as e:
        print(f"创建测试音频失败: {e}")
        return False

def test_audio_truncation():
    """测试音频裁剪功能"""
    print("=== 测试音频裁剪功能 ===")
    
    with tempfile.TemporaryDirectory() as temp_dir:
        # 测试1: 长音频裁剪
        print("\n1. 测试长音频裁剪 (15秒 -> 10秒)")
        long_audio = os.path.join(temp_dir, "long_audio.wav")
        if create_test_audio(15.0, long_audio):
            print(f"创建了15秒测试音频: {long_audio}")
            
            # 检查原始时长
            original_duration = get_audio_duration(long_audio)
            print(f"原始音频时长: {original_duration:.2f}秒")
            
            # 裁剪到10秒
            truncated_audio = os.path.join(temp_dir, "truncated_audio.wav")
            success = truncate_audio(long_audio, truncated_audio, 10.0)
            
            if success:
                truncated_duration = get_audio_duration(truncated_audio)
                print(f"裁剪后音频时长: {truncated_duration:.2f}秒")
                print(f"裁剪成功: {abs(truncated_duration - 10.0) < 0.1}")
            else:
                print("裁剪失败")
        else:
            print("无法创建测试音频")
        
        # 测试2: 短音频延长
        print("\n2. 测试短音频延长 (2秒 -> 5秒)")
        short_audio = os.path.join(temp_dir, "short_audio.wav")
        if create_test_audio(2.0, short_audio):
            print(f"创建了2秒测试音频: {short_audio}")
            
            # 检查原始时长
            original_duration = get_audio_duration(short_audio)
            print(f"原始音频时长: {original_duration:.2f}秒")
            
            # 延长到5秒
            extended_audio = os.path.join(temp_dir, "extended_audio.wav")
            success = extend_audio(short_audio, extended_audio, 5.0)
            
            if success:
                extended_duration = get_audio_duration(extended_audio)
                print(f"延长后音频时长: {extended_duration:.2f}秒")
                print(f"延长成功: {abs(extended_duration - 5.0) < 0.1}")
            else:
                print("延长失败")
        else:
            print("无法创建测试音频")
        
        # 测试3: 使用 adjust_audio_duration 函数
        print("\n3. 测试 adjust_audio_duration 函数")
        
        # 测试长音频
        print("3.1 测试长音频调整")
        long_audio2 = os.path.join(temp_dir, "long_audio2.wav")
        if create_test_audio(12.0, long_audio2):
            adjusted_audio = os.path.join(temp_dir, "adjusted_long.wav")
            success = adjust_audio_duration(long_audio2, adjusted_audio, 10.0)
            
            if success:
                adjusted_duration = get_audio_duration(adjusted_audio)
                print(f"长音频调整后时长: {adjusted_duration:.2f}秒")
                print(f"调整成功: {abs(adjusted_duration - 10.0) < 0.1}")
            else:
                print("长音频调整失败")
        
        # 测试短音频
        print("3.2 测试短音频调整")
        short_audio2 = os.path.join(temp_dir, "short_audio2.wav")
        if create_test_audio(1.5, short_audio2):
            adjusted_audio2 = os.path.join(temp_dir, "adjusted_short.wav")
            success = adjust_audio_duration(short_audio2, adjusted_audio2, 5.0)
            
            if success:
                adjusted_duration = get_audio_duration(adjusted_audio2)
                print(f"短音频调整后时长: {adjusted_duration:.2f}秒")
                print(f"调整成功: {abs(adjusted_duration - 5.0) < 0.1}")
            else:
                print("短音频调整失败")
        
        # 测试正常范围音频
        print("3.3 测试正常范围音频")
        normal_audio = os.path.join(temp_dir, "normal_audio.wav")
        if create_test_audio(6.0, normal_audio):
            adjusted_audio3 = os.path.join(temp_dir, "adjusted_normal.wav")
            success = adjust_audio_duration(normal_audio, adjusted_audio3, 5.0)
            
            if success:
                adjusted_duration = get_audio_duration(adjusted_audio3)
                print(f"正常音频调整后时长: {adjusted_duration:.2f}秒")
                print(f"应该直接复制: {abs(adjusted_duration - 6.0) < 0.1}")
            else:
                print("正常音频调整失败")

if __name__ == "__main__":
    test_audio_truncation()
