import requests
import json

def send_meitu_request(recipe_id, text, word_list, video_width, video_height, 
                      source_video_width, source_video_height, video_duration, 
                      switch_info, access_token, cookies_dict, from_source="web_editor"):
    """
    发送请求到美图智能编辑配方接口
    
    Args:
        recipe_id: 配方ID
        text: 文本列表
        word_list: 词语列表
        video_width: 视频宽度
        video_height: 视频高度
        source_video_width: 源视频宽度
        source_video_height: 源视频高度
        video_duration: 视频时长
        switch_info: 开关信息
        access_token: Access-Token头值
        cookies_dict: cookies字典
        from_source: 来源，默认为"web_editor"
    
    Returns:
        response: 请求响应对象
    """
    
    url = "https://webapi-action.meitu.com/vg/smart_edit_recipe/formula.json"
    
    # 构建请求体
    payload = {
        "recipe_id": recipe_id,
        "from": from_source,
        "text": text,
        "word_list": word_list,
        "video_width": video_width,
        "video_height": video_height,
        "source_video_width": source_video_width,
        "source_video_height": source_video_height,
        "video_duration": video_duration,
        "switch_info": switch_info
    }
    
    # 设置请求头
    headers = {
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Access-Token': access_token,
        'Cache-Control': 'no-cache',
        'Connection': 'keep-alive',
        'Content-Type': 'application/json',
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
    
    # 发送POST请求，包含cookies
    response = requests.post(url, headers=headers, json=payload, cookies=cookies_dict)
    
    return response

# 使用示例
if __name__ == "__main__":
    # 示例数据
    access_token = "_v2NjI1N2M2N2IjMTc2NDIyNTIzOSMxMDQ4NjI3MyMyMyMyM2I3YjkzNDdjNTQ5YjRiOGFiOWViNTgwMDY1ZTcwMWVjI0hVQVdFSV9DTE9VRCNCSl9IVyM2OGIxNDlkNw=="
    
    # cookies字典
    cookies_dict = {
        '__mt_web_client_id__': '1189857564',
        '__mt_web_login__': '1756449240',
        '__mt_uid__': '1649919611',
        '__mt_web_access_token__': 'S-9uT7Ph6J4GV_vygvJZuMF0oYtiGDUounozV6JzuRgwx9yekE3sra3v0F0U3B_iq-xgkiY1il9pvf4F7gFoT8kUoC9eOZsND1R8pDPoR7ZvAzM9ZLMcKOe9ZW14tdQxgXoAIiXM8h3JWzPQZda_TVHxZm8GemskM5uQGUJ7LScvx9sbvQp_Vs85xjEwP2P_R6WJ4QoWbFhTMecP9gP7GA%3D%3D'
    }
    
    # 请求体数据（简化示例）
    recipe_data = {
        "recipe_id": 1740048719723189,
        "text": [{"start":240,"end":1600,"text":"咱这AI直播系统","type":0}],
        "word_list":[{"word":"咱这AI直播系统","start_time":240,"end_time":1600,"index":0,"w_list":[{"word":"咱","start_time":240,"end_time":440,"speaker":""},{"word":"这","start_time":440,"end_time":560,"speaker":""},{"word":"A","start_time":560,"end_time":720,"speaker":""},{"word":"I","start_time":720,"end_time":880,"speaker":""},{"word":"直","start_time":920,"end_time":1080,"speaker":""},{"word":"播","start_time":1080,"end_time":1240,"speaker":""},{"word":"系","start_time":1240,"end_time":1400,"speaker":""},{"word":"统","start_time":1400,"end_time":1600,"speaker":""}],"speaker":""}],"video_width": 1080,
        "video_height": 2334,
        "source_video_width": 592,
        "source_video_height": 1280,
        "video_duration": 103638,
        "switch_info": {"title":1,"music":1,"sound":1}
    }
    
    # 发送请求
    try:
        response = send_meitu_request(
            recipe_id=recipe_data["recipe_id"],
            text=recipe_data["text"],
            word_list=recipe_data["word_list"],
            video_width=recipe_data["video_width"],
            video_height=recipe_data["video_height"],
            source_video_width=recipe_data["source_video_width"],
            source_video_height=recipe_data["source_video_height"],
            video_duration=recipe_data["video_duration"],
            switch_info=recipe_data["switch_info"],
            access_token=access_token,
            cookies_dict=cookies_dict
        )
        
        # 输出响应结果
        print(f"状态码: {response.status_code}")
        print(f"响应内容: {response.text}")
        
        # 如果响应是JSON，可以解析
        if response.headers.get('Content-Type', '').startswith('application/json'):
            try:
                result = response.json()
                print("解析后的JSON响应:")
                print(json.dumps(result, indent=2, ensure_ascii=False))
            except json.JSONDecodeError:
                print("响应不是有效的JSON格式")
                
    except requests.exceptions.RequestException as e:
        print(f"网络请求错误: {e}")
    except Exception as e:
        print(f"其他错误: {e}")