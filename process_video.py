import os
import random
from moviepy.editor import *
from moviepy.config import change_settings
import re
from y_utils.logger import logger

# ======================
# 【重要】ImageMagick 配置
# ======================
# change_settings({"IMAGEMAGICK_BINARY": r"C:\Program Files\ImageMagick-7.1.1-Q16-HDRI\magick.exe"})

# ======================
# 配置参数
# ======================
DIGITAL_VIDEO_PATH = "digital_video.mp4"
MATERIAL_VIDEO_PATH = "material_video.mp4"
OUTPUT_PATH = "final_output_vertical.mp4"
SUBTITLE_FILE = "subtitles.srt"
FONT_PATH = "font/simhei.ttf"

# 视频参数
TARGET_RESOLUTION = (720, 1280)  # 目标分辨率为竖屏 720p
TARGET_FPS = 25

# 融合参数
MATERIAL_PERCENT = random.uniform(0.3, 0.4)
MIN_SEGMENT_DURATION = 5.0
MAX_SEGMENT_DURATION = 12.0

# 【新增】素材视频裁剪参数 (用于去除原始字幕)
MATERIAL_CROP_TOP_PERCENT = 0.05  # 从顶部裁剪的百分比
MATERIAL_CROP_BOTTOM_PERCENT = 0.15  # 从底部裁剪的百分比

# 字幕参数
HIGHLIGHT_PROB = random.uniform(0.2, 0.4)
HIGHLIGHT_COLORS = ["yellow", "lime", "#00FFFF", "#FF00FF", "orange"]
FONT_SIZE = 38
HIGHLIGHT_FONT_SIZE_INCREASE = 10
FONT_COLOR = "white"
STROKE_COLOR = "black"
STROKE_WIDTH = 1.5

# ======================
# 工具函数
# ======================
def preprocess_digital_video(path, target_size, target_fps):
    """预处理数字人视频为竖屏格式"""
    try:
        logger.info(f"预处理数字人视频: {path}")
        clip = VideoFileClip(path)
        logger.info(f"原始尺寸: {clip.size}, 时长: {clip.duration:.2f}s, FPS: {clip.fps}")

        # 1. 统一帧率
        if clip.fps != target_fps:
            logger.info(f"调整帧率: {clip.fps} -> {target_fps}")
            clip = clip.set_fps(target_fps)

        # 2. 调整尺寸和裁剪
        target_w, target_h = target_size
        clip_w, clip_h = clip.size

        # 计算裁剪比例
        target_ratio = target_w / target_h
        clip_ratio = clip_w / clip_h

        if clip_ratio > target_ratio:
            # 视频比目标更宽，裁剪左右
            new_h = target_h
            clip = clip.resize(height=new_h)
            clip = clip.fx(vfx.crop, x_center=clip.w/2, width=target_w)
        else:
            # 视频比目标更高，裁剪上下
            new_w = target_w
            clip = clip.resize(width=new_w)
            clip = clip.fx(vfx.crop, y_center=clip.h/2, height=target_h)

        # 确保最终尺寸完全匹配
        clip = clip.resize(width=target_w, height=target_h)
        logger.info(f"预处理完成 -> 尺寸: {clip.size}, FPS: {clip.fps}")
        return clip
    except Exception as e:
        logger.error(f"处理数字人视频失败: {e}", exc_info=True)
        return None

