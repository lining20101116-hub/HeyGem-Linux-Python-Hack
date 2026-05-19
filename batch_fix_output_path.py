#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量修复cleanup_service.py中所有output_file_path错误
一次性修复全部6个位置

修复策略：
- GroupedTask: 使用 data/grouped_tasks/{grouped_task_uuid}/
- GroupedMixVideo: 使用 result/grouped_mix/{grouped_mix_uuid}/
"""

import os
import shutil
from datetime import datetime


def create_backup(file_path):
    """创建备份文件"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = f"{file_path}.backup.{timestamp}"
    shutil.copy2(file_path, backup_path)
    print(f"[OK] 已创建备份: {backup_path}")
    return backup_path


def batch_fix_cleanup_service():
    """批量修复cleanup_service.py中的所有output_file_path错误"""

    file_path = "cleanup_service.py"

    if not os.path.exists(file_path):
        print(f"[ERROR] 文件不存在: {file_path}")
        return False

    # 创建备份
    backup_path = create_backup(file_path)

    # 读取文件内容
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    original_content = content
    fixes_applied = 0

    # 修复1: 第776-777行 - cleanup_grouped_mix_only() - GroupedMixVideo
    fix1_old = """                    try:
                        # 删除输出文件
                        if mix.output_file_path and os.path.exists(mix.output_file_path):
                            self._remove_directory(mix.output_file_path, stats)"""

    fix1_new = """                    try:
                        # 删除输出文件目录（修复：使用grouped_mix_uuid构建路径）
                        output_dir = os.path.join("result", "grouped_mix", mix.grouped_mix_uuid)
                        if os.path.exists(output_dir):
                            self._remove_directory(output_dir, stats)"""

    if fix1_old in content:
        content = content.replace(fix1_old, fix1_new)
        fixes_applied += 1
        print("[OK] 修复1: 第776-777行 (cleanup_grouped_mix_only - GroupedMixVideo)")

    # 修复2: 第996-997行 - get_user_video_file_stats() - GroupedMixVideo
    fix2_old = """                # 获取用户的 GroupedMixVideo 文件
                for mix in db.query(GroupedMixVideo).filter(GroupedMixVideo.user_id == user_id).all():
                    if mix.output_file_path and os.path.exists(mix.output_file_path):
                        file_size = self._get_directory_size(mix.output_file_path)"""

    fix2_new = """                # 获取用户的 GroupedMixVideo 文件
                for mix in db.query(GroupedMixVideo).filter(GroupedMixVideo.user_id == user_id).all():
                    output_dir = os.path.join("result", "grouped_mix", mix.grouped_mix_uuid)
                    if os.path.exists(output_dir):
                        file_size = self._get_directory_size(output_dir)"""

    if fix2_old in content:
        content = content.replace(fix2_old, fix2_new)
        fixes_applied += 1
        print("[OK] 修复2: 第996-997行 (get_user_video_file_stats - GroupedMixVideo)")

    # 修复3: 第1012-1013行 - get_user_video_file_stats() - GroupedTask
    fix3_old = """                # 获取用户的 GroupedTask 文件
                for task in db.query(GroupedTask).filter(GroupedTask.user_id == user_id).all():
                    if task.output_file_path and os.path.exists(task.output_file_path):
                        file_size = self._get_directory_size(task.output_file_path)"""

    fix3_new = """                # 获取用户的 GroupedTask 文件
                for task in db.query(GroupedTask).filter(GroupedTask.user_id == user_id).all():
                    output_dir = os.path.join("data", "grouped_tasks", task.grouped_task_uuid)
                    if os.path.exists(output_dir):
                        file_size = self._get_directory_size(output_dir)"""

    if fix3_old in content:
        content = content.replace(fix3_old, fix3_new)
        fixes_applied += 1
        print("[OK] 修复3: 第1012-1013行 (get_user_video_file_stats - GroupedTask)")

    # 修复4: 第1167-1168行 - auto_cleanup_expired_tasks() - GroupedTask
    fix4_old = """                for task in expired_tasks:
                    try:
                        # 删除关联的输出文件
                        if task.output_file_path and os.path.exists(task.output_file_path):
                            self._remove_directory(task.output_file_path, stats)"""

    fix4_new = """                for task in expired_tasks:
                    try:
                        # 删除关联的输出文件目录（修复：使用grouped_task_uuid构建路径）
                        output_dir = os.path.join("data", "grouped_tasks", task.grouped_task_uuid)
                        if os.path.exists(output_dir):
                            self._remove_directory(output_dir, stats)"""

    if fix4_old in content:
        content = content.replace(fix4_old, fix4_new)
        fixes_applied += 1
        print("[OK] 修复4: 第1167-1168行 (auto_cleanup_expired_tasks - GroupedTask)")

    # 修复5: 第1237-1238行 - auto_cleanup_expired_tasks() - GroupedMixVideo
    fix5_old = """                for mix in expired_mixes:
                    try:
                        # 删除输出文件
                        if mix.output_file_path and os.path.exists(mix.output_file_path):
                            self._remove_directory(mix.output_file_path, stats)"""

    fix5_new = """                for mix in expired_mixes:
                    try:
                        # 删除输出文件目录（修复：使用grouped_mix_uuid构建路径）
                        output_dir = os.path.join("result", "grouped_mix", mix.grouped_mix_uuid)
                        if os.path.exists(output_dir):
                            self._remove_directory(output_dir, stats)"""

    if fix5_old in content:
        content = content.replace(fix5_old, fix5_new)
        fixes_applied += 1
        print("[OK] 修复5: 第1237-1238行 (auto_cleanup_expired_tasks - GroupedMixVideo)")

    # 检查是否有变化
    if content == original_content:
        print("\n[WARNING] 未找到需要修复的代码，可能已经修复过了")
        return True

    # 写入修复后的内容
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(content)

    print(f"\n[OK] 成功应用 {fixes_applied}/5 个修复")
    print(f"[OK] 已保存到: {file_path}")
    print(f"\n备份文件: {backup_path}")

    return True


