#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试集成开拍流程到分组混剪
"""
import os
import sys
import time
from test_kaipai_workflow import KaipaiWorkflowTest

def test_integrated_kaipai():
    """测试集成开拍流程"""
    print("=" * 60)
    print("测试集成开拍流程到分组混剪")
    print("=" * 60)
    
    # 测试参数
    video_path = "result/grouped_mix/e58f199c-4986-4b4c-ac2a-27ac2dfc9992/final_output.mp4"
    recipe_id = 1740048719723189
    output_filename = "测试分组混剪任务"  # 使用分组混剪任务名称
    
    # 检查视频文件是否存在
    if not os.path.exists(video_path):
        print(f"❌ 测试视频文件不存在: {video_path}")
        return False
    
    print(f"📹 测试视频: {video_path}")
    print(f"🎬 开拍模板ID: {recipe_id}")
    print(f"📝 输出文件名: {output_filename}")
    print()
    
    try:
        # 创建开拍工作流实例
        kaipai_workflow = KaipaiWorkflowTest(
            video_path=video_path,
            recipe_id=recipe_id,
            output_filename=output_filename
        )
        
        # 执行完整的开拍流程
        print("🚀 开始执行开拍流程...")
        start_time = time.time()
        
        success = kaipai_workflow.run()
        
        end_time = time.time()
        duration = end_time - start_time
        
        if success:
            output_path = kaipai_workflow.get_output_path()
            print()
            print("=" * 60)
            print("✅ 开拍流程执行成功！")
            print("=" * 60)
            print(f"📁 输出文件: {output_path}")
            print(f"⏱️  总耗时: {duration:.2f}秒")
            
            # 检查文件是否存在
            if output_path and os.path.exists(output_path):
                file_size = os.path.getsize(output_path)
                print(f"📊 文件大小: {file_size / 1024 / 1024:.2f} MB")
                print(f"✅ 文件验证成功")
            else:
                print("❌ 输出文件不存在")
                return False
                
        else:
            print()
            print("=" * 60)
            print("❌ 开拍流程执行失败！")
            print("=" * 60)
            return False
            
    except Exception as e:
        print(f"❌ 执行过程中发生错误: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    return True

if __name__ == "__main__":
    success = test_integrated_kaipai()
    sys.exit(0 if success else 1)
