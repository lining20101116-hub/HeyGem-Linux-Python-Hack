# 页面访问未登录自动重定向功能

## 概述

当用户未登录时访问需要认证的**页面URL**（如 `/user/grouped_tasks`），系统将自动重定向到登录页面，而不是返回JSON格式的错误消息。

## 问题背景

**问题**: 访问 `http://localhost:8880/user/grouped_tasks` 时返回：
```json
{"detail":"未登录或登录已过期"}
```

**期望**: 直接重定向到登录页面，而不是显示JSON错误。

## 解决方案

### 1. 创建页面专用认证函数

在 `auth.py` 中新增：

- **`PageRedirectException`**: 自定义异常类，用于触发重定向
- **`require_login_page()`**: 页面路由专用的登录认证，未登录时抛出重定向异常
- **`require_admin_page()`**: 页面路由专用的管理员认证，未登录时抛出重定向异常

```python
class PageRedirectException(Exception):
    """页面重定向异常"""
    def __init__(self, url: str):
        self.url = url
        super().__init__(f"Redirect to {url}")

async def require_login_page(...) -> User:
    """页面路由专用：要求用户登录，未登录时重定向到登录页"""
    # 检查认证状态
    if not user:
        current_path = str(request.url.path)
        raise PageRedirectException(f"/login?redirect={current_path}")
    return user

async def require_admin_page(...) -> User:
    """页面路由专用：要求管理员登录"""
    # 检查认证和管理员权限
    if not user:
        current_path = str(request.url.path)
        raise PageRedirectException(f"/admin/login?redirect={current_path}")
    if not user.is_admin():
        raise PageRedirectException(f"/admin/login?redirect={current_path}")
    return user
```

### 2. 注册全局异常处理器

在 `main.py` 和 `management_api.py` 中添加：

```python
from auth import PageRedirectException
from fastapi.responses import RedirectResponse

@app.exception_handler(PageRedirectException)
async def page_redirect_exception_handler(request, exc: PageRedirectException):
    """处理页面重定向异常"""
    return RedirectResponse(url=exc.url, status_code=302)
```

### 3. 更新所有页面路由

将所有页面路由的认证依赖从：
- `Depends(require_login)` → `Depends(require_login_page)`
- `Depends(require_admin)` → `Depends(require_admin_page)`

**影响的文件**:
- `api/web_routes.py`: 所有用户和管理员页面路由
- `management_api.py`: 所有页面路由（如果使用该文件启动）

**示例**:
```python
# 修改前
@router.get("/user/grouped_tasks")
async def user_grouped_tasks_page(
    request: Request, 
    current_user: User = Depends(require_login),  # ← API风格认证
    db: Session = Depends(get_db_with_pool)
):
    ...

# 修改后
@router.get("/user/grouped_tasks")
async def user_grouped_tasks_page(
    request: Request, 
    current_user: User = Depends(require_login_page),  # ← 页面风格认证
    db: Session = Depends(get_db_with_pool)
):
    ...
```

## 技术细节

### API vs 页面认证的区别

| 特性 | API认证 (`require_login`) | 页面认证 (`require_login_page`) |
|------|---------------------------|----------------------------------|
| 失败响应 | JSON错误 (`{"detail":"未登录"}`) | HTTP 302 重定向到登录页 |
| 状态码 | 401 Unauthorized | 302 Found (重定向) |
| 适用场景 | AJAX/API调用 | 浏览器直接访问页面 |
| 错误处理 | 前端Axios拦截器处理 | 浏览器自动跟随重定向 |

### 重定向流程

```
用户访问 /user/grouped_tasks (未登录)
    ↓
require_login_page() 检测到未登录
    ↓
抛出 PageRedirectException("/login?redirect=/user/grouped_tasks")
    ↓
全局异常处理器捕获异常
    ↓
返回 RedirectResponse(url="/login?redirect=...", status_code=302)
    ↓
浏览器自动跳转到 /login?redirect=/user/grouped_tasks
    ↓
用户登录成功后，login.html 中的JS读取redirect参数
    ↓
跳转回原始页面 /user/grouped_tasks
```

## 配合功能

此功能与之前实现的前端Axios拦截器（在 `base.html` 中）互补：

- **页面重定向**: 处理直接访问页面URL的场景（浏览器地址栏输入、书签、外部链接）
- **Axios拦截器**: 处理页面内AJAX请求失败的场景（单页应用内的API调用）

两者结合，实现了全方位的登录过期处理。

## 测试方法

1. **清除浏览器Cookie**（模拟未登录状态）
2. **直接访问**: `http://localhost:8880/user/grouped_tasks`
3. **预期结果**: 
   - 浏览器自动跳转到 `/login?redirect=/user/grouped_tasks`
   - 登录成功后，自动跳转回 `/user/grouped_tasks`

## 注意事项

1. **API端点不应使用页面认证**：
   - API端点（返回JSON的接口）应继续使用 `require_login` 和 `require_admin`
   - 只有返回HTML页面的路由才使用 `require_login_page` 和 `require_admin_page`

2. **安全性**：
   - `redirect` 参数在登录页中被验证（admin路径只能重定向到admin路径）
   - 防止开放重定向（Open Redirect）漏洞

3. **向后兼容**：
   - 原有的 `require_login` 和 `require_admin` 保持不变
   - API接口行为未受影响

## 修改的文件

1. **auth.py**: 新增 `PageRedirectException`、`require_login_page()`、`require_admin_page()`
2. **main.py**: 添加全局异常处理器
3. **management_api.py**: 添加全局异常处理器，更新所有页面路由
4. **api/web_routes.py**: 更新导入和所有页面路由

## 相关文档

- [AUTO_LOGIN_REDIRECT.md](./AUTO_LOGIN_REDIRECT.md) - 前端Axios拦截器实现

