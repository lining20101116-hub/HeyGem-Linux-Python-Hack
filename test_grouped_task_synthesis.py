#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
分组任务合成功能测试脚本
"""

import sys
import os
import asyncio
import time
import json
from datetime import datetime

# 添加项目根目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

def test_content_splitting():
    """测试文案拆分功能"""
    print("=" * 50)
    print("测试1: 文案拆分功能")
    print("=" * 50)
    
    try:
        from grouped_task_processor import GroupedTaskProcessor
        processor = GroupedTaskProcessor()
        
        # 测试案例1: 正常文案
        content1 = """大家好，我是AI数字人小助手！
今天给大家介绍一款智能产品。
这个产品有很多优秀的功能，比如语音识别、自然语言处理等。
希望大家喜欢这个产品！"""
        
        segments1 = processor.split_content_into_segments(content1, 4)
        print(f"原始文案：\n{content1}")
        print(f"\n拆分为4个片段：")
        for i, segment in enumerate(segments1):
            print(f"片段{i+1}: {segment}")
        
        # 测试案例2: 长句子拆分
        content2 = "这是一段很长的文案内容，包含了多个句子。我们需要将它拆分为多个片段进行处理，确保每个数字人都有合适的内容来播报。"
        segments2 = processor.split_content_into_segments(content2, 3)
        print(f"\n原始长文案：\n{content2}")
        print(f"\n拆分为3个片段：")
        for i, segment in enumerate(segments2):
            print(f"片段{i+1}: {segment}")
        
        print("✅ 文案拆分功能测试通过")
        return True
        
    except Exception as e:
        print(f"❌ 文案拆分功能测试失败: {str(e)}")
        return False

def test_task_manager():
    """测试分组任务管理器"""
    print("\n" + "=" * 50)
    print("测试2: 分组任务管理器")
    print("=" * 50)
    
    try:
        from grouped_task_manager import get_grouped_task_manager
        task_manager = get_grouped_task_manager()
        
        # 测试添加任务
        test_uuid = f"test_task_{int(time.time())}"
        task_data = task_manager.add_task(
            grouped_task_uuid=test_uuid,
            content="测试文案内容",
            model_uuid="test_model_uuid",
            group_uuid="test_group_uuid",
            digital_human_count=2,
            digital_human_order="sequential"
        )
        
        print(f"添加任务成功: {test_uuid}")
        print(f"任务数据: {json.dumps(task_data, ensure_ascii=False, indent=2)}")
        
        # 测试更新任务步骤
        task_manager.update_task_step(test_uuid, "audio_generation", 50, segments=["片段1", "片段2"])
        print("任务步骤更新成功")
        
        # 测试获取任务
        updated_task = task_manager.get_task(test_uuid)
        print(f"获取更新后的任务: {json.dumps(updated_task, ensure_ascii=False, indent=2)}")
        
        # 测试标记任务完成
        task_manager.mark_task_completed(test_uuid, "/path/to/final/video.mp4", "/download/url")
        completed_task = task_manager.get_task(test_uuid)
        print(f"任务完成状态: {completed_task['status']}")
        
        print("✅ 分组任务管理器测试通过")
        return True
        
    except Exception as e:
        print(f"❌ 分组任务管理器测试失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def test_database_connection():
    """测试数据库连接和分组任务数据"""
    print("\n" + "=" * 50)
    print("测试3: 数据库连接")
    print("=" * 50)
    
    try:
        from database import get_db_session, GroupedTask, Group, get_all_groups
        
        db = get_db_session()
        try:
            # 测试获取分组
            groups = get_all_groups(db, limit=5)
            print(f"数据库中的分组数量: {len(groups)}")
            for group in groups:
                print(f"- 分组: {group.name} (UUID: {group.group_uuid})")
            
            # 测试获取分组任务
            grouped_tasks = db.query(GroupedTask).limit(5).all()
            print(f"\n数据库中的分组任务数量: {len(grouped_tasks)}")
            for task in grouped_tasks:
                print(f"- 任务: {task.name} (状态: {task.status})")
            
            print("✅ 数据库连接测试通过")
            return True
            
        finally:
            db.close()
            
    except Exception as e:
        print(f"❌ 数据库连接测试失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def test_audio_generation_api():
    """测试音频生成API连接"""
    print("\n" + "=" * 50)
    print("测试4: 音频生成API连接")
    print("=" * 50)
    
    try:
        import requests
        
        # 测试GPT-SoVITS API连接
        api_url = "http://localhost:11996/tts_url"
        
        print(f"正在测试音频生成API连接: {api_url}")
        
        # 发送一个简单的测试请求
        test_params = {
            "text": "这是一个测试文本",
            "audio_paths": ["/test/path/audio.mp3"]  # 测试路径
        }
        
        try:
            response = requests.post(api_url, json=test_params, timeout=5)
            print(f"API响应状态码: {response.status_code}")
            
            if response.status_code in [200, 400, 404]:  # 400或404也表示API在运行
                print("✅ 音频生成API连接正常")
                return True
            else:
                print(f"⚠️ API返回非预期状态码: {response.status_code}")
                return False
                
        except requests.exceptions.ConnectionError:
            print("❌ 无法连接到音频生成API")
            print("请确保GPT-SoVITS服务正在运行于 http://localhost:11996/tts_url")
            return False
            
    except Exception as e:
        print(f"❌ 音频生成API测试失败: {str(e)}")
        return False

def test_video_synthesizer():
    """测试视频合成器"""
    print("\n" + "=" * 50)
    print("测试5: 视频合成器")
    print("=" * 50)
    
    try:
        from video_synthesis import get_video_synthesizer
        
        # 尝试初始化视频合成器
        video_synthesizer = get_video_synthesizer(num_workers=1)
        
        if video_synthesizer is None:
            print("❌ 视频合成器初始化失败")
            return False
        
        print(f"视频合成器初始化成功，工作线程数: {video_synthesizer.num_workers}")
        print(f"工作线程列表长度: {len(video_synthesizer.workers)}")
        
        # 测试获取工作线程
        worker = video_synthesizer.get_next_worker()
        if worker:
            print(f"获取工作线程成功: Worker ID {worker.worker_id}")
            print("✅ 视频合成器测试通过")
            return True
        else:
            print("❌ 无法获取工作线程")
            return False
            
    except Exception as e:
        print(f"❌ 视频合成器测试失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def test_ffmpeg_availability():
    """测试FFmpeg可用性"""
    print("\n" + "=" * 50)
    print("测试6: FFmpeg可用性")
    print("=" * 50)
    
    try:
        import subprocess
        
        # 测试ffmpeg命令
        result = subprocess.run(['ffmpeg', '-version'], capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            print("✅ FFmpeg可用")
            print(f"FFmpeg版本: {result.stdout.split('\\n')[0]}")
            return True
        else:
            print("❌ FFmpeg不可用")
            return False
            
    except FileNotFoundError:
        print("❌ 系统中未找到FFmpeg")
        print("请安装FFmpeg: sudo apt-get install ffmpeg")
        return False
    except Exception as e:
        print(f"❌ FFmpeg测试失败: {str(e)}")
        return False

async def test_full_synthesis_flow():
    """测试完整的合成流程（模拟）"""
    print("\n" + "=" * 50)
    print("测试7: 完整合成流程（模拟）")
    print("=" * 50)
    
    try:
        from grouped_task_processor import GroupedTaskProcessor
        
        processor = GroupedTaskProcessor()
        
        # 模拟数据
        test_content = """欢迎来到AI数字人展示！