def preprocess_material_video(path, target_size, target_fps):
    """预处理素材视频，先裁剪去除原始字幕，然后保持横屏比例并添加黑边"""
    try:
        logger.info(f"预处理素材视频: {path}")
        clip = VideoFileClip(path)
        logger.info(f"原始尺寸: {clip.size}, 时长: {clip.duration:.2f}s, FPS: {clip.fps}")

        # 裁剪
        original_h = clip.h
        crop_y1 = int(original_h * MATERIAL_CROP_TOP_PERCENT)
        crop_y2 = int(original_h * (1 - MATERIAL_CROP_BOTTOM_PERCENT))
        if crop_y1 > 0 or crop_y2 < original_h:
            logger.info(f"裁剪素材视频: 原始高度 {original_h}px -> 裁剪后保留 Y 轴范围 ({crop_y1}px, {crop_y2}px)")
            clip = clip.fx(vfx.crop, y1=crop_y1, y2=crop_y2)
            logger.info(f"裁剪后尺寸: {clip.size}")

        # 1. 统一帧率
        if clip.fps != target_fps:
            logger.info(f"调整帧率: {clip.fps} -> {target_fps}")
            clip = clip.set_fps(target_fps)

        # 2. 保持横屏比例，添加黑边
        target_w, target_h = target_size
        new_width = target_w
        new_height = int(new_width / clip.aspect_ratio)
        
        if new_height > target_h:
            new_height = target_h
            new_width = int(new_height * clip.aspect_ratio)

        resized_clip = clip.resize(width=new_width, height=new_height)
        background = ColorClip(size=target_size, color=(0, 0, 0), duration=clip.duration)

        x_pos = (target_w - new_width) // 2
        y_pos = (target_h - new_height) // 2
        final_clip = CompositeVideoClip([
            background.set_duration(resized_clip.duration),
            resized_clip.set_position((x_pos, y_pos))
        ])
        logger.info(f"素材视频处理完成 -> 放置尺寸: {new_width}x{new_height}, 位置: ({x_pos}, {y_pos})")
        return final_clip
    except Exception as e:
        logger.error(f"处理素材视频失败: {e}", exc_info=True)
        return None

def create_segments(total_duration):
    """创建视频片段分割方案"""
    segments = []
    current_time = 0.0
    is_digital_turn = True

    while current_time < total_duration:
        remaining_time = total_duration - current_time

        if remaining_time < MIN_SEGMENT_DURATION * 1.5 and len(segments) > 0:
            segments[-1]['end'] = total_duration
            current_time = total_duration
            continue
        
        duration = random.uniform(MIN_SEGMENT_DURATION, min(MAX_SEGMENT_DURATION, remaining_time))
        end_time = current_time + duration

        if end_time >= total_duration:
            end_time = total_duration

        segments.append({
            "start": current_time,
            "end": end_time,
            "type": "digital" if is_digital_turn else "material"
        })

        is_digital_turn = not is_digital_turn
        current_time = end_time

    digital_duration = sum(s['end'] - s['start'] for s in segments if s['type'] == 'digital')
    material_duration = total_duration - digital_duration
    target_material_duration = total_duration * MATERIAL_PERCENT

    while material_duration < target_material_duration:
        digital_segments = [s for s in segments if s['type'] == 'digital']
        if not digital_segments:
            break
        longest_digital_seg = max(digital_segments, key=lambda s: s['end'] - s['start'])
        longest_digital_seg['type'] = 'material'
        material_duration += (longest_digital_seg['end'] - longest_digital_seg['start'])

    while material_duration > target_material_duration:
        material_segments = [s for s in segments if s['type'] == 'material']
        if not material_segments:
            break
        shortest_material_seg = min(material_segments, key=lambda s: s['end'] - s['start'])
        shortest_material_seg['type'] = 'digital'
        material_duration -= (shortest_material_seg['end'] - shortest_material_seg['start'])

    logger.info(f"创建了 {len(segments)} 个视频片段。")
    if total_duration > 0:
        logger.info(f"目标素材占比: {MATERIAL_PERCENT*100:.1f}%, 实际素材占比: {material_duration/total_duration*100:.1f}%")
    return segments

