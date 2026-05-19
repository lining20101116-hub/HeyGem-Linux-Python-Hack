import requests
import json

def get_sign(token,mttoken):
    """
    获取上传签名
    
    Args:
        token (str): Access token 用于认证
    
    Returns:
        dict: 请求结果
    """
    url = 'https://webapi-action.meitu.com/uploader/sign.json'
    
    headers = {
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Access-Token': token,
        'Connection': 'keep-alive',
        'Content-Type': 'application/json',
        'Origin': 'https://www.kaipai.com',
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
    
    cookies = {
        '__mt_web_client_id__': '1189857564',
        '__mt_uid__': '1649919611',
        '__mt_web_access_token__': mttoken
    }
    
    data = {
        'count': 1,
        'suffix': 'mp4'
    }
    
    try:
        response = requests.post(url, headers=headers, cookies=cookies, json=data)
        response.raise_for_status()
        result = response.json()
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return result
    except requests.exceptions.RequestException as e:
        print(f"获取上传签名请求失败: {e}")
        return None
    except json.JSONDecodeError as e:
        print(f"JSON解析失败: {e}")
        return None

if __name__ == '__main__':
    # 示例用法
    token = '_v2NjI1N2M2N2IjMTc2MjQzMzI4OSMxMDQ4NjI3MyM3MyM3MzU4ODYyMWQxNDgyNzRmZTc5NTIzYzI4NjFmNjMyZWM5I0hVQVdFSV9BWjEjQkpfSFcjNjg5NWYyMGE='
    mttoken='S-9uT7Ph6J4GV_vygvJZuMF0oYtiGDUounozV6JzuRgwx9yekE3sra3v0F0U3B_iq-xgkiY1il9pvf4F7gFoT8kUoC9eOZsND1R8pDPoR7ZvAzM9ZLMcKOe9ZW14tdQxgXoAIiXM8h3JWzPQZda_TVHxZm8GemskM5uQGUJ7LScvx9sbvQp_Vs85xjEwP2P_R6WJ4QoWbFhTMecP9gP7GA%3D%3D'
    get_sign(token,mttoken)


    """
    {
  "meta": {
    "code": 0,
    "msg": "",
    "error": "",
    "request_uri": "/uploader/sign.json",
    "reqid": "cacc5fa7-3401-477c-a2e4-8ca1155ebda4"
  },
  "response": {
    "access_token": "_v2NjI1N2M2N2IjMTc2MjQzMzI4OSMxMDQ4NjI3MyM3MyM3MzU4ODYyMWQxNDgyNzRmZTc5NTIzYzI4NjFmNjMyZWM5I0hVQVdFSV9BWjEjQkpfSFcjNjg5NWYyMGE=",
    "params": {
      "app": "action-common",
      "type": "web_video",
      "count": 1,
      "sig": "10b64058509eb552d4f2f11569ae8a6a",
      "sigTime": 1756451160,
      "sigVersion": "1.2",
      "suffix": "mp4"
    }
  }
}
"""
