"""
封面系统数据初始化脚本

初始化系统预设模板和字体数据到数据库。
首次部署或升级时运行此脚本。
"""

import json
import uuid
from datetime import datetime
from pathlib import Path

from database import (
    SessionLocal, engine, Base,
    CoverTemplate, CoverFont,
    get_cover_template, create_cover_template,
    get_cover_font, create_cover_font
)
from cover_templates import PRESET_TEMPLATES


def init_database_tables():
    """创建数据库表（如果不存在）"""
    print("正在检查/创建数据库表...")
    Base.metadata.create_all(bind=engine)
    print("数据库表已就绪")


def init_system_templates():
    """初始化系统预设模板"""
    print("\n正在初始化系统预设模板...")

    db = SessionLocal()
    try:
        added_count = 0
        skipped_count = 0

        for template_data in PRESET_TEMPLATES:
            name = template_data['name']

            # 检查是否已存在同名系统模板
            existing = db.query(CoverTemplate).filter(
                CoverTemplate.name == name,
                CoverTemplate.template_type == 'system'
            ).first()

            if existing:
                print(f"  [跳过] {name} (已存在)")
                skipped_count += 1
                continue

            # 创建新模板
            template = CoverTemplate(
                template_uuid=str(uuid.uuid4()),
                name=name,
                description=template_data.get('description', ''),
                template_type='system',
                orientation=template_data.get('orientation', 'vertical'),
                config_json=json.dumps(template_data.get('config', {}), ensure_ascii=False),
                is_active='true',
                use_count=0,
                created_time=datetime.now(),
                updated_time=datetime.now()
            )
            db.add(template)
            print(f"  [添加] {name}")
            added_count += 1

        db.commit()
        print(f"\n系统模板初始化完成: 添加 {added_count} 个, 跳过 {skipped_count} 个")

    except Exception as e:
        db.rollback()
        print(f"初始化系统模板失败: {e}")
        raise
    finally:
        db.close()


def init_fonts():
    """初始化字体数据"""
    print("\n正在初始化字体数据...")

    # 读取字体清单
    manifest_path = Path(__file__).parent / 'font' / 'font_manifest.json'
    if not manifest_path.exists():
        print(f"  警告: 字体清单文件不存在: {manifest_path}")
        return

    with open(manifest_path, 'r', encoding='utf-8') as f:
        manifest = json.load(f)

    fonts = manifest.get('fonts', [])
    if not fonts:
        print("  警告: 字体清单为空")
        return

    db = SessionLocal()
    try:
        added_count = 0
        skipped_count = 0

        for font_data in fonts:
            font_file = font_data.get('font_file')
            if not font_file:
                continue

            # 检查是否已存在
            existing = db.query(CoverFont).filter(
                CoverFont.font_file == font_file
            ).first()

            if existing:
                print(f"  [跳过] {font_data.get('font_name', font_file)} (已存在)")
                skipped_count += 1
                continue

            # 创建新字体记录
            font = CoverFont(
                font_name=font_data.get('font_name', font_file),
                font_family=font_data.get('font_family', ''),
                font_file=font_file,
                font_category=font_data.get('font_category', 'other'),
                is_active='true',
                sort_order=font_data.get('sort_order', 99)
            )
            db.add(font)
            print(f"  [添加] {font_data.get('font_name', font_file)}")
            added_count += 1

        db.commit()
        print(f"\n字体数据初始化完成: 添加 {added_count} 个, 跳过 {skipped_count} 个")

    except Exception as e:
        db.rollback()
        print(f"初始化字体数据失败: {e}")
        raise
    finally:
        db.close()


def check_font_files():
    """检查字体文件是否存在"""
    print("\n正在检查字体文件...")

    manifest_path = Path(__file__).parent / 'font' / 'font_manifest.json'
    if not manifest_path.exists():
        print("  字体清单文件不存在，跳过检查")
        return

    with open(manifest_path, 'r', encoding='utf-8') as f:
        manifest = json.load(f)

    fonts = manifest.get('fonts', [])
    font_dir = Path(__file__).parent / 'font'

    # Windows 系统字体目录
    windows_font_dirs = [
        Path('C:/Windows/Fonts'),
        Path.home() / 'AppData' / 'Local' / 'Microsoft' / 'Windows' / 'Fonts'
    ]

    found_count = 0
    missing_fonts = []

    for font_data in fonts:
        font_file = font_data.get('font_file')
        if not font_file:
            continue

        # 检查字体目录
        font_path = font_dir / font_file
        found = font_path.exists()

        # 检查 Windows 系统字体目录
        if not found:
            for win_dir in windows_font_dirs:
                if (win_dir / font_file).exists():
                    found = True
                    break

        if found:
            found_count += 1
        else:
            missing_fonts.append({
                'name': font_data.get('font_name', font_file),
                'file': font_file,
                'download_url': font_data.get('download_url', '')
            })

    print(f"\n字体文件检查结果: 找到 {found_count} 个, 缺失 {len(missing_fonts)} 个")

    if missing_fonts:
        print("\n缺失的字体文件:")
        for font in missing_fonts:
            print(f"  - {font['name']} ({font['file']})")
            if font['download_url']:
                print(f"    下载地址: {font['download_url']}")
        print("\n提示: 请下载缺失的字体文件并放置到 font/ 目录下")


def main():
    """主函数"""
    print("=" * 50)
    print("封面系统数据初始化")
    print("=" * 50)

    # 1. 创建数据库表
    init_database_tables()

    # 2. 初始化系统模板
    init_system_templates()

    # 3. 初始化字体数据
    init_fonts()

    # 4. 检查字体文件
    check_font_files()

    print("\n" + "=" * 50)
    print("初始化完成!")
    print("=" * 50)


if __name__ == '__main__':
    main()