def parse_srt(filename):
    """解析SRT字幕文件"""
    subtitles = []
    try:
        logger.info(f"解析字幕文件: {filename}")
        with open(filename, 'r', encoding='utf-8-sig') as f:
            content = f.read()
        pattern = r'(\d+)\s*\n(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})\s*\n(.*?)(?=\n\n|\Z)'
        matches = re.findall(pattern, content, re.DOTALL)
        
        for match in matches:
            _, start_str, end_str, text = match
            start = convert_time(start_str)
            end = convert_time(end_str)
            text = text.strip().replace('\n', ' ')
            subtitles.append({'start': start, 'end': end, 'text': text})

        logger.info(f"找到 {len(subtitles)} 条字幕")
    except Exception as e:
        logger.error(f"解析SRT文件失败: {e}", exc_info=True)
    return subtitles

def convert_time(time_str):
    """转换时间格式 HH:MM:SS,mmm -> 秒"""
    parts = time_str.replace(',', ':').split(':')
    h, m, s, ms = map(int, parts)
    return h * 3600 + m * 60 + s + ms / 1000.0

def randomly_highlight_text(text, highlight_prob, highlight_colors, font_size_increase):
    """
    将部分文本随机标记为突出显示（变色、字放大）。
    每个字幕行可选 1~2 次，长度为 2 或 4 字的突出。

    返回带样式的文本段块。
    """
    all_chunks = list(text)
    styled_chunks = []
    total_chars = len(all_chunks)

    # 决定是否高亮这一行
    if random.random() <= highlight_prob:
        # 每行随机高亮 1-2 次，分别选定 2 字或 4 字
        for _ in range(random.randint(1, 2)):
            if total_chars < 2:  # 行内字数不够
                break
            start_index = random.randint(0, total_chars - 1)
            highlight_length = 2 if total_chars < 4 or random.random() < 0.5 else 4
            highlight_end = min(start_index + highlight_length, total_chars)

            # 标记突出部分
            for i in range(total_chars):
                styled_chunks.append({
                    "text": all_chunks[i],
                    "fontsize": FONT_SIZE + (font_size_increase if start_index <= i < highlight_end else 0),
                    "color": random.choice(highlight_colors) if start_index <= i < highlight_end else FONT_COLOR
                })
    else:
        # 保持所有字符默认样式
        for c in all_chunks:
            styled_chunks.append({
                "text": c,
                "fontsize": FONT_SIZE,
                "color": FONT_COLOR
            })
    return styled_chunks

def generate_styled_text(text):
    """生成带样式的字幕文本，并处理高亮规则"""
    styled_chunks = randomly_highlight_text(
        text=text,
        highlight_prob=HIGHLIGHT_PROB,
        highlight_colors=HIGHLIGHT_COLORS,
        font_size_increase=HIGHLIGHT_FONT_SIZE_INCREASE
    )
    return styled_chunks

