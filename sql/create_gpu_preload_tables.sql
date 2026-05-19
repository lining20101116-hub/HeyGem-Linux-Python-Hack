-- GPU预测性加载器数据库表
-- 用于持久化预加载统计和页面访问记录

-- 1. 页面访问记录表
CREATE TABLE IF NOT EXISTS `gpu_preload_page_visits` (
    `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
    `session_id` VARCHAR(100) COMMENT '用户会话ID',
    `user_id` INT COMMENT '用户ID（如果已登录）',
    `page_path` VARCHAR(255) NOT NULL COMMENT '访问的页面路径',
    `predicted_models` JSON COMMENT '预测需要加载的模型列表',
    `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '访问时间',
    INDEX `idx_session_id` (`session_id`),
    INDEX `idx_user_id` (`user_id`),
    INDEX `idx_page_path` (`page_path`),
    INDEX `idx_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='页面访问记录表';

-- 2. 预加载任务记录表
CREATE TABLE IF NOT EXISTS `gpu_preload_tasks` (
    `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
    `model_name` VARCHAR(100) NOT NULL COMMENT '模型名称',
    `page_path` VARCHAR(255) NOT NULL COMMENT '触发预加载的页面路径',
    `queued_at` DATETIME NOT NULL COMMENT '加入队列时间',
    `started_at` DATETIME COMMENT '开始执行时间',
    `completed_at` DATETIME COMMENT '完成时间',
    `status` ENUM('queued', 'loading', 'success', 'failed', 'expired') DEFAULT 'queued' COMMENT '任务状态',
    `duration_sec` FLOAT COMMENT '执行耗时（秒）',
    `memory_before_mb` INT COMMENT '预加载前显存（MB）',
    `memory_after_mb` INT COMMENT '预加载后显存（MB）',
    `error_message` TEXT COMMENT '错误信息（如果失败）',
    `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX `idx_model_name` (`model_name`),
    INDEX `idx_status` (`status`),
    INDEX `idx_page_path` (`page_path`),
    INDEX `idx_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='预加载任务记录表';

-- 3. 预加载命中统计表（用于追踪预加载是否被实际使用）
CREATE TABLE IF NOT EXISTS `gpu_preload_hits` (
    `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
    `model_name` VARCHAR(100) NOT NULL COMMENT '模型名称',
    `was_preloaded` TINYINT(1) DEFAULT 0 COMMENT '是否是预加载的模型（1=命中，0=未命中）',
    `preload_task_id` BIGINT COMMENT '关联的预加载任务ID',
    `used_at` DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '使用时间',
    INDEX `idx_model_name` (`model_name`),
    INDEX `idx_was_preloaded` (`was_preloaded`),
    INDEX `idx_used_at` (`used_at`),
    FOREIGN KEY (`preload_task_id`) REFERENCES `gpu_preload_tasks`(`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='预加载命中统计表';

-- 4. 预加载统计摘要表（定期汇总，避免每次查询大量数据）
CREATE TABLE IF NOT EXISTS `gpu_preload_stats_summary` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `stat_date` DATE NOT NULL COMMENT '统计日期',
    `total_page_visits` INT DEFAULT 0 COMMENT '页面访问总数',
    `total_predictions` INT DEFAULT 0 COMMENT '预测总数',
    `total_preloads` INT DEFAULT 0 COMMENT '预加载总数',
    `successful_preloads` INT DEFAULT 0 COMMENT '成功预加载数',
    `failed_preloads` INT DEFAULT 0 COMMENT '失败预加载数',
    `expired_preloads` INT DEFAULT 0 COMMENT '过期预加载数',
    `cache_hits` INT DEFAULT 0 COMMENT '缓存命中数',
    `cache_misses` INT DEFAULT 0 COMMENT '缓存未命中数',
    `hit_rate_percent` DECIMAL(5,2) COMMENT '命中率（%）',
    `avg_preload_duration_sec` FLOAT COMMENT '平均预加载耗时（秒）',
    `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uk_stat_date` (`stat_date`),
    INDEX `idx_stat_date` (`stat_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='预加载统计摘要表（按天汇总）';
