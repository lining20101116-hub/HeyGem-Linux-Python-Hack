# decompyle3 version 3.9.2
# Python bytecode version base 3.8.0 (3413)
# Decompiled from: Python 3.8.19 (default, Mar 20 2024, 15:27:52) 
# [Clang 14.0.6 ]
# Embedded file name: /code/y_utils/logger.py
# Compiled at: 2024-03-27 17:15:16
# Size of source mod 2**32: 1006 bytes
"""
File: logger.py
Author: YuFangHui
Date: 2019/11/19
Description:
"""
import logging.handlers, os
from y_utils import config

def create_logger(log_path="/home/y_demo/log/", log_name="y_demo.log", level=logging.INFO):
    logging_msg_format = "[%(asctime)s.%(msecs)03d] [%(filename)s[line:%(lineno)d]] [%(levelname)s] [%(message)s]"
    logging_date_format = "%Y-%m-%d %H:%M:%S"
    logging.basicConfig(level=level,
      format=logging_msg_format,
      datefmt=logging_date_format)
    if not os.path.exists(log_path):
        os.makedirs(log_path)
    log_path = os.path.join(log_path, log_name)
    file_handler = logging.handlers.WatchedFileHandler(log_path)
    file_handler.setFormatter(logging.Formatter(logging_msg_format))
    logger_h = logging.getLogger()
    logger_h.addHandler(file_handler)
    return logger_h


config = config.get_config()
logger = create_logger(config.get("log", "log_dir"), config.get("log", "log_file"), logging.INFO)

