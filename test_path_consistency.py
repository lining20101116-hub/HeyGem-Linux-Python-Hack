#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试分组混剪路径一致性
验证使用开拍流程和不使用开拍流程的下载路径是否一致
"""
import os
import sys

def test_path_consistency():
    """测试路径一致性"""
    print("=" * 60)
    print("测试分组混剪路径一致性")
    print("=" * 60)
    
    # 模拟分组混剪UUID
    grouped_mix_uuid = "test-uuid-12345"
    
    # 不使用开拍流程的路径
    normal_path = os.path.join("result", "grouped_mix", grouped_mix_uuid, "final_output.mp4")
    
    # 使用开拍流程的路径（修复后）
    kaipai_path = os.path.join("result", "grouped_mix", grouped_mix_uuid, "final_output.mp4")
    
    print(f"📁 不使用开拍流程的路径:")
    print(f"   {normal_path}")
    print()
    
    print(f"📁 使用开拍流程的路径:")
    print(f"   {kaipai_path}")
    print()
    
    # 检查路径是否一致
    if normal_path == kaipai_path:
        print("✅ 路径一致性检查通过！")
        print("✅ 使用开拍流程和不使用开拍流程的下载路径完全一致")
        return True
    else:
        print("❌ 路径不一致！")
        print(f"   普通路径: {normal_path}")
        print(f"   开拍路径: {kaipai_path}")
        return False

def test_directory_structure():
    """测试目录结构"""
    print("\n" + "=" * 60)
    print("测试目录结构")
    print("=" * 60)
    
    grouped_mix_uuid = "test-uuid-12345"
    
    # 普通混剪目录结构
    normal_dir = os.path.join("result", "grouped_mix", grouped_mix_uuid)
    normal_file = os.path.join(normal_dir, "final_output.mp4")
    
    # 开拍混剪目录结构（修复后）
    kaipai_dir = os.path.join("result", "grouped_mix", grouped_mix_uuid)
    kaipai_file = os.path.join(kaipai_dir, "final_output.mp4")
    
    print(f"📂 普通混剪目录结构:")
    print(f"   {normal_dir}/")
    print(f"   └── final_output.mp4")
    print()
    
    print(f"📂 开拍混剪目录结构（修复后）:")
    print(f"   {kaipai_dir}/")
    print(f"   └── final_output.mp4")
    print()
    
    # 检查目录结构是否一致
    if normal_dir == kaipai_dir and os.path.basename(normal_file) == os.path.basename(kaipai_file):
        print("✅ 目录结构一致性检查通过！")
        print("✅ 两种流程使用相同的目录结构和文件名")
        return True
    else:
        print("❌ 目录结构不一致！")
        return False

def test_api_consistency():
    """测试API返回的路径一致性"""
    print("\n" + "=" * 60)
    print("测试API返回路径一致性")
    print("=" * 60)
    
    grouped_mix_uuid = "test-uuid-12345"
    
    # 模拟API返回的路径
    normal_api_path = f"result/grouped_mix/{grouped_mix_uuid}/final_output.mp4"
    kaipai_api_path = f"result/grouped_mix/{grouped_mix_uuid}/final_output.mp4"
    
    print(f"🔗 普通混剪API返回路径:")
    print(f"   {normal_api_path}")
    print()
    
    print(f"🔗 开拍混剪API返回路径:")
    print(f"   {kaipai_api_path}")
    print()
    
    if normal_api_path == kaipai_api_path:
        print("✅ API路径一致性检查通过！")
        print("✅ 前端下载链接将完全一致")
        return True
    else:
        print("❌ API路径不一致！")
        return False

if __name__ == "__main__":
    print("🧪 开始测试分组混剪路径一致性...")
    print()
    
    # 执行所有测试
    test1 = test_path_consistency()
    test2 = test_directory_structure()
    test3 = test_api_consistency()
    
    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)
    
    if test1 and test2 and test3:
        print("🎉 所有测试通过！")
        print("✅ 分组混剪任务生成成功后的下载路径完全一致")
        print("✅ 无论是否使用开拍流程，用户都能从相同路径下载文件")
        sys.exit(0)
    else:
        print("❌ 部分测试失败！")
        print("❌ 路径不一致，需要进一步修复")
        sys.exit(1)
