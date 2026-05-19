import requests
import time
import json

def query_editor_status(record_id: str, token: str, mt_token: str):
    """
    查询编辑器状态
    
    Args:
        record_id: 记录ID
        token: Access-Token
        mt_token: __mt_web_access_token__ cookie值
    """
    
    api_url = f"https://webapi-action.meitu.com/vm/editor/query.json?record_id={record_id}"
    
    # 构建请求头
    headers = {
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Access-Token': token,
        'Cache-Control': 'no-cache',
        'Connection': 'keep-alive',
        'Origin': 'https://www.kaipai.com',
        'Pragma': 'no-cache',
        'Referer': 'https://www.kaipai.com/',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'cross-site',
        'Sec-Fetch-Storage-Access': 'active',
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36',
        'sec-ch-ua': '"Not;A=Brand";v="99", "Google Chrome";v="139", "Chromium";v="139"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"macOS"'
    }
    
    # 构建cookies
    cookies = {
        '__mt_web_client_id__': '1189857564',
        '__mt_web_login__': '1756449240',
        '__mt_uid__': '1649919611',
        '__mt_web_access_token__': mt_token
    }
    
    # 发送GET请求
    response = requests.get(
        api_url,
        headers=headers,
        cookies=cookies,
        timeout=30
    )
    
    return response

def poll_editor_status(record_id: str, token: str, mt_token: str, max_attempts: int = 60, interval: int = 5):
    """
    轮询查询编辑器状态，直到任务完成或达到最大尝试次数
    
    Args:
        record_id: 记录ID
        token: Access-Token
        mt_token: __mt_web_access_token__ cookie值
        max_attempts: 最大查询次数
        interval: 查询间隔（秒）
    
    Returns:
        dict: 最终的响应数据，包含处理结果
    """
    
    for attempt in range(max_attempts):
        try:
            response = query_editor_status(record_id, token, mt_token)
            
            if response.status_code == 200:
                result = response.json()
                
                # 检查meta状态
                if result.get('meta', {}).get('code') != 0:
                    print(f"第 {attempt + 1} 次查询 - API错误: {result.get('meta', {}).get('error')}")
                    continue
                
                response_data = result.get('response', {})
                
                # 获取关键状态信息
                init_status = response_data.get('init_status', 0)
                export_status = response_data.get('export_status', 0)
                source = response_data.get('source', '')
                err_msg = response_data.get('err_msg', '')
                
                print(f"第 {attempt + 1} 次查询 - init_status: {init_status}, export_status: {export_status}")
                
                # 检查错误信息
                if err_msg:
                    print(f"错误信息: {err_msg}")
                    return result
                
                # 判断任务是否完成
                # 根据响应体，成功时会有 source 字段包含视频URL
                if source and init_status == 2:
                    print("任务处理完成！")
                    return result
                
                # 检查是否失败
                if init_status == 3:  # 假设3表示失败状态，根据实际API调整
                    print("任务处理失败")
                    return result
                    
            else:
                print(f"第 {attempt + 1} 次查询失败，状态码: {response.status_code}")
                print(f"响应文本: {response.text[:200]}...")
                
        except Exception as e:
            print(f"第 {attempt + 1} 次查询异常: {e}")
        
        # 等待下次查询
        if attempt < max_attempts - 1:
            print(f"等待 {interval} 秒后再次查询...")
            time.sleep(interval)
    
    print(f"达到最大查询次数 {max_attempts}，任务可能仍在处理中或超时")
    return None

