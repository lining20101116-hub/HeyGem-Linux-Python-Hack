#!/usr/bin/env python3
"""
简单的音频裁剪测试脚本
"""
import os
import subprocess
import tempfile

def get_audio_duration(audio_path: str) -> float:
    """获取音频文件时长"""
    try:
        command = f'ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "{audio_path}"'
        result = subprocess.run(command, shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            return float(result.stdout.strip())
        else:
            print(f"获取音频时长失败: {result.stderr}")
            return 0.0
    except Exception as e:
        print(f"获取音频时长时发生错误: {str(e)}")
        return 0.0

def truncate_audio(input_path: str, output_path: str, target_duration: float) -> bool:
    """截断音频到指定时长"""
    try:
        command = f'ffmpeg -i "{input_path}" -t {target_duration} -c copy "{output_path}"'
        result = subprocess.run(command, shell=True, capture_output=True, text=True)

        if result.returncode == 0:
            print(f"成功将音频截断到{target_duration}秒")
            return True
        else:
            print(f"音频截断失败: {result.stderr}")
            return False

    except Exception as e:
        print(f"截断音频时发生错误: {str(e)}")
        return False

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
        # 测试长音频裁剪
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

if __name__ == "__main__":
    test_audio_truncation()
