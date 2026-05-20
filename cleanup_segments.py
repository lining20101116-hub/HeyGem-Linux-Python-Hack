#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
清理分组混剪的segment文件
这些segment文件在混剪完成后不再需要，可以安全删除以节省磁盘空间
"""

import os
import shutil
from pathlib import Path

def cleanup_segments():
    """清理所有分组混剪任务的segment文件"""
    base_dir = "data/grouped_mix"
    
    if not os.path.exists(base_dir):
        print(f"目录不存在: {base_dir}")
        return
    
    total_size = 0
    cleaned_count = 0
    
    # 遍历所有分组混剪任务目录
    for task_dir in os.listdir(base_dir):
        task_path = os.path.join(base_dir, task_dir)
        
        if not os.path.isdir(task_path):
            continue
        
        segment_dir = os.path.join(task_path, "segments")
        
        if os.path.exists(segment_dir):
            # 计算segment目录大小
            dir_size = sum(
                os.path.getsize(os.path.join(dirpath, filename))
                for dirpath, dirnames, filenames in os.walk(segment_dir)
                for filename in filenames
            )
            
            size_mb = dir_size / (1024 * 1024)
            total_size += dir_size
            
            print(f"发现segment目录: {segment_dir}")
            print(f"  大小: {size_mb:.2f} MB")
            
            # 询问是否删除
            response = input(f"  是否删除? (y/n): ").strip().lower()
            
            if response == 'y':
                try:
                    shutil.rmtree(segment_dir)
                    cleaned_count += 1
                    print(f"  ✓ 已删除")
                    
                    # 如果父目录为空，也删除
                    if not os.listdir(task_path):
                        os.rmdir(task_path)
                        print(f"  ✓ 已删除空目录: {task_path}")
                except Exception as e:
                    print(f"  ✗ 删除失败: {e}")
            else:
                print(f"  - 跳过")
    
    total_size_mb = total_size / (1024 * 1024)
    print(f"\n统计:")
    print(f"  已清理 {cleaned_count} 个segment目录")
    print(f"  释放空间: {total_size_mb:.2f} MB")

def cleanup_all_segments():
    """批量清理所有segment文件（不询问）"""
    base_dir = "data/grouped_mix"
    
    if not os.path.exists(base_dir):
        print(f"目录不存在: {base_dir}")
        return
    
    total_size = 0
    cleaned_count = 0
    
    # 遍历所有分组混剪任务目录
    for task_dir in os.listdir(base_dir):
        task_path = os.path.join(base_dir, task_dir)
        
        if not os.path.isdir(task_path):
            continue
        
        segment_dir = os.path.join(task_path, "segments")
        
        if os.path.exists(segment_dir):
            # 计算segment目录大小
            dir_size = sum(
                os.path.getsize(os.path.join(dirpath, filename))
                for dirpath, dirnames, filenames in os.walk(segment_dir)
                for filename in filenames
            )
            
            size_mb = dir_size / (1024 * 1024)
            total_size += dir_size
            
            print(f"清理segment目录: {segment_dir} ({size_mb:.2f} MB)")
            
            try:
                shutil.rmtree(segment_dir)
                cleaned_count += 1
                print(f"  ✓ 已删除")
                
                # 如果父目录为空，也删除
                if not os.listdir(task_path):
                    os.rmdir(task_path)
                    print(f"  ✓ 已删除空目录: {task_path}")
            except Exception as e:
                print(f"  ✗ 删除失败: {e}")
    
    total_size_mb = total_size / (1024 * 1024)
    print(f"\n统计:")
    print(f"  已清理 {cleaned_count} 个segment目录")
    print(f"  释放空间: {total_size_mb:.2f} MB")

if __name__ == "__main__":
    import sys
    
    print("=" * 60)
    print("分组混剪segment文件清理工具")
    print("=" * 60)
    print()
    
    if len(sys.argv) > 1 and sys.argv[1] == "--all":
        print("批量清理模式（不询问）")
        print()
        cleanup_all_segments()
    else:
        print("交互清理模式（每个目录询问）")
        print("提示: 使用 --all 参数可批量清理所有segment文件")
        print()
        cleanup_segments()
    
    print()
    print("清理完成！")