# ======================
# 主处理流程
# ======================
def main():
    logger.info("=" * 50)
    logger.info("开始视频动态融合处理 (竖屏 720p)")
    digital_clip_processed = None
    material_clip_processed = None
    final_video = None
    clips_to_concatenate = []
    subtitle_clips = []

    try:
        digital_clip_raw = VideoFileClip(DIGITAL_VIDEO_PATH)
        audio = digital_clip_raw.audio
        video_duration = digital_clip_raw.duration

        # 预处理视频
        digital_clip_processed = preprocess_digital_video(DIGITAL_VIDEO_PATH, TARGET_RESOLUTION, TARGET_FPS)
        material_clip_processed = preprocess_material_video(MATERIAL_VIDEO_PATH, TARGET_RESOLUTION, TARGET_FPS)
        
        if not digital_clip_processed:
            raise ValueError("数字人视频预处理失败，程序终止。")

        segments = create_segments(video_duration)
        logger.info("根据方案拼接视频片段...")
        material_time_cursor = 0.0

        for seg in segments:
            start, end, seg_type = seg['start'], seg['end'], seg['type']
            duration = end - start
            if duration <= 0: continue

            if seg_type == "digital":
                clip = digital_clip_processed.subclip(start, end)
                clips_to_concatenate.append(clip)
            else:
                if material_clip_processed:
                    material_start = material_time_cursor
                    material_end = material_start + duration

                    # 处理素材视频循环
                    if material_end > material_clip_processed.duration:
                        remaining = duration
                        temp_clips = []

                        if material_clip_processed.duration > material_start:
                             first_part_duration = material_clip_processed.duration - material_start
                             sub_material_clip = material_clip_processed.subclip(material_start, material_clip_processed.duration)
                             temp_clips.append(sub_material_clip)
                             remaining -= first_part_duration

                        while remaining > 0:
                            segment_duration = min(remaining, material_clip_processed.duration)
                            sub_material_clip = material_clip_processed.subclip(0, segment_duration)
                            temp_clips.append(sub_material_clip)
                            remaining -= segment_duration

                        if len(temp_clips) > 1:
                            clip = concatenate_videoclips(temp_clips)
                        elif temp_clips:
                            clip = temp_clips[0]
                        else:
                            continue
                        material_time_cursor = (material_time_cursor + duration) % material_clip_processed.duration
                    else:
                        clip = material_clip_processed.subclip(material_start, material_end)
                        material_time_cursor = material_end

                    clips_to_concatenate.append(clip)
                else:
                    logger.warning(f"素材视频不可用，使用数字人视频替代 {start:.2f}s-{end:.2f}s")
                    clip = digital_clip_processed.subclip(start, end)
                    clips_to_concatenate.append(clip)

        if not clips_to_concatenate:
            raise ValueError("未能生成任何视频片段，程序终止。")
        
        logger.info(f"拼接 {len(clips_to_concatenate)} 个视频片段...")
        base_video = concatenate_videoclips(clips_to_concatenate, method="compose")

        logger.info("生成并添加特效字幕...")
        subtitles = parse_srt(SUBTITLE_FILE)
        if subtitles:
            for sub_info in subtitles:
                text = sub_info['text'].strip()
                if not text:  # 跳过空字幕
                    continue
                    
                try:
                    # 【关键修改】生成带高亮的字幕片段
                    segments = generate_highlighted_segments(text)
                    
                    # 创建字幕行各片段
                    segment_clips = []
                    for seg in segments:
                        clip = TextClip(
                            seg['text'],
                            font=FONT_PATH,
                            fontsize=seg['fontsize'],
                            color=seg['color'],
                            stroke_color=STROKE_COLOR,
                            stroke_width=STROKE_WIDTH,
                            method='caption',
                            size=(None, None),  # 不限制宽度
                            align='center'
                        )
                        segment_clips.append(clip)
                    
                    # 计算字幕行布局
                    total_width = sum(clip.w for clip in segment_clips)
                    max_height = max(clip.h for clip in segment_clips)
                    
                    # 组合字幕行（水平排列+垂直居中）
                    line_clips = []
                    x_pos = 0
                    for clip in segment_clips:
                        y_pos = (max_height - clip.h) / 2  # 垂直居中
                        line_clips.append(clip.set_position((x_pos, y_pos)))
                        x_pos += clip.w
                    
                    # 创建字幕行clip
                    line_clip = CompositeVideoClip(
                        line_clips, 
                        size=(total_width, max_height)
                    )
                    
                    # 超宽处理（保持原宽度限制逻辑）
                    if total_width > TARGET_RESOLUTION[0] * 0.9:
                        scale = (TARGET_RESOLUTION[0] * 0.9) / total_width
                        line_clip = line_clip.resize(scale)
                    
                    # 设置字幕位置和时序
                    line_clip = line_clip.set_position(('center', 0.85), relative=True)
                    line_clip = line_clip.set_start(sub_info['start']).set_duration(
                        sub_info['end'] - sub_info['start']
                    )
                    subtitle_clips.append(line_clip)
                    
                except Exception as e:
                    logger.error(f"创建字幕 '{text}' 失败: {e}", exc_info=False)

        logger.info("组合视频轨道和字幕轨道...")
        final_video = CompositeVideoClip([base_video] + subtitle_clips)

        if audio:
            logger.info("设置最终音频...")
            final_video = final_video.set_audio(audio.subclip(0, final_video.duration))

        logger.info(f"开始写入最终文件: {OUTPUT_PATH}")
        final_video.write_videofile(
            OUTPUT_PATH,
            codec='libx264',
            audio_codec='aac',
            fps=TARGET_FPS,
            threads=os.cpu_count(),
            preset='fast',
            bitrate='4000k',
            logger='bar'
        )
        logger.info(f"视频输出成功: {OUTPUT_PATH}")
    except Exception as e:
        logger.error(f"处理过程中发生严重错误: {e}", exc_info=True)
    finally:
        logger.info("清理所有视频剪辑资源...")
        if 'digital_clip_raw' in locals() and digital_clip_raw: digital_clip_raw.close()
        if digital_clip_processed: digital_clip_processed.close()
        if material_clip_processed: material_clip_processed.close()
        if 'base_video' in locals() and base_video: base_video.close()
        if final_video: final_video.close()
        for clip in clips_to_concatenate: clip.close()
        for clip in subtitle_clips: clip.close()
        logger.info("=" * 50)
        logger.info("处理流程结束。")
        logger.info("=" * 50)
