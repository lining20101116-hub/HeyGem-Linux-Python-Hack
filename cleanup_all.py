#!/usr/bin/env python3
"""
一键清理命令行工具
支持交互模式和批量模式，可选择清除缓存、历史数据或全部
"""

import argparse
import sys
import getpass
from typing import Optional

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

from cleanup_service import get_cleanup_service, CleanupStats


def print_banner():
    """打印横幅"""
    print("=" * 60)
    print("  HeyGem 一键清理工具")
    print("=" * 60)
    print()


def print_preview(preview):
    """打印预览信息"""
    print("\n📊 当前数据统计：")
    print("-" * 40)

    cache = preview.to_dict()['cache']
    history = preview.to_dict()['history']

    print("\n🗂️  缓存数据：")
    print(f"  • Temp 目录: {cache['temp']['files']} 个文件, {cache['temp']['size_formatted']}")
    print(f"  • MoviePy 临时: {cache['moviepy']['files']} 个文件, {cache['moviepy']['size_formatted']}")
    print(f"  • Segments: {cache['segments']['files']} 个文件, {cache['segments']['size_formatted']}")
    print(f"  • Redis: 任务 {cache['redis']['task_keys']} 个, 验证码 {cache['redis']['captcha_keys']} 个")

    print("\n📁 历史数据：")
    print(f"  • Result 目录: {history['result']['files']} 个文件, {history['result']['size_formatted']}")
    print(f"  • Log 目录: {history['log']['files']} 个文件, {history['log']['size_formatted']}")

    print("\n📋 数据库记录：")
    db = history['database']
    print(f"  • 普通任务: {db['tasks']} 条")
    print(f"  • 分组任务: {db['grouped_tasks']} 条")
    print(f"  • 分组混剪: {db['grouped_mix_videos']} 条")
    print(f"  • 混剪视频: {db['mix_videos']} 条")
    print(f"  • 批处理: {db['batch_processes']} 条")
    print(f"  • 开拍任务: {db['kaipai_tasks']} 条")

    print("\n" + "-" * 40)
    print(f"📦 总数据量: {preview.to_dict()['total_size_formatted']}")
    print()


def print_stats(stats: CleanupStats, title: str = "清理结果"):
    """打印清理统计"""
    print(f"\n✅ {title}：")
    print("-" * 40)
    print(f"  • 文件删除: {stats.files_removed} 个")
    print(f"  • 目录删除: {stats.directories_removed} 个")
    print(f"  • 数据库记录删除: {stats.db_records_removed} 条")
    print(f"  • Redis 键删除: {stats.redis_keys_removed} 个")
    print(f"  • 释放空间: {stats.space_freed_formatted}")

    if stats.errors:
        print(f"\n⚠️  错误 ({len(stats.errors)} 个)：")
        for err in stats.errors[:5]:  # 只显示前5个
            print(f"    - {err}")
        if len(stats.errors) > 5:
            print(f"    ... 还有 {len(stats.errors) - 5} 个错误")
    print()


def confirm_action(message: str) -> bool:
    """确认操作"""
    response = input(f"\n⚠️  {message} (y/N): ").strip().lower()
    return response == 'y'


def interactive_mode():
    """交互模式"""
    print_banner()

    service = get_cleanup_service()

    # 显示预览
    print("正在加载数据统计...")
    preview = service.preview_cleanup(user_id=None, is_admin=True)
    print_preview(preview)

    # 选择清理类型
    print("\n请选择清理类型：")
    print("  1. 仅清理缓存（Temp、MoviePy、Segments、Redis）")
    print("  2. 仅清理历史数据（Result、Log、数据库记录）")
    print("  3. 全面清理（缓存 + 历史数据）")
    print("  0. 退出")

    choice = input("\n请输入选项 (0-3): ").strip()

    if choice == '0':
        print("\n👋 已取消操作")
        return

    if choice not in ['1', '2', '3']:
        print("\n❌ 无效选项")
        return

    # 确认操作
    type_names = {
        '1': '缓存',
        '2': '历史数据',
        '3': '所有数据'
    }

    if not confirm_action(f"确定要清理{type_names[choice]}吗？此操作不可逆！"):
        print("\n👋 已取消操作")
        return

    # 执行清理
    print("\n🚀 开始清理...")

    if choice == '1':
        stats = service.cleanup_all_cache()
        print_stats(stats, "缓存清理结果")
    elif choice == '2':
        stats = service.cleanup_all_history(user_id=None, is_admin=True)
        print_stats(stats, "历史数据清理结果")
    elif choice == '3':
        results = service.cleanup_all(user_id=None, is_admin=True)
        print_stats(results['cache'], "缓存清理结果")
        print_stats(results['history'], "历史数据清理结果")

    print("✨ 清理完成！")


def batch_mode(args):
    """批量模式"""
    print_banner()

    service = get_cleanup_service()

    # 显示预览
    if args.preview:
        preview = service.preview_cleanup(user_id=None, is_admin=True)
        print_preview(preview)
        return

    # 确认操作（非 --yes 模式）
    if not args.yes:
        type_names = {
            'cache': '缓存',
            'history': '历史数据',
            'all': '所有数据'
        }
        if not confirm_action(f"确定要清理{type_names[args.type]}吗？此操作不可逆！"):
            print("\n👋 已取消操作")
            return

    # 执行清理
    print("\n🚀 开始清理...")

    if args.type == 'cache':
        stats = service.cleanup_all_cache()
        print_stats(stats, "缓存清理结果")
    elif args.type == 'history':
        stats = service.cleanup_all_history(user_id=None, is_admin=True)
        print_stats(stats, "历史数据清理结果")
    elif args.type == 'all':
        results = service.cleanup_all(user_id=None, is_admin=True)
        print_stats(results['cache'], "缓存清理结果")
        print_stats(results['history'], "历史数据清理结果")

    print("✨ 清理完成！")


def main():
    parser = argparse.ArgumentParser(
        description="HeyGem 一键清理工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python cleanup_all.py                    # 交互模式
  python cleanup_all.py --preview          # 预览要清理的数据
  python cleanup_all.py --type cache       # 清理缓存
  python cleanup_all.py --type history     # 清理历史数据
  python cleanup_all.py --type all         # 全面清理
  python cleanup_all.py --type all --yes   # 全面清理（不询问）
        """
    )

    parser.add_argument(
        '--type', '-t',
        choices=['cache', 'history', 'all'],
        help='清理类型: cache(缓存), history(历史数据), all(全部)'
    )

    parser.add_argument(
        '--preview', '-p',
        action='store_true',
        help='仅预览要清理的数据，不执行清理'
    )

    parser.add_argument(
        '--yes', '-y',
        action='store_true',
        help='跳过确认提示，直接执行清理（危险！）'
    )

    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='显示详细日志'
    )

    args = parser.parse_args()

    if args.verbose:
        import logging
        logging.getLogger().setLevel(logging.DEBUG)

    try:
        if args.type or args.preview:
            batch_mode(args)
        else:
            interactive_mode()
    except KeyboardInterrupt:
        print("\n\n👋 操作已取消")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ 发生错误: {e}")
        logger.exception("清理过程中发生错误")
        sys.exit(1)


if __name__ == "__main__":
    main()
