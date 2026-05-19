"""
新的管理API入口文件
这个文件替代原来的 management_api.py，使用模块化的结构
"""

# 导入主应用
from main import app

# 为了保持向后兼容，可以在这里添加任何需要的额外配置

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8880)