def generate_highlighted_segments(text):
    """生成带部分突出样式的文本片段列表"""
    # 短文本直接返回（避免后续处理错误）
    if len(text) < 2:
        return [{
            'text': text,
            'fontsize': FONT_SIZE,
            'color': FONT_COLOR
        }]
    
    # 随机决定是否突出（20%-40%概率）
    if random.random() < HIGHLIGHT_PROB:
        # 1. 随机选择1~2次突出
        num_highlights = random.choice([1, 2])
        highlight_flags = [False] * len(text)
        
        # 2. 随机选择突出位置和长度
        for _ in range(num_highlights):
            # 确定突出长度（2或4个字）
            length = random.choice([2, 4]) if len(text) >= 4 else 2
            # 随机选择起始位置
            start = random.randint(0, len(text) - length)
            # 标记突出区域
            for i in range(start, start + length):
                highlight_flags[i] = True

        # 3. 拆分连续片段
        segments = []
        current_segment = ''
        current_is_highlight = None
        for i, char in enumerate(text):
            is_highlight = highlight_flags[i]
            if current_is_highlight is None:
                current_is_highlight = is_highlight
                current_segment = char
            elif current_is_highlight == is_highlight:
                current_segment += char
            else:
                segments.append({
                    'text': current_segment,
                    'is_highlight': current_is_highlight
                })
                current_segment = char
                current_is_highlight = is_highlight
        if current_segment:
            segments.append({
                'text': current_segment,
                'is_highlight': current_is_highlight
            })

        # 4. 为每个片段设置样式
        result = []
        for seg in segments:
            if seg['is_highlight']:
                fontsize = FONT_SIZE + HIGHLIGHT_FONT_SIZE_INCREASE
                color = random.choice(HIGHLIGHT_COLORS)
            else:
                fontsize = FONT_SIZE
                color = FONT_COLOR
            result.append({
                'text': seg['text'],
                'fontsize': fontsize,
                'color': color
            })
        return result
    else:
        # 不突出则整行统一样式
        return [{
            'text': text,
            'fontsize': FONT_SIZE,
            'color': FONT_COLOR
        }]

if __name__ == "__main__":
    if not os.path.exists("font"):
        os.makedirs("font")
        logger.warning("创建了 'font' 文件夹，请将字体文件（如 simhei.ttf）放入其中。")
    if not os.path.exists(FONT_PATH):
         logger.error(f"字体文件未找到: {FONT_PATH}。字幕可能无法正常显示。")
    main()