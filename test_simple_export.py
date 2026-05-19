#!/usr/bin/env python3
"""
简单的开拍导出测试
"""

import requests
import json
import logging

# 配置日志
logging.basicConfig(level=logging.INFO, format='[%(asctime)s] [%(filename)s[line:%(lineno)d]] [%(levelname)s] [%(message)s]')
logger = logging.getLogger(__name__)

def test_simple_export():
    """测试最简单的导出请求"""
    
    # 使用最简单的formula结构，但必须包含medias
    simple_formula = {
        "version": 209,
        "minimum_supported_version": 0,
        "platform": "",
        "app_version": "",
        "canvas_ratio": 0,
        "canvas_size_width": 1080,
        "canvas_size_height": 1920,
        "canvas_apply_all": False,
        "filter_apply_all": False,
        "transition_apply_all": False,
        "color_apply_all": False,
        "opening_animation_apply_all": False,
        "ending_animation_apply_all": False,
        "group_animation_apply_all": False,
        "topic_material_id": 0,
        "arkernel_bundle_path": "",
        "timeline_duration": 0,
        "timeline_mode": 0,
        "transition_start_percent": 0,
        "medias": [{
            "duration": 3864,
            "in_Xduration": 0,
            "out_Xduration": 0,
            "file_start_time": 0,
            "resource_type": 2,
            "origin_volume": 0,
            "locked": False,
            "resource_url": "https://action-web.meitudata.com/web_editor/68fa197a779182817YpvvY2hJm6698.mp4",
            "frame_rate": -1,
            "auto_fill": False,
            "material_library_id": 1846773914017875,
            "alpha": 1,
            "edit": {
                "background_color": "#00000000",
                "background_blur": False,
                "center_x": 0.5,
                "center_y": 0.5,
                "fill_mode": 0,
                "width": 1080,
                "height": 1920,
                "rotate": 0,
                "scale_slider_value": 0,
                "deformation": True,
                "flip": 0,
                "visible": True
            },
            "speed": {
                "change_speed_mode": 1,
                "value": 1,
                "curve_speed_timings": [],
                "curve_speed_values": [],
                "voice_mode": 0
            }
        }],
        "bubbles": [],
        "musics": []
    }
    
    # 使用最新的record_id
    record_id = 1846773914017875
    
    url = "https://webapi-action.meitu.com/vm/editor/export.json"
    
    headers = {
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Access-Token': '_v2NDdmODk5MDEjMTc2NTE3NjA5NSMyNTYjODQjODQ0Y2Y4ZmM1YjA2ZjQ0OGE0OWY2NDdiMTczYjgwNTJjNyNIVUFXRUlfQVoxI0JKX0hXIzY4YmZjYzFm',
        'Content-Type': 'application/json',
        'Origin': 'https://www.kaipai.com',
        'Referer': 'https://www.kaipai.com/',
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
    }
    
    cookies = {
        '__mt_web_client_id__': '1189857564',
        '__mt_uid__': '1649919611',
        '__mt_web_access_token__': 'vmkiHI0MmBwZ5dqnUbW1gqiCibewvJR9bqXCYkk4yciDbGlFN7O07iGWIydVDZNMMxaxNWNFNu75m1R_kLu7rZ8O99VPoRQSS82xTLoQs13xSPI6YQ0VdkB7gR79mFZT4T9Qj2w6ELfTstExTGdsF4vmw07HJexiN5HQ2DqQVABQQg_ZE7hnn-6lvhJBMmLj'
    }
    
    payload = {
        "record_id": record_id,
        "formula": json.dumps(simple_formula, separators=(',', ':')),
        "export_ratio_type": 2,
        "canvas_size_height": 1920,
        "canvas_size_width": 1080,
        "resources": {
            "fonts": [],
            "medias": [{"id": "1846773914017875", "url": "https://action-web.meitudata.com/web_editor/68fa197a779182817YpvvY2hJm6698.mp4"}],
            "materials": [],
            "customs": []
        },
        "duration": 3864
    }
    
    logger.info(f"测试最简单的导出请求")
    logger.info(f"record_id: {record_id}")
    logger.info(f"formula: {json.dumps(simple_formula, indent=2)}")
    
    response = requests.post(url, headers=headers, cookies=cookies, json=payload)
    
    logger.info(f"响应状态码: {response.status_code}")
    logger.info(f"响应内容: {json.dumps(response.json(), indent=2, ensure_ascii=False)}")
    
    if response.status_code == 200:
        result = response.json()
        if result.get('meta', {}).get('code') == 0:
            logger.info("✓ 简单导出成功！")
            return True
        else:
            logger.error(f"✗ 简单导出失败: {result.get('meta', {}).get('msg', '未知错误')}")
            return False
    else:
        logger.error(f"✗ 请求失败，状态码: {response.status_code}")
        return False

if __name__ == "__main__":
    test_simple_export()
