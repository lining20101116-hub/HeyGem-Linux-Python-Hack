import os
import random
import numpy as np
from moviepy.editor import *
from moviepy.video.fx.all import resize
from PIL import Image, ImageDraw, ImageFont
import textwrap
import re
import imageio

# ======================
# 配置参数
# ======================
DIGITAL_VIDEO_PATH = "digital_video.mp4"  # 数字人视频路径
MATERIAL_VIDEO_PATH = "material_video.mp4"  # 素材视频路径
OUTPUT_PATH = "final_output.mp4"          # 输出视频路径
SUBTITLE_FILE = "subtitles.srt"           # 字幕文件路径
FONT_PATH = "font/ARIAL.TTF"              # 字体文件路径（已更新为Linux路径）

# 视频参数
TARGET_FPS = 25

# 融合参数
MATERIAL_PERCENT = random.uniform(0.3, 0.4)  # 素材视频占比30%-40%
MIN_SEGMENT_DURATION = 3.0  # 最小片段时长(秒)
MAX_SEGMENT_DURATION = 8.0  # 最大片段时长(秒)

# 字幕参数
HIGHLIGHT_PROB = random.uniform(0.2, 0.4)  # 高亮概率20%-40%
COLOR_MAP = ["#FF0000", "#00FF00", "#FFFF00", "#00FFFF", "#FF00FF"]  # 高亮颜色
FONT_SIZE = 40  # 基础字体大小
HIGHLIGHT_FONT_SIZE = 50  # 高亮字体大小

# ======================
# 工具函数
# ======================
def load_and_preprocess_video(path, target_size=None, target_fps=None, keep_aspect_ratio=False):
    """加载并预处理视频"""
    clip = VideoFileClip(path)
    
    # 调整帧率
    if target_fps and clip.fps != target_fps:
        clip = clip.set_fps(target_fps)
    
    # 调整分辨率 - 保持原始宽高比
    if target_size and clip.size != target_size:
        if keep_aspect_ratio:
            # 计算保持宽高比的缩放比例
            clip_ratio = clip.w / clip.h
            target_ratio = target_size[0] / target_size[1]
            
            if clip_ratio > target_ratio:
                # 视频更宽，以宽度为基准缩放
                new_width = target_size[0]
                new_height = int(new_width / clip_ratio)
            else:
                # 视频更高，以高度为基准缩放
                new_height = target_size[1]
                new_width = int(new_height * clip_ratio)
            
            # 缩放视频
            clip = resize(clip, width=new_width, height=new_height)
            
            # 创建背景画布
            background = ColorClip(target_size, color=(0, 0, 0), duration=clip.duration)
            
            # 将视频置于背景中央
            clip = CompositeVideoClip([
                background,
                clip.set_position(('center', 'center'))
            ])
        else:
            # 直接缩放至目标尺寸
            clip = resize(clip, newsize=target_size)
    
    return clip

def create_segments(audio_duration):
    """创建视频片段分割方案"""
    segments = []
    current_time = 0
    material_time = 0
    total_material_time = audio_duration * MATERIAL_PERCENT
    
    # 确保第一个片段来自数字人视频
    seg_duration = random.uniform(MIN_SEGMENT_DURATION, min(MAX_SEGMENT_DURATION, audio_duration))
    segments.append({
        "start": current_time,
        "end": current_time + seg_duration,
        "type": "digital"
    })
    current_time += seg_duration
    
    # 继续处理剩余部分
    while current_time < audio_duration:
        # 随机生成片段时长
        seg_duration = random.uniform(MIN_SEGMENT_DURATION, MAX_SEGMENT_DURATION)
        seg_duration = min(seg_duration, audio_duration - current_time)
        
        # 确定片段类型
        if material_time < total_material_time:
            use_material = random.choice([True, False])
            if use_material:
                material_time += seg_duration
        else:
            use_material = False
        
        segments.append({
            "start": current_time,
            "end": current_time + seg_duration,
            "type": "material" if use_material else "digital"
        })
        current_time += seg_duration
    
    return segments

def parse_srt(filename):
    """解析SRT字幕文件"""
    subtitles = []
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 使用正则表达式解析SRT格式
        pattern = r'(\d+)\s*\n(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})\s*\n(.*?)\n\n'
        matches = re.findall(pattern, content, re.DOTALL)
        
        for match in matches:
            index, start_str, end_str, text = match
            start = convert_time(start_str)
            end = convert_time(end_str)
            text = text.strip().replace('\n', ' ')
            subtitles.append((start, end, text))
    except Exception as e:
        print(f"解析字幕文件错误: {e}")
    
    return subtitles

def convert_time(time_str):
    """转换时间格式 HH:MM:SS,mmm -> 秒"""
    parts = time_str.replace(',', ':').split(':')
    h, m, s, ms = map(float, parts)
    return h*3600 + m*60 + s + ms/1000.0

