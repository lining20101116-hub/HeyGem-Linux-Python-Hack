import requests
import json

def query_export_result(task_id: str, access_token: str, mt_token: str):
    """
    查询导出结果
    
    Args:
        task_id: 导出任务ID
        access_token: Access-Token
        mt_token: __mt_web_access_token__
        
    Returns:
        dict: 导出结果
    """
    url = "https://webapi-action.meitu.com/vm/editor/record_list.json"
    
    headers = {
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Access-Token': access_token,
        'Cache-Control': 'no-cache',
        'Connection': 'keep-alive',
        'Origin': 'https://www.kaipai.com',
        'Pragma': 'no-cache',
        'Referer': 'https://www.kaipai.com/',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'cross-site',
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36',
        'sec-ch-ua': '"Not;A=Brand";v="99", "Google Chrome";v="139", "Chromium";v="139"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"macOS"'
    }
    
    cookies = {
        '__mt_web_client_id__': '1189857564',
        '__mt_uid__': '1649919611',
        '__mt_web_access_token__': mt_token
    }
    
    payload = {
        "record_ids": [int(task_id)] if str(task_id).isdigit() else [],
        "page_size": 99
    }

    try:
        response = requests.post(url, headers=headers, cookies=cookies, json=payload, timeout=30)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"查询导出结果失败: {e}")
        return None


if __name__ == "__main__":
    # 测试示例
    task_id = "test_task_id"
    access_token = "_v2NjI1N2M2N2IjMTc2NDIyNTIzOSMxMDQ4NjI3MyMyMyMyM2I3YjkzNDdjNTQ5YjRiOGFiOWViNTgwMDY1ZTcwMWVjI0hVQVdFSV9DTE9VRCNCSl9IVyM2OGIxNDlkNw=="
    mt_token = "S-9uT7Ph6J4GV_vygvJZuMF0oYtiGDUounozV6JzuRgwx9yekE3sra3v0F0U3B_iq-xgkiY1il9pvf4F7gFoT8kUoC9eOZsND1R8pDPoR7ZvAzM9ZLMcKOe9ZW14tdQxgXoAIiXM8h3JWzPQZda_TVHxZm8GemskM5uQGUJ7LScvx9sbvQp_Vs85xjEwP2P_R6WJ4QoWbFhTMecP9gP7GA%3D%3D"
    
    result = query_export_result(task_id, access_token, mt_token)
    if result:
        print(json.dumps(result, indent=2, ensure_ascii=False))
