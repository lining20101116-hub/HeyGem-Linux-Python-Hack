# 未登录自动重定向功能说明

## 功能概述

当用户的登录会话过期或未登录时，系统会自动检测并重定向到登录页面，登录成功后会自动返回之前访问的页面。

## 实现方式

### 1. 全局axios拦截器

在 `templates/base.html` 中添加了全局的axios响应拦截器：

```javascript
axios.interceptors.response.use(
    // 成功响应直接返回
    function (response) {
        return response;
    },
    // 错误响应处理
    function (error) {
        if (error.response && (error.response.status === 401 || error.response.status === 403)) {
            const errorDetail = error.response.data?.detail || '';
            
            // 检查是否是未登录错误
            if (errorDetail.includes('未登录') || errorDetail.includes('登录已过期')) {
                // 显示提示消息
                showAlert('登录已过期，请重新登录', 'warning');
                
                // 跳转到登录页，携带当前页面地址
                const currentPath = window.location.pathname;
                if (currentPath.startsWith('/admin')) {
                    window.location.href = '/admin/login?redirect=' + encodeURIComponent(currentPath);
                } else {
                    window.location.href = '/login?redirect=' + encodeURIComponent(currentPath);
                }
            }
        }
        return Promise.reject(error);
    }
);
```

### 2. 登录页面重定向支持

#### 用户登录页 (`templates/login.html`)

登录成功后检查URL参数：

```javascript
if (response.data.code === 200) {
    const urlParams = new URLSearchParams(window.location.search);
    const redirectUrl = urlParams.get('redirect');
    
    if (redirectUrl) {
        // 跳转回原页面
        window.location.href = decodeURIComponent(redirectUrl);
    } else {
        // 跳转到默认仪表板
        window.location.href = '/user/dashboard';
    }
}
```

#### 管理员登录页 (`templates/admin_login.html`)

管理员登录还会验证重定向URL必须是管理员路径：

```javascript
if (redirectUrl && redirectUrl.startsWith('/admin')) {
    window.location.href = decodeURIComponent(redirectUrl);
} else {
    window.location.href = '/admin/dashboard';
}
```

## 工作流程

### 场景1：普通用户访问过期

1. 用户在 `/user/tasks` 页面进行操作
2. API返回 `{"detail": "未登录或登录已过期"}` (401错误)
3. axios拦截器捕获错误
4. 显示提示："登录已过期，请重新登录"
5. 1.5秒后跳转到 `/login?redirect=/user/tasks`
6. 用户登录成功
7. 自动跳转回 `/user/tasks`

### 场景2：管理员访问过期

1. 管理员在 `/admin/users` 页面进行操作
2. API返回 401 错误
3. 拦截器捕获并跳转到 `/admin/login?redirect=/admin/users`
4. 管理员登录成功
5. 验证重定向URL是管理员路径
6. 自动跳转回 `/admin/users`

### 场景3：直接访问登录页

1. 用户直接访问 `/login`
2. 没有 `redirect` 参数
3. 登录成功后跳转到默认仪表板

## 安全考虑

### 1. 路径验证

管理员登录时会验证重定向路径：
- 必须以 `/admin` 开头
- 防止非管理员路径注入

### 2. URL编码

重定向URL使用标准的URL编码：
- `encodeURIComponent()` 编码
- `decodeURIComponent()` 解码
- 防止特殊字符问题

### 3. 错误检测

只响应特定的错误消息：
- "未登录"
- "登录已过期"
- "未登录或登录已过期"

## 错误处理

### 拦截器不影响原有错误处理

拦截器会返回 `Promise.reject(error)`，这意味着：
- 各个页面的 `catch` 块仍然会被调用
- 不影响现有的错误处理逻辑
- 只是在跳转前添加了自动重定向功能

### 延迟跳转

设置了1.5秒的延迟：
- 给用户足够时间看到提示消息
- 避免突然跳转造成的困惑
- 可以通过调整 `setTimeout` 的时间来修改

## 自定义配置

### 修改延迟时间

在 `templates/base.html` 中修改：

```javascript
setTimeout(() => {
    // 跳转逻辑
}, 1500);  // 修改这个数值（毫秒）
```

### 修改提示消息

```javascript
showAlert('登录已过期，请重新登录', 'warning');
//        ^^^^^^^^^^^^^^^^^^^^^^^  ^^^^^^^
//        修改提示文本                修改类型: success/warning/danger/info
```

### 添加更多错误检测条件

```javascript
if (errorDetail.includes('未登录') || 
    errorDetail.includes('登录已过期') ||
    errorDetail.includes('token过期') ||  // 添加新条件
    errorDetail === '未登录或登录已过期') {
    // 重定向逻辑
}
```

## 测试建议

### 1. 测试登录过期

```bash
# 清除浏览器cookie
# 访问任意需要登录的页面
# 应该自动跳转到登录页
```

### 2. 测试重定向

```bash
# 登录后访问 /user/models
# 清除cookie
# 刷新页面或进行API操作
# 应该跳转到 /login?redirect=/user/models
# 登录成功后应该回到 /user/models
```

### 3. 测试管理员权限

```bash
# 以管理员身份登录
# 访问 /admin/users
# 清除cookie并触发API请求
# 应该跳转到 /admin/login?redirect=/admin/users
# 登录后回到 /admin/users
```

## 浏览器兼容性

使用的JavaScript特性：
- `URLSearchParams` - 现代浏览器都支持
- `axios.interceptors` - axios库标准功能
- `encodeURIComponent/decodeURIComponent` - ES5标准
- `Promise` - ES6标准，现代浏览器支持
- 可选链操作符 `?.` - ES2020，现代浏览器支持

建议支持的浏览器：
- Chrome 80+
- Firefox 75+
- Safari 13.1+
- Edge 80+

## 调试

### 查看控制台日志

打开浏览器开发者工具的Console标签：

```
✓ Axios全局拦截器已初始化 - 未登录自动跳转已启用
检测到未登录，准备跳转到登录页面...
```

### 网络请求

在Network标签中查看：
- 401/403响应
- 响应体中的 `detail` 字段
- 重定向URL

## 常见问题

### Q: 为什么设置了1.5秒延迟？
A: 给用户足够时间看到"登录已过期"的提示，避免突然跳转造成困惑。

### Q: 如果是Ajax请求失败，会影响页面其他功能吗？
A: 不会。拦截器只处理重定向，原有的错误处理逻辑仍然会执行。

### Q: 能否跳过拦截器？
A: 可以，在特定请求中添加：
```javascript
axios.get('/api/something', {
    validateStatus: function (status) {
        return status < 500; // 不会触发错误处理
    }
});
```

### Q: 为什么管理员登录要验证路径？
A: 安全考虑，防止通过URL注入非管理员页面，确保管理员只能重定向到管理员区域。

## 相关文件

- `/templates/base.html` - 全局拦截器
- `/templates/login.html` - 用户登录页
- `/templates/admin_login.html` - 管理员登录页

## 更新历史

- 2025-01-22: 初始实现
  - 添加全局axios拦截器
  - 支持自动重定向到登录页
  - 登录成功后返回原页面

