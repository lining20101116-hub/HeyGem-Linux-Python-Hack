import json
import requests

def make_request(token, mttoken):
    """
    向美图API发送GET请求获取智能编辑配方列表
    
    Args:
        token (str): Access-Token，用于身份验证的令牌
        mttoken (str): __mt_web_access_token__，美图web访问令牌
    
    Returns:
        requests.Response: 响应对象，包含服务器返回的所有信息
    """
    
    # API接口地址 - 美图智能编辑配方列表接口
    url = "https://webapi-action.meitu.com/vg/smart_edit/recipe_list.json"
    
    # 请求头配置
    headers = {
        'Accept': 'application/json, text/plain, */*',  # 接受的响应类型
        'Accept-Language': 'zh-CN,zh;q=0.9',           # 语言偏好，中文优先
        'Access-Token': token,                         # 身份验证令牌（主要参数）
        'Cache-Control': 'no-cache',                   # 禁用缓存
        'Connection': 'keep-alive',                    # 保持连接
        'Origin': 'https://www.kaipai.com',            # 请求来源
        'Pragma': 'no-cache',                          # 兼容旧版HTTP的缓存控制
        'Referer': 'https://www.kaipai.com/',          # 引用页面
        'Sec-Fetch-Dest': 'empty',                     # 请求目标为空
        'Sec-Fetch-Mode': 'cors',                      # 跨域请求模式
        'Sec-Fetch-Site': 'cross-site',                # 跨站请求
        'Sec-Fetch-Storage-Access': 'active',          # 存储访问权限
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36',  # 浏览器标识
        'sec-ch-ua': '"Not;A=Brand";v="99", "Google Chrome";v="139", "Chromium";v="139"',  # 客户端提示
        'sec-ch-ua-mobile': '?0',                      # 非移动设备
        'sec-ch-ua-platform': '"macOS"'                # 操作系统平台
    }
    
    # Cookie配置 - 包含用户会话信息
    cookies = {
        '__mt_web_client_id__': '1189857564',          # 客户端ID（固定值）
        '__mt_web_login__': '1756449240',              # 登录标识（固定值）
        '__mt_uid__': '1649919611',                    # 用户ID（固定值）
        '__mt_web_access_token__': mttoken             # 美图web访问令牌（主要参数）
    }
    
    try:
        # 发送GET请求
        response = requests.get(
            url=url,
            headers=headers,
            cookies=cookies,
            timeout=30  # 设置超时时间为30秒
        )
        
        # 记录请求信息（调试用）
        print(f"请求URL: {url}")
        print(f"状态码: {response.status_code}")
        print(f"响应大小: {len(response.content)} bytes")
        
        return response
        
    except requests.exceptions.RequestException as e:
        # 处理请求异常
        print(f"请求发生异常: {e}")
        raise


def process_response(response):
    """
    处理API响应
    
    Args:
        response (requests.Response): 响应对象
    
    Returns:
        dict or str: 解析后的JSON数据或原始文本
    """
    # 检查响应状态码
    if response.status_code == 200:
        try:
            # 尝试解析JSON响应
            data = response.json()
            
            print(f"成功获取JSON响应数据:{json.dumps(data, indent=2, ensure_ascii=False)}")
            return data
        except ValueError:
            # 如果不是JSON格式，返回原始文本
            print("响应不是JSON格式，返回原始文本")
            return response.text
    else:
        # 请求失败
        print(f"请求失败，状态码: {response.status_code}")
        print(f"响应内容: {response.text}")
        return None


# 使用示例
if __name__ == "__main__":
    """
    主函数 - 演示如何使用该函数
    """
    
    # 示例token和mttoken - 实际使用时需要替换为有效的值
    token = '_v2NjI1N2M2N2IjMTc2NDIyNTIzOSMxMDQ4NjI3MyMyMyMyM2I3YjkzNDdjNTQ5YjRiOGFiOWViNTgwMDY1ZTcwMWVjI0hVQVdFSV9DTE9VRCNCSl9IVyM2OGIxNDlkNw=='
    mttoken = 'S-9uT7Ph6J4GV_vygvJZuMF0oYtiGDUounozV6JzuRgwx9yekE3sra3v0F0U3B_iq-xgkiY1il9pvf4F7gFoT8kUoC9eOZsND1R8pDPoR7ZvAzM9ZLMcKOe9ZW14tdQxgXoAIiXM8h3JWzPQZda_TVHxZm8GemskM5uQGUJ7LScvx9sbvQp_Vs85xjEwP2P_R6WJ4QoWbFhTMecP9gP7GA%3D%3D'
    
    print("开始发送请求到美图API...")
    
    try:
        # 发送请求
        response = make_request(token, mttoken)
        
        # 处理响应
        result = process_response(response)
        
        # 输出结果摘要
        if result is not None:
            if isinstance(result, dict):
                print(f"获取到字典数据，键数量: {len(result)}")
                # 可以进一步处理数据，比如打印关键信息
                if 'data' in result:
                    print(f"数据条数: {len(result.get('data', []))}")
            else:
                print(f"获取到文本响应，长度: {len(result)}")
                
    except Exception as e:
        print(f"程序执行出错: {e}")


# 额外的工具函数（可选）
def check_token_validity(token):
    """
    简单的token有效性检查（基础格式检查）
    
    Args:
        token (str): 要检查的token
    
    Returns:
        bool: 是否看起来像有效的token格式
    """
    if token and len(token) > 20:  # 简单长度检查
        return True
    return False


def save_response_to_file(response, filename="response.json"):
    """
    将响应保存到文件
    
    Args:
        response (requests.Response): 响应对象
        filename (str): 文件名
    """
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            if response.headers.get('content-type', '').startswith('application/json'):
                import json
                json.dump(response.json(), f, ensure_ascii=False, indent=2)
            else:
                f.write(response.text)
        print(f"响应已保存到文件: {filename}")
    except Exception as e:
        print(f"保存文件失败: {e}")