def get_text_size(draw, text, font):
    """获取文本尺寸（兼容新版Pillow）"""
    try:
        # 新版Pillow使用textbbox
        bbox = draw.textbbox((0, 0), text, font=font)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]
    except AttributeError:
        # 旧版Pillow使用textsize
        return draw.textsize(text, font=font)

def get_word_size(draw, text, font):
    """获取单词尺寸（兼容新版Pillow）"""
    try:
        # 新版Pillow使用textbbox
        bbox = font.getbbox(text)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]
    except AttributeError:
        # 旧版Pillow使用getsize
        return font.getsize(text)

def create_subtitle_image(text, width, highlight=False):
    """创建字幕图像（使用PIL避免ImageMagick问题）"""
    # 加载字体 - 尝试使用支持中文的字体
    try:
        # 尝试加载中文字体
        base_font = ImageFont.truetype("font/simhei.ttf", FONT_SIZE)
        highlight_font = ImageFont.truetype("font/simhei.ttf", HIGHLIGHT_FONT_SIZE)
        print("使用中文字体: simhei.ttf")
    except:
        try:
            # 尝试其他中文字体
            base_font = ImageFont.truetype("font/simsun.ttc", FONT_SIZE)
            highlight_font = ImageFont.truetype("font/simsun.ttc", HIGHLIGHT_FONT_SIZE)
            print("使用中文字体: simsun.ttc")
        except:
            try:
                # 最后尝试原始字体
                base_font = ImageFont.truetype(FONT_PATH, FONT_SIZE)
                highlight_font = ImageFont.truetype(FONT_PATH, HIGHLIGHT_FONT_SIZE)
                print(f"使用字体: {FONT_PATH}")
            except IOError as e:
                print(f"字体加载错误: {e}")
                # 创建回退字体
                base_font = ImageFont.load_default()
                highlight_font = ImageFont.load_default()
    
    # 计算行高
    line_height = int(HIGHLIGHT_FONT_SIZE * 1.5)
    
    # 文本换行 - 根据字体大小计算每行字符数
    chars_per_line = max(1, width // (FONT_SIZE // 2))
    wrapped_text = textwrap.wrap(text, width=chars_per_line)
    
    # 计算图像高度
    image_height = line_height * len(wrapped_text) + 20
    
    # 创建透明背景图像
    img = Image.new('RGBA', (width, image_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    # 绘制文本
    y_position = 10
    for line in wrapped_text:
        # 如果是高亮模式，随机选择一些词高亮
        if highlight and random.random() < HIGHLIGHT_PROB:
            words = line.split()
            if words:
                # 随机高亮1-2个词
                num_highlight = min(2, len(words))
                highlight_indices = random.sample(range(len(words)), num_highlight)
                
                # 计算整行宽度用于居中
                total_width = 0
                for i, word in enumerate(words):
                    if i in highlight_indices:
                        font = highlight_font
                    else:
                        font = base_font
                    word_width, _ = get_word_size(draw, word + " ", font)
                    total_width += word_width
                
                # 起始位置（居中）
                x_position = (width - total_width) // 2
                
                for i, word in enumerate(words):
                    if i in highlight_indices:
                        color = random.choice(COLOR_MAP)
                        font = highlight_font
                    else:
                        color = "white"
                        font = base_font
                    
                    # 绘制单词
                    draw.text((x_position, y_position), word, fill=color, font=font)
                    
                    # 获取单词宽度并移动位置
                    word_width, _ = get_word_size(draw, word + " ", font)
                    x_position += word_width
                
                y_position += line_height
        else:
            # 非高亮模式，直接绘制整行
            color = "white"
            font = base_font
            text_width, text_height = get_text_size(draw, line, font)
            x_position = (width - text_width) // 2
            draw.text((x_position, y_position), line, fill=color, font=font)
            y_position += line_height
    
    return img

# ======================
# 主处理流程
# ======================
def main():
    print("="*50)
    print("开始视频融合处理")
    
    # 1. 加载数字人视频并获取其分辨率
    print("加载数字人视频...")
    try:
        digital_clip = VideoFileClip(DIGITAL_VIDEO_PATH)
        TARGET_RESOLUTION = digital_clip.size
        print(f"目标分辨率: {TARGET_RESOLUTION} (以数字人视频为主)")
    except Exception as e:
        print(f"加载数字人视频失败: {e}")
        return
    
    # 预处理数字人视频（保持原始尺寸）
    try:
        digital_clip = load_and_preprocess_video(
            DIGITAL_VIDEO_PATH, 
            target_size=TARGET_RESOLUTION, 
            target_fps=TARGET_FPS
        )
    except Exception as e:
        print(f"预处理数字人视频失败: {e}")
        return
    
    # 2. 加载并调整素材视频到数字人视频的分辨率（保持宽高比）
    print("加载并调整素材视频...")
    try:
        material_clip = load_and_preprocess_video(
            MATERIAL_VIDEO_PATH, 
            target_size=TARGET_RESOLUTION, 
            target_fps=TARGET_FPS,
            keep_aspect_ratio=True  # 保持原始宽高比
        )
    except Exception as e:
        print(f"加载素材视频失败: {e}")
        material_clip = None
    
    print(f"目标帧率: {TARGET_FPS}")
    print(f"素材视频占比: {MATERIAL_PERCENT*100:.1f}%")
    print(f"字幕高亮比例: {HIGHLIGHT_PROB*100:.1f}%")
    print("="*50)
    
    # 3. 提取数字人音频
    print("提取数字人音频...")
    try:
        audio = digital_clip.audio
    except Exception as e:
        print(f"提取音频失败: {e}")
        return
    
    # 4. 创建片段分割方案（确保第一个片段来自数字人视频）
    print("创建视频片段分割方案...")
    segments = create_segments(audio.duration)
    
    # 输出片段信息
    print(f"共生成 {len(segments)} 个视频片段")
    print(f"第一个片段类型: {segments[0]['type']}, 时长: {segments[0]['end']-segments[0]['start']:.2f}秒")
    
    # 5. 创建融合视频
    print("创建融合视频...")
    clips = []
    for seg in segments:
        if seg["type"] == "digital":
            clip = digital_clip.subclip(seg["start"], seg["end"])
            clips.append(clip)
        else:
            # 如果素材视频加载失败，跳过所有素材片段
            if material_clip is None:
                print("素材视频不可用，使用数字人视频替代")
                clip = digital_clip.subclip(seg["start"], seg["end"])
                clips.append(clip)
                continue
            
            # 非线性时间映射处理 (考虑素材视频1.2倍速)
            material_start = seg["start"] * 1.2
            material_end = seg["end"] * 1.2
            
            # 确保不超出素材视频长度
            if material_end > material_clip.duration:
                material_end = material_clip.duration
                if material_start >= material_end:
                    # 如果超出范围，使用数字人视频替代
                    clip = digital_clip.subclip(seg["start"], seg["end"])
                    print(f"警告: 素材视频超出范围，使用数字人视频替代 (位置: {seg['start']:.2f}-{seg['end']:.2f})")
                    clips.append(clip)
                    continue
            
            try:
                clip = material_clip.subclip(material_start, material_end)
                clips.append(clip)
            except Exception as e:
                print(f"创建素材片段失败: {e}, 使用数字人视频替代")
                clip = digital_clip.subclip(seg["start"], seg["end"])
                clips.append(clip)
    
    try:
        final_video = concatenate_videoclips(clips)
    except Exception as e:
        print(f"视频拼接失败: {e}")
        return
    
    # 6. 添加字幕（使用PIL避免ImageMagick问题）
    print("添加特效字幕...")
    subtitle_clips = []
    
    try:
        subtitles = parse_srt(SUBTITLE_FILE)
        if not subtitles:
            print("警告: 未找到有效字幕，将跳过字幕添加")
        else:
            # 计算字幕区域宽度
            subtitle_width = int(TARGET_RESOLUTION[0] * 0.9)
            
            for start, end, text in subtitles:
                # 确保字幕时间在视频范围内
                if start > audio.duration:
                    continue
                if end > audio.duration:
                    end = audio.duration
                
                # 随机决定是否高亮
                highlight = random.random() < HIGHLIGHT_PROB
                
                # 创建字幕图像
                try:
                    subtitle_img = create_subtitle_image(text, subtitle_width, highlight)
                    
                    # 创建ImageClip
                    img_clip = ImageClip(np.array(subtitle_img), ismask=False, transparent=True)
                    img_clip = img_clip.set_duration(end - start)
                    
                    # 设置位置（垂直居中在底部）
                    position = ('center', TARGET_RESOLUTION[1] - subtitle_img.height - 20)
                    img_clip = img_clip.set_position(position)
                    img_clip = img_clip.set_start(start)
                    
                    subtitle_clips.append(img_clip)
                except Exception as e:
                    print(f"创建字幕失败: {e}")
    except Exception as e:
        print(f"字幕处理失败: {e}")
    
    # 7. 组合最终视频
    print("组合最终视频...")
    try:
        if subtitle_clips:
            final_video = CompositeVideoClip([final_video] + subtitle_clips)
        
        final_video = final_video.set_audio(audio)
    except Exception as e:
        print(f"视频组合失败: {e}")
        return
    
    # 8. 输出视频
    print("输出最终视频...")
    try:
        final_video.write_videofile(
            OUTPUT_PATH,
            codec='libx264',
            audio_codec='aac',
            fps=TARGET_FPS,
            threads=8,
            preset='slow',
            bitrate='8000k',
            logger='bar'  # 显示进度条
        )
    except Exception as e:
        print(f"视频输出失败: {e}")
        return
    
    print("="*50)
    print(f"处理完成! 输出文件: {OUTPUT_PATH}")
    print("="*50)
#
if __name__ == "__main__":
    main()