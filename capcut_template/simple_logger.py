# -*- coding: utf-8 -*-
"""
简单日志模块
===========

当 y_utils.logger 不可用时的回退日志实现。
"""

import logging

# 创建logger
logger = logging.getLogger("capcut_template")
logger.setLevel(logging.DEBUG)

# 控制台处理器
if not logger.handlers:
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG)

    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
