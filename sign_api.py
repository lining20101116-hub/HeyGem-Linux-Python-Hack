import requests
import json

def get_sign(token):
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
        '__mt_web_access_token__': 'r1x6hf2VrYDoN4TsxtnlOZAYKHTVln5GcV2v-obSQNr49vSFEv21GmC4J7Kq078p8mWJfXVYM8fw3QdP7-lpQUgi0rEJ8MYr9VZatxTDk0ZcaBPuDAlrU55WWjVhK4DP8jcSj1GYjihguRUlW_hfJgTnyg_lMExwXzmHNdtIDZEWOTOC0ZQTnlQFU00zL8zw'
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
        print(f"请求失败: {e}")
        return None
    except json.JSONDecodeError as e:
        print(f"JSON解析失败: {e}")
        return None

if __name__ == '__main__':
    # 示例用法
    token = '_v2NjI1N2M2N2IjMTc2MjQzMzI4OSMxMDQ4NjI3MyM3MyM3MzU4ODYyMWQxNDgyNzRmZTc5NTIzYzI4NjFmNjMyZWM5I0hVQVdFSV9BWjEjQkpfSFcjNjg5NWYyMGE='
    get_sign(token)