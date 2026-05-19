import requests

def check_subscribe_permission(token, mttoken):
    """
    检查美图订阅权限信息
    
    Args:
        token (str): Access-Token，用于身份验证的令牌
        mttoken (str): __mt_web_access_token__，美图web访问令牌
    
    Returns:
        requests.Response: 响应对象，包含订阅权限信息
    """
    
    # API接口地址 - 美图订阅权限检查接口
    url = "https://webapi-action.meitu.com/subscribe/permission.json"
    
    # 请求头配置
    headers = {
        'Accept': 'application/json, text/plain, */*',          # 接受JSON、文本等响应格式
        'Accept-Language': 'zh-CN,zh;q=0.9',                   # 语言偏好，中文优先
        'Access-Token': token,                                 # 身份验证令牌（主要参数）
        'Cache-Control': 'no-cache',                           # 禁用缓存，确保获取最新数据
        'Connection': 'keep-alive',                            # 保持连接，提高请求效率
        'Origin': 'https://www.kaipai.com',                    # 请求来源域名
        'Pragma': 'no-cache',                                  # 兼容旧版HTTP的缓存控制
        'Referer': 'https://www.kaipai.com/',                  # 引用页面地址
        'Sec-Fetch-Dest': 'empty',                             # 请求目标为空
        'Sec-Fetch-Mode': 'cors',                              # 跨域请求模式
        'Sec-Fetch-Site': 'cross-site',                        # 跨站请求标识
        'Sec-Fetch-Storage-Access': 'active',                  # 存储访问权限激活
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36',  # 浏览器用户代理
        'sec-ch-ua': '"Not;A=Brand";v="99", "Google Chrome";v="139", "Chromium";v="139"',  # 客户端提示信息
        'sec-ch-ua-mobile': '?0',                              # 标识为非移动设备
        'sec-ch-ua-platform': '"macOS"'                        # 操作系统平台标识
    }
    
    # Cookie配置 - 包含用户会话和身份验证信息
    cookies = {
        '__mt_web_client_id__': '1189857564',                  # 客户端唯一标识（固定值）
        '__mt_web_login__': '1756449240',                      # 登录状态标识（固定值）
        '__mt_uid__': '1649919611',                            # 用户ID标识（固定值）
        '__mt_web_access_token__': mttoken                     # 美图web访问令牌（主要参数）
    }
    
    try:
        # 发送GET请求到订阅权限接口
        print("正在发送订阅权限检查请求...")
        response = requests.get(
            url=url,
            headers=headers,
            cookies=cookies,
            timeout=30  # 设置30秒超时，避免长时间等待
        )
        
        # 记录请求日志信息
        print(f"✅ 请求完成 - URL: {url}")
        print(f"📊 状态码: {response.status_code}")
        print(f"📦 响应大小: {len(response.content)} bytes")
        print(f"⏰ 响应时间: {response.elapsed.total_seconds():.2f}秒")
        
        return response
        
    except requests.exceptions.Timeout:
        # 处理超时异常
        print("❌ 请求超时：服务器在30秒内未响应")
        raise Exception("请求超时，请检查网络连接或稍后重试")
        
    except requests.exceptions.ConnectionError:
        # 处理连接错误
        print("❌ 连接错误：无法连接到服务器")
        raise Exception("网络连接失败，请检查网络设置")
        
    except requests.exceptions.RequestException as e:
        # 处理其他请求异常
        print(f"❌ 请求发生异常: {e}")
        raise Exception(f"请求失败: {str(e)}")


def parse_subscription_data(response):
    """
    解析订阅权限响应数据
    
    Args:
        response (requests.Response): 响应对象
    
    Returns:
        dict: 解析后的订阅权限信息，包含详细状态
    """
    # 检查HTTP状态码
    if response.status_code != 200:
        print(f"⚠️  请求失败，HTTP状态码: {response.status_code}")
        return {
            'success': False,
            'status_code': response.status_code,
            'error': f'HTTP错误: {response.status_code}'
        }
    
    try:
        # 尝试解析JSON响应数据
        data = response.json()
        print("✅ 成功解析JSON响应数据")
        
        # 构建返回结果
        result = {
            'success': True,
            'status_code': response.status_code,
            'data': data,
            'raw_response': response.text  # 保留原始响应文本
        }
        
        # 提取常见的订阅权限信息
        if isinstance(data, dict):
            # 检查是否存在订阅状态字段
            if 'subscribe_status' in data:
                result['subscribe_status'] = data['subscribe_status']
                print(f"📋 订阅状态: {data['subscribe_status']}")
            
            # 检查是否存在权限信息
            if 'permissions' in data:
                result['permissions'] = data['permissions']
                print(f"🔑 权限数量: {len(data['permissions'])}")
            
            # 检查是否存在有效期信息
            if 'expire_time' in data:
                result['expire_time'] = data['expire_time']
                print(f"⏳ 过期时间: {data['expire_time']}")
        
        return result
        
    except ValueError as e:
        # 处理JSON解析错误
        print(f"❌ JSON解析失败: {e}")
        print(f"📝 原始响应: {response.text[:200]}...")  # 只显示前200字符
        
        return {
            'success': False,
            'status_code': response.status_code,
            'error': f'JSON解析错误: {str(e)}',
            'raw_response': response.text
        }