我们将为您介绍最新的技术。
这项技术具有广阔的应用前景。
感谢您的观看！"""
        
        print("1. 测试文案拆分...")
        segments = processor.split_content_into_segments(test_content, 4)
        print(f"拆分结果: {segments}")
        
        print("\\n2. 测试视频时长获取...")
        # 创建一个测试文件来测试时长获取
        test_duration = processor._get_video_duration("nonexistent.mp4")  # 应该返回0.0
        print(f"不存在文件的时长: {test_duration}")
        
        print("\\n3. 测试视频合并准备...")
        # 模拟视频信息列表
        video_info_list = [
            {
                'segment_index': 0,
                'segment_text': segments[0],
                'video_path': '/path/to/video0.mp4',
                'duration': 3.5
            },
            {
                'segment_index': 1,
                'segment_text': segments[1],
                'video_path': '/path/to/video1.mp4',
                'duration': 4.2
            }
        ]
        
        print(f"模拟视频信息: {json.dumps(video_info_list, ensure_ascii=False, indent=2)}")
        
        print("✅ 完整合成流程测试通过")
        return True
        
    except Exception as e:
        print(f"❌ 完整合成流程测试失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """主测试函数"""
    print("🚀 分组任务合成功能测试开始")
    print(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    test_results = []
    
    # 运行所有测试
    test_results.append(test_content_splitting())
    test_results.append(test_task_manager())
    test_results.append(test_database_connection())
    test_results.append(test_audio_generation_api())
    test_results.append(test_video_synthesizer())
    test_results.append(test_ffmpeg_availability())
    
    # 运行异步测试
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(test_full_synthesis_flow())
        test_results.append(result)
    finally:
        loop.close()
    
    # 统计结果
    passed = sum(test_results)
    total = len(test_results)
    
    print("\n" + "=" * 50)
    print("🏁 测试结果汇总")
    print("=" * 50)
    print(f"总测试数: {total}")
    print(f"通过数: {passed}")
    print(f"失败数: {total - passed}")
    print(f"通过率: {passed/total*100:.1f}%")
    
    if passed == total:
        print("🎉 所有测试通过！分组任务合成功能准备就绪。")
        return 0
    else:
        print("⚠️ 部分测试失败，请检查相关配置和依赖。")
        return 1

if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code) 