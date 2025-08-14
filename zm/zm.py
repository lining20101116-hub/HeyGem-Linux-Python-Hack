# -*- coding: utf-8 -*-
import re
import os

def generate_subtitle(original_text, duration, output_path, max_chars_per_line=15, min_segment_duration=0.8):
    """
    生成SRT字幕文件的通用方法
    自动按标点拆分，并将超过 max_chars_per_line 的字幕进一步拆分为多行

    参数:
    original_text (str): 原始文案内容
    duration (float): 视频总时长(秒)
    output_path (str): 输出文件的绝对路径
    max_chars_per_line (int): 每行最多字符数（推荐15~25）
    min_segment_duration (float): 每条字幕最小持续时间（防止过快消失）

    返回:
    bool: 生成成功返回True，失败返回False
    """
    try:
        # 预处理：移除换行符，保留所有字符
        clean_text = original_text.replace('\n', '').strip()
        if not clean_text:
            raise ValueError("原始文本为空")

        # 计算总字符数
        total_chars = len(clean_text)

        # 第一步：按中文标点符号拆分句子
        pattern = r'[，。：；！？——]'  # 中文常见断句标点
        segments = re.split(pattern, clean_text)
        segments = [s.strip() for s in segments if s.strip()]  # 去空

        # 第二步：将超过 max_chars_per_line 的句子拆成多行
        final_segments = []

        def split_long_segment(s, max_len):
            """将长字符串按每段不超过 max_len 拆分"""
            parts = []
            while len(s) > max_len:
                parts.append(s[:max_len])
                s = s[max_len:]
            if s:
                parts.append(s)
            return parts

        for seg in segments:
            if len(seg) > max_chars_per_line:
                split_parts = split_long_segment(seg, max_chars_per_line)
                final_segments.extend(split_parts)
            else:
                final_segments.append(seg)

        # 计算每个字幕段的时长分配
        # 先计算基础时长分配（按字符数比例）
        segment_chars = [len(seg) for seg in final_segments]
        total_segment_chars = sum(segment_chars)

        # 计算每个字幕段的基础时长
        base_durations = []
        for chars in segment_chars:
            base_duration = (chars / total_segment_chars) * duration
            base_durations.append(base_duration)

        # 确保每个字幕段至少显示 min_segment_duration 秒
        adjusted_durations = []
        total_min_duration = 0

        for base_dur in base_durations:
            if base_dur < min_segment_duration:
                adjusted_durations.append(min_segment_duration)
                total_min_duration += min_segment_duration
            else:
                adjusted_durations.append(base_dur)
                total_min_duration += base_dur

        # 如果总时长超过视频时长，需要按比例缩放
        if total_min_duration > duration:
            scale_factor = duration / total_min_duration
            adjusted_durations = [dur * scale_factor for dur in adjusted_durations]
            print(f"⚠️  字幕总时长超过视频时长，已按比例缩放 (缩放因子: {scale_factor:.3f})")

        # 确保字幕总时长等于视频时长
        current_total = sum(adjusted_durations)
        if abs(current_total - duration) > 0.1:  # 允许0.1秒的误差
            # 按比例调整最后几个字幕段的时长
            time_diff = duration - current_total
            # 将时间差分配给最后几个字幕段
            for i in range(min(3, len(adjusted_durations))):
                idx = len(adjusted_durations) - 1 - i
                adjusted_durations[idx] += time_diff / min(3, len(adjusted_durations))

        # 生成SRT字幕内容
        srt_content = []
        current_time = 0.0
        segment_index = 1

        for i, segment in enumerate(final_segments):
            seg_duration = adjusted_durations[i]

            # 开始时间
            start_h = int(current_time // 3600)
            start_m = int((current_time % 3600) // 60)
            start_s = int(current_time % 60)
            start_ms = int((current_time - int(current_time)) * 1000)

            # 结束时间
            end_time = current_time + seg_duration
            end_h = int(end_time // 3600)
            end_m = int((end_time % 3600) // 60)
            end_s = int(end_time % 60)
            end_ms = int((end_time - int(end_time)) * 1000)

            # 格式化时间戳（SRT 标准：hh:mm:ss,ms）
            start_str = f"{start_h:02d}:{start_m:02d}:{start_s:02d},{start_ms:03d}"
            end_str = f"{end_h:02d}:{end_m:02d}:{end_s:02d},{end_ms:03d}"

            # 添加字幕块
            srt_content.append(f"{segment_index}\n{start_str} --> {end_str}\n{segment}\n")

            # 更新时间与索引
            current_time += seg_duration
            segment_index += 1

        # 写入SRT文件
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(srt_content))

        # 输出统计信息
        final_total_time = sum(adjusted_durations)
        print(f"✅ 字幕文件已生成: {output_path}")
        print(f"📊 总字符数: {total_chars} 字符")
        print(f"📌 原始句子数: {len(segments)} 段")
        print(f"🎬 最终字幕条数: {len(final_segments)} 条")
        print(f"⏱️  视频总时长: {duration:.3f} 秒")
        print(f"⏱️  字幕总时长: {final_total_time:.3f} 秒")
        print(f"📏 单行最大字符数: {max_chars_per_line}")
        print(f"🛡️  最小字幕显示时间: {min_segment_duration} 秒")

        return True

    except Exception as e:
        print(f"❌ 生成字幕文件时出错: {str(e)}")
        return False


# ================== 使用示例 ==================
if __name__ == "__main__":
    # 原始文案
    original_text = (
        "美股昨夜遭遇惊魂暴跌，道指狂泄600点，纳指暴跌超2%，一夜蒸发万亿美元市值。"
        "这场风暴由两个导火索点燃：特朗普政府突袭式加征关税，叠加美国非农就业数据史诗级下修——前两月合计砍掉25.8万个岗位，失业率飙至三年高位。"
        "全球资本市场瞬间卷入漩涡，富时中国A50期货夜盘应声下跌0.22%，北向资金单日抛售57亿元，杠杆资金敏感度升至冰点。"
        "历史经验显示，此类暴跌后A股次日开盘平均跌幅达0.8%，周一跳空低开几成定局。"
        "但A股绝非美股翻版。三大韧性基因正构筑防火墙：国内宽松政策火力全开，央行明确降准降息工具箱待启，万亿级科技创新再贷款周一落地。"
        "美联储降息概率骤升至75%，美元指数暴跌1.4%打开人民币资产反弹空间。"
        "更关键的是，数据印证A股与美股联动性持续减弱，过去一年跟跌概率从70%锐减至45%。"
        "周五亚太市场普跌时，沪指仅微跌0.37%，显露出独立行情基因。"
        "下周多空决战聚焦三大信号：一是3550点防线保卫战，该位置若失守可能触发融资盘踩踏，但3500点政策底有国家队重兵驻守。"
        "二是周三关键变盘窗口，若量能突破1.8万亿且站稳3580点，技术性反转将确认。"
        "三是8月7日关税谈判最终章，出口链企业迎来生死判决。"
        "资金暗战已现布局玄机。防御端高股息板块成避风港，银行股5.8%股息率吸引债市迁徙资金，黄金股受益金价暴涨站上3400美元。"
        "进攻端科技革命蓄势待发，5000亿再贷款精准灌溉半导体设备，AI产业链向液冷服务器、智能体等纵深领域切换。"
        "而消费板块凭借业绩确定性，或成震荡市稀缺筹码。"
        "风暴眼中更需要清醒认知：美股暴跌只是A股行情的注脚而非剧本。"
        "当全球资本在衰退恐慌中颤抖，中国资产正凭借政策底牌与产业变革，酝酿新一轮价值重估。"
    )

    # 视频总时长（秒）
    duration = 134.661224

    # 输出路径（可自定义）
    output_path = "subtitles.srt"

    # 调用函数生成字幕
    success = generate_subtitle(
        original_text=original_text,
        duration=duration,
        output_path=output_path,
        max_chars_per_line=15,       # 每行最多15个字符
        min_segment_duration=0.8     # 每条字幕至少显示0.8秒
    )

    if success:
        print("🎉 字幕生成成功！")
    else:
        print("💥 字幕生成失败！")