def extract_result_info(result):
    """
    从响应结果中提取关键信息
    
    Args:
        result: 查询响应结果
        
    Returns:
        dict: 提取的关键信息
    """
    if not result or 'response' not in result:
        return {}
    
    response_data = result['response']
    
    info = {
        'record_id': response_data.get('record_id'),
        'file_name': response_data.get('file_name'),
        'status': 'unknown',
        'source_url': response_data.get('source'),
        'preview_thumb': response_data.get('preview_thumb'),
        'duration': response_data.get('duration'),
        'error_message': response_data.get('err_msg'),
        'init_status': response_data.get('init_status'),
        'export_status': response_data.get('export_status')
    }
    
    # 判断状态
    if info['source_url']:
        info['status'] = 'completed'
    elif info['error_message']:
        info['status'] = 'failed'
    else:
        info['status'] = 'processing'
    
    # 提取媒体信息
    media_info = response_data.get('media_info', {})
    if media_info:
        info.update({
            'width': media_info.get('width'),
            'height': media_info.get('height'),
            'file_size': media_info.get('file_size'),
            'frame_rate': media_info.get('frame_rate'),
            'has_audio': media_info.get('has_audio')
        })
    
    # 提取音频识别结果
    audio_data = response_data.get('audio_recognizer_data', {})
    if audio_data:
        info['audio_url'] = audio_data.get('audio_url')
        recognizer_result = audio_data.get('recognizer_result', {})
        if recognizer_result:
            info['recognized_text'] = recognizer_result.get('text')
    
    # 提取转码数据
    transcode_data = response_data.get('transcode_data', {})
    if transcode_data:
        info['transcoded_url'] = transcode_data.get('video_url')
    
    return info

# 使用示例
if __name__ == "__main__":
    # 参数示例
    record_id = "1841781117694270"
    token = "_v2NjI1N2M2N2IjMTc2NDIyNTIzOSMxMDQ4NjI3MyMyMyMyM2I3YjkzNDdjNTQ5YjRiOGFiOWViNTgwMDY1ZTcwMWVjI0hVQVdFSV9DTE9VRCNCSl9IVyM2OGIxNDlkNw=="
    mt_token = "S-9uT7Ph6J4GV_vygvJZuMF0oYtiGDUounozV6JzuRgwx9yekE3sra3v0F0U3B_iq-xgkiY1il9pvf4F7gFoT8kUoC9eOZsND1R8pDPoR7ZvAzM9ZLMcKOe9ZW14tdQxgXoAIiXM8h3JWzPQZda_TVHxZm8GemskM5uQGUJ7LScvx9sbvQp_Vs85xjEwP2P_R6WJ4QoWbFhTMecP9gP7GA%3D%3D"
    
    try:
        print("=== 开始轮询查询编辑器状态 ===")
        
        # 轮询查询
        result = poll_editor_status(
            record_id=record_id,
            token=token,
            mt_token=mt_token,
            max_attempts=60,  # 最大尝试60次
            interval=5        # 每5秒查询一次
        )
        
        if result:
            print("\n=== 查询结果 ===")
            
            # 提取关键信息
            info = extract_result_info(result)
            
            print(f"任务状态: {info['status']}")
            print(f"记录ID: {info['record_id']}")
            print(f"文件名: {info['file_name']}")
            
            if info['status'] == 'completed':
                print(f"✅ 处理完成！")
                print(f"源文件URL: {info['source_url']}")
                print(f"预览图: {info['preview_thumb']}")
                print(f"视频时长: {info['duration']}秒")
                print(f"视频尺寸: {info['width']}x{info['height']}")
                print(f"文件大小: {info['file_size']}字节")
                
                if info.get('recognized_text'):
                    print(f"\n语音识别文本: {info['recognized_text'][:100]}...")
                    
            elif info['status'] == 'failed':
                print(f"❌ 处理失败: {info['error_message']}")
                
            else:
                print(f"⏳ 处理中... init_status: {info['init_status']}, export_status: {info['export_status']}")
                
            # 保存完整响应结果到文件（可选）
            with open(f'editor_result_{record_id}.json', 'w', encoding='utf-8') as f:
                json.dump(result, f, indent=2, ensure_ascii=False)
            print(f"\n完整响应已保存到: editor_result_{record_id}.json")
            
        else:
            print("轮询查询未获得有效结果")
            
    except Exception as e:
        print(f"查询失败: {e}")