def clear_python_cache():
    """清理Python缓存"""
    print("\n清理Python缓存...")

    cache_dirs = []
    for root, dirs, files in os.walk("."):
        if "__pycache__" in dirs:
            cache_dir = os.path.join(root, "__pycache__")
            cache_dirs.append(cache_dir)

    for cache_dir in cache_dirs:
        try:
            shutil.rmtree(cache_dir)
            print(f"[OK] 已删除: {cache_dir}")
        except Exception as e:
            print(f"[ERROR] 删除失败 {cache_dir}: {e}")

    if not cache_dirs:
        print("[INFO] 没有找到缓存目录")
    else:
        print(f"[OK] 共清理 {len(cache_dirs)} 个缓存目录")


if __name__ == "__main__":
    print("=" * 60)
    print("批量修复 cleanup_service.py - output_file_path 错误")
    print("=" * 60)
    print()

    print("修复清单:")
    print("  1. [OK] 第714行 - cleanup_grouped_tasks_only (已在之前修复)")
    print("  2. [PENDING] 第776-777行 - cleanup_grouped_mix_only (GroupedMixVideo)")
    print("  3. [PENDING] 第996-997行 - get_user_video_file_stats (GroupedMixVideo)")
    print("  4. [PENDING] 第1012-1013行 - get_user_video_file_stats (GroupedTask)")
    print("  5. [PENDING] 第1167-1168行 - auto_cleanup_expired_tasks (GroupedTask)")
    print("  6. [PENDING] 第1237-1238行 - auto_cleanup_expired_tasks (GroupedMixVideo)")
    print()

    # 执行批量修复
    if batch_fix_cleanup_service():
        print("\n" + "=" * 60)
        print("[SUCCESS] 批量修复完成!")
        print("=" * 60)

        # 清理缓存
        clear_python_cache()

        print("\n下一步操作:")
        print("  1. 重启服务")
        print("  2. 测试清理功能")
        print("  3. 检查日志确认无错误")
    else:
        print("\n" + "=" * 60)
        print("[FAILED] 批量修复失败")
        print("=" * 60)
