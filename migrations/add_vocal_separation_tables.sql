-- 人声分离功能数据库迁移脚本
-- 执行前请备份数据库！

USE heygem_management;

-- 创建人声分离任务表
CREATE TABLE IF NOT EXISTS `vocal_separation_tasks` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `user_id` INT NOT NULL,
    `task_uuid` CHAR(36) NOT NULL UNIQUE,
    `task_name` VARCHAR(200) NOT NULL,

    -- 输入文件
    `input_file_path` VARCHAR(500) NOT NULL,
    `input_file_size` INT NOT NULL COMMENT '文件大小（字节）',
    `input_duration` FLOAT NULL COMMENT '音频时长（秒）',

    -- 分离配置
    `separation_mode` ENUM('2stem', '4stem') NOT NULL DEFAULT '2stem',
    `model_name` VARCHAR(50) NOT NULL DEFAULT 'mdx_extra_q',

    -- 任务状态
    `status` ENUM('new', 'queued', 'processing', 'completed', 'failed') NOT NULL DEFAULT 'new',
    `progress` INT NOT NULL DEFAULT 0 COMMENT '进度 0-100',
    `error_reason` TEXT NULL,

    -- 输出文件（2-stem）
    `output_vocals_path` VARCHAR(500) NULL,
    `output_accompaniment_path` VARCHAR(500) NULL,

    -- 输出文件（4-stem，可选）
    `output_drums_path` VARCHAR(500) NULL,
    `output_bass_path` VARCHAR(500) NULL,
    `output_other_path` VARCHAR(500) NULL,

    -- OSS链接
    `oss_vocals_url` VARCHAR(500) NULL,
    `oss_accompaniment_url` VARCHAR(500) NULL,
    `oss_drums_url` VARCHAR(500) NULL,
    `oss_bass_url` VARCHAR(500) NULL,
    `oss_other_url` VARCHAR(500) NULL,

    -- 时间戳
    `created_time` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `started_time` DATETIME NULL,
    `completed_time` DATETIME NULL,
    `updated_time` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    -- 索引
    INDEX `idx_user_id` (`user_id`),
    INDEX `idx_task_uuid` (`task_uuid`),
    INDEX `idx_status` (`status`),
    INDEX `idx_created_time` (`created_time`),

    -- 外键
    FOREIGN KEY (`user_id`) REFERENCES `users`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='人声分离任务表';


-- 创建用户配额表
CREATE TABLE IF NOT EXISTS `user_vocal_separation_quotas` (
    `user_id` INT PRIMARY KEY,
    `daily_limit` INT NOT NULL DEFAULT 10 COMMENT '每日限额',
    `daily_used` INT NOT NULL DEFAULT 0 COMMENT '每日已使用',
    `monthly_limit` INT NOT NULL DEFAULT 100 COMMENT '每月限额',
    `monthly_used` INT NOT NULL DEFAULT 0 COMMENT '每月已使用',
    `last_reset_date` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '上次重置日期',
    `last_monthly_reset` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '上次月度重置',
    `is_unlimited` INT NOT NULL DEFAULT 0 COMMENT '是否无限额 0=有限额 1=无限额',
    `created_time` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_time` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    -- 外键
    FOREIGN KEY (`user_id`) REFERENCES `users`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='用户人声分离配额表';


-- 为管理员账户设置无限配额（可选）
-- INSERT INTO `user_vocal_separation_quotas` (`user_id`, `is_unlimited`)
-- SELECT `id`, 1 FROM `users` WHERE `user_type` = 'admin'
-- ON DUPLICATE KEY UPDATE `is_unlimited` = 1;


-- 验证表创建
SELECT
    TABLE_NAME,
    TABLE_ROWS,
    CREATE_TIME
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = 'heygem_management'
  AND TABLE_NAME IN ('vocal_separation_tasks', 'user_vocal_separation_quotas');

-- 完成
SELECT '✅ 人声分离数据库表创建完成!' AS Status;
