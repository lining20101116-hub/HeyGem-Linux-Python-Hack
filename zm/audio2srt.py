import os
import time
from modelscope.hub.snapshot_download import snapshot_download
from faster_whisper import WhisperModel
import pysubs2

# =======================
# 0. 记录开始时间
# =======================
start_time = time.time()

# =======================
# 1. 设置模型信息
# =======================
model_id = "keepitsimple/faster-whisper-large-v3"
revision = "master"  # 可查看页面是否有指定版本
cache_dir = "./modelscope_models"  # 模型下载到本地目录

# 确保目录存在
os.makedirs(cache_dir, exist_ok=True)

# =======================
# 2. 从魔搭下载模型
# =======================
print("🔄 正在从魔搭下载模型...")
try:
    model_dir = snapshot_download(
        model_id=model_id,
        revision=revision,
        cache_dir=cache_dir
    )
    print(f"✅ 模型已下载到: {model_dir}")
except Exception as e:
    print(f"❌ 下载失败: {e}")
    exit(1)

# =======================
# 3. 使用 faster-whisper 加载本地模型
# =======================
print("🔄 加载 Whisper 模型...")
try:
    model = WhisperModel(
        model_dir,           # 本地路径
        device="cuda",       # 可改为 "cpu" 或 "cuda"
        compute_type="int8"  # 推荐 float16（GPU），CPU 用 "int8" 或 "float32"
    )
    print("✅ 模型加载成功")
except Exception as e:
    print(f"❌ 模型加载失败: {e}")
    exit(1)

# =======================
# 4. 转录音频
# =======================
audio_file = "/mnt/public/HeyGem-Linux-Python-Hack/result/audio.mp3"  # 替换为你的音频路径

if not os.path.exists(audio_file):
    print(f"❌ 音频文件不存在: {audio_file}")
    exit(1)

print("🔄 正在转录音频...")
try:
    transcription_start = time.time()
    segments, _ = model.transcribe(
        audio_file,
        beam_size=5,
        language="zh",
        vad_filter=True,        # 启用静音过滤
        word_timestamps=False   # faster-whisper 支持词级时间戳（可选）
    )
    transcription_end = time.time()
    print(f"✅ 转录完成，耗时: {transcription_end - transcription_start:.2f} 秒")
except Exception as e:
    print(f"❌ 转录失败: {e}")
    exit(1)

# =======================
# 5. 生成 SRT 字幕并统计文字数量
# =======================
print("🔄 正在生成字幕...")
subs = pysubs2.SSAFile()
total_chars = 0
segment_count = 0

# 记录字幕生成开始时间
subtitle_start = time.time()

for seg in segments:
    start = int(seg.start * 1000)  # 秒 → 毫秒
    end = int(seg.end * 1000)
    text = seg.text.strip()
    
    # 统计文字数量
    total_chars += len(text)
    segment_count += 1

    # 如果支持词级时间戳，可以做更细切分，但 SRT 通常用句子
    subs.append(pysubs2.SSAEvent(start=start, end=end, text=text))

# 记录字幕生成结束时间
subtitle_end = time.time()

# 记录保存开始时间
save_start = time.time()

# 保存字幕
output_srt = "output.srt"
subs.save(output_srt, encoding="utf-8")

# 记录保存结束时间
save_end = time.time()

# =======================
# 6. 打印统计信息
# =======================
end_time = time.time()
total_time = end_time - start_time

print(f"\n📊 详细统计信息:")
print(f"   总耗时: {total_time:.2f} 秒")
print(f"   转录耗时: {transcription_end - transcription_start:.2f} 秒")
print(f"   字幕生成耗时: {subtitle_end - subtitle_start:.4f} 秒")
print(f"   文件保存耗时: {save_end - save_start:.4f} 秒")
print(f"   字幕段落数: {segment_count}")
print(f"   总字数: {total_chars}")
print(f"   平均每段字数: {total_chars/segment_count:.1f}" if segment_count > 0 else "   平均每段字数: 0")
print(f"🎉 字幕已生成: {output_srt}")