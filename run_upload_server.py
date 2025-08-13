import os
import sys
from material_management import start_upload_server

if __name__ == "__main__":
    # 确保数据目录存在
    os.makedirs("data", exist_ok=True)
    
    # 启动上传服务器
    start_upload_server()
