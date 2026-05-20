#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
清理根目录下的 MoviePy 临时文件
这些文件是 MoviePy 在处理视频时遗留的临时文件
"""

import os
import glob

def cleanup_moviepy_temp_files():
    """清理根目录下的 MoviePy 临时文件"""
    
    # MoviePy 临时文件的模式
    patterns = [
        "*TEMP_MPY*.mp4",
        "*TEMP_MPY*.m4a",
        "*TEMP_MPY*.wav",
    ]
    
    total_size = 0
    total_count = 0
    
    print("扫描 MoviePy 临时文件...")
    print()
    
    for pattern in patterns:
        files = glob.glob(pattern)
        
        for file_path in files:
            if os.path.isfile(file_path):
                file_size = os.path.getsize(file_path)
                total_size += file_size
                total_count += 1
                
                size_kb = file_size / 1024
                print(f"发现临时文件: {file_path} ({size_kb:.2f} KB)")
                
                try:
                    os.remove(file_path)
                    print(f"  ✓ 已删除")
                except Exception as e:
                    print(f"  ✗ 删除失败: {e}")
    
    total_size_mb = total_size / (1024 * 1024)
    
    print()
    print("=" * 60)
    print(f"清理完成！")
    print(f"共清理 {total_count} 个临时文件")
    print(f"释放空间: {total_size_mb:.2f} MB")
    print("=" * 60)

if __name__ == "__main__":
    cleanup_moviepy_temp_files()