def print_subscription_summary(subscription_data):
    """
    打印订阅权限信息摘要
    
    Args:
        subscription_data (dict): 解析后的订阅数据
    """
    if not subscription_data['success']:
        print("❌ 无法获取订阅信息")
        return
    
    data = subscription_data.get('data', {})
    
    print("\n" + "="*50)
    print("📋 美图订阅权限信息摘要")
    print("="*50)
    
    # 基本订阅状态
    status = data.get('subscribe_status', 'unknown')
    status_emoji = "✅" if status == 'active' else "❌" if status == 'inactive' else "❓"
    print(f"{status_emoji} 订阅状态: {status}")
    
    # 有效期信息
    expire_time = data.get('expire_time')
    if expire_time:
        print(f"⏰ 过期时间: {expire_time}")
    
    # 权限列表
    permissions = data.get('permissions', [])
    if permissions:
        print(f"🔑 可用权限 ({len(permissions)}个):")
        for perm in permissions[:5]:  # 只显示前5个权限
            print(f"   • {perm}")
        if len(permissions) > 5:
            print(f"   ... 还有{len(permissions)-5}个权限")
    
    print("="*50)


# 使用示例
if __name__ == "__main__":
    """
    主函数 - 演示如何检查订阅权限
    """
    
    # 示例token和mttoken - 实际使用时需要替换为有效的值
    token = '_v2NjI1N2M2N2IjMTc2NDIyNTIzOSMxMDQ4NjI3MyMyMyMyM2I3YjkzNDdjNTQ5YjRiOGFiOWViNTgwMDY1ZTcwMWVjI0hVQVdFSV9DTE9VRCNCSl9IVyM2OGIxNDlkNw=='
    mttoken = 'S-9uT7Ph6J4GV_vygvJZuMF0oYtiGDUounozV6JzuRgwx9yekE3sra3v0F0U3B_iq-xgkiY1il9pvf4F7gFoT8kUoC9eOZsND1R8pDPoR7ZvAzM9ZLMcKOe9ZW14tdQxgXoAIiXM8h3JWzPQZda_TVHxZm8GemskM5uQGUJ7LScvx9sbvQp_Vs85xjEwP2P_R6WJ4QoWbFhTMecP9gP7GA%3D%3D'
    
    print("🚀 开始检查美图订阅权限...")
    
    try:
        # 1. 发送请求获取订阅权限信息
        response = check_subscribe_permission(token, mttoken)
        
        # 2. 解析响应数据
        subscription_data = parse_subscription_data(response)
        
        # 3. 打印信息摘要
        print_subscription_summary(subscription_data)
        
        # 4. 可选：保存完整响应到文件（用于调试）
        if subscription_data['success']:
            with open('subscription_response.json', 'w', encoding='utf-8') as f:
                import json
                json.dump(subscription_data['data'], f, ensure_ascii=False, indent=2)
            print("💾 响应数据已保存到 subscription_response.json")
            
    except Exception as e:
        print(f"💥 程序执行出错: {e}")
        # 这里可以添加重试逻辑或错误处理


# 工具函数：验证token格式
def validate_tokens(token, mttoken):
    """
    简单的token格式验证
    
    Args:
        token (str): Access-Token
        mttoken (str): Web访问令牌
    
    Returns:
        bool: 是否通过基本格式验证
    """
    if not token or len(token) < 10:
        print("❌ Access-Token格式无效")
        return False
    
    if not mttoken or len(mttoken) < 10:
        print("❌ MT Web Token格式无效")
        return False
    
    print("✅ Token格式验证通过")
    return True