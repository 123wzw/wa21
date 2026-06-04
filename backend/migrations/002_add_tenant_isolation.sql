-- =============================================================================
-- 多厂区租户权限隔离 - 数据库改造脚本
-- 执行方式: MySQL 8.0+
-- 版本: v2.0
-- =============================================================================

-- 1. 创建厂区表
CREATE TABLE IF NOT EXISTS tenants (
    id VARCHAR(36) PRIMARY KEY COMMENT '厂区ID',
    name VARCHAR(100) NOT NULL COMMENT '厂区名称',
    code VARCHAR(50) UNIQUE NOT NULL COMMENT '厂区编码',
    address VARCHAR(500) COMMENT '厂区地址',
    contact_person VARCHAR(50) COMMENT '联系人',
    contact_phone VARCHAR(20) COMMENT '联系电话',
    status ENUM('active', 'inactive') NOT NULL DEFAULT 'active' COMMENT '状态',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    INDEX idx_tenant_code (code),
    INDEX idx_tenant_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='厂区信息表';

-- 2. 修改用户表 - 增加厂区关联
ALTER TABLE users 
ADD COLUMN tenant_id VARCHAR(36) NULL COMMENT '所属厂区ID',
ADD COLUMN is_global_admin BOOLEAN DEFAULT FALSE COMMENT '是否全局管理员',
ADD CONSTRAINT fk_user_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id);

CREATE INDEX idx_user_tenant ON users(tenant_id);
CREATE INDEX idx_user_global ON users(is_global_admin);

-- 3. 修改设备表 - 增加厂区关联
ALTER TABLE devices 
ADD COLUMN tenant_id VARCHAR(36) NULL COMMENT '所属厂区ID',
ADD CONSTRAINT fk_device_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id);

CREATE INDEX idx_device_tenant ON devices(tenant_id);

-- 4. 修改画布布局表 - 增加厂区关联
ALTER TABLE canvas_layouts 
ADD COLUMN tenant_id VARCHAR(36) NULL COMMENT '所属厂区ID',
ADD COLUMN is_global BOOLEAN DEFAULT FALSE COMMENT '是否全局可见',
ADD CONSTRAINT fk_layout_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id);

CREATE INDEX idx_layout_tenant ON canvas_layouts(tenant_id);
CREATE INDEX idx_layout_global ON canvas_layouts(is_global);

-- 5. 修改告警表 - 增加厂区关联（通过设备关联）
-- 告警表通过 device_id 关联到设备，自动继承厂区属性

-- 6. 创建用户-厂区角色关联表（支持一个用户多个厂区角色）
CREATE TABLE IF NOT EXISTS user_tenant_roles (
    id VARCHAR(36) PRIMARY KEY COMMENT 'ID',
    user_id VARCHAR(36) NOT NULL COMMENT '用户ID',
    tenant_id VARCHAR(36) NOT NULL COMMENT '厂区ID',
    role ENUM('admin', 'engineer', 'viewer') NOT NULL COMMENT '在该厂区的角色',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    UNIQUE KEY uk_user_tenant (user_id, tenant_id),
    CONSTRAINT fk_utr_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_utr_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE,
    INDEX idx_utr_user (user_id),
    INDEX idx_utr_tenant (tenant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用户厂区角色表';

-- 7. 创建操作日志表
CREATE TABLE IF NOT EXISTS tenant_operation_logs (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '日志ID',
    tenant_id VARCHAR(36) NOT NULL COMMENT '厂区ID',
    user_id VARCHAR(36) NOT NULL COMMENT '操作人ID',
    username VARCHAR(50) NOT NULL COMMENT '操作人用户名',
    operation VARCHAR(100) NOT NULL COMMENT '操作类型',
    resource_type VARCHAR(50) COMMENT '资源类型',
    resource_id VARCHAR(36) COMMENT '资源ID',
    detail TEXT COMMENT '操作详情',
    ip_address VARCHAR(45) COMMENT 'IP地址',
    user_agent VARCHAR(500) COMMENT '用户代理',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '操作时间',
    INDEX idx_log_tenant (tenant_id),
    INDEX idx_log_user (user_id),
    INDEX idx_log_time (created_at),
    INDEX idx_log_operation (operation)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='租户操作日志表';

-- =============================================================================
-- 初始化数据
-- =============================================================================

-- 插入默认厂区
INSERT INTO tenants (id, name, code, address, status) VALUES
('tenant_001', '第一变电站', 'SUB_001', '北京市朝阳区电力园区1号', 'active'),
('tenant_002', '第二变电站', 'SUB_002', '上海市浦东新区电力园区2号', 'active'),
('tenant_003', '第三变电站', 'SUB_003', '广州市天河区电力园区3号', 'active')
ON DUPLICATE KEY UPDATE name = VALUES(name);

-- 更新已有用户的厂区关联
UPDATE users SET 
    tenant_id = 'tenant_001',
    is_global_admin = CASE 
        WHEN username = 'admin' THEN TRUE 
        ELSE FALSE 
    END
WHERE tenant_id IS NULL;

-- 为非全局管理员用户设置厂区角色
INSERT INTO user_tenant_roles (id, user_id, tenant_id, role)
SELECT 
    CONCAT('utr_', UUID()),
    u.id,
    COALESCE(u.tenant_id, 'tenant_001'),
    CASE 
        WHEN u.role = 'admin' THEN 'admin'
        WHEN u.role = 'engineer' THEN 'engineer'
        ELSE 'viewer'
    END
FROM users u
WHERE NOT EXISTS (
    SELECT 1 FROM user_tenant_roles utr 
    WHERE utr.user_id = u.id AND utr.tenant_id = COALESCE(u.tenant_id, 'tenant_001')
)
AND u.is_global_admin = FALSE;

-- =============================================================================
-- 行级安全策略（可选，MySQL 8.0+ 支持）
-- =============================================================================

-- 创建设备表行级安全策略
-- DROP POLICY IF EXISTS device_tenant_isolation ON devices;
-- CREATE POLICY device_tenant_isolation ON devices
--     FOR SELECT USING (
--         tenant_id IN (
--             SELECT utr.tenant_id FROM user_tenant_roles utr
--             WHERE utr.user_id = CURRENT_USER_ID()
--             UNION
--             SELECT 'all' FROM users WHERE id = CURRENT_USER_ID() AND is_global_admin = TRUE
--         )
--     );

-- ALTER TABLE devices ENABLE ROW LEVEL SECURITY;

-- =============================================================================
-- 数据迁移 - 更新已有设备的厂区关联
-- =============================================================================

UPDATE devices SET tenant_id = 'tenant_001' WHERE tenant_id IS NULL;
UPDATE canvas_layouts SET tenant_id = 'tenant_001' WHERE tenant_id IS NULL;

-- =============================================================================
-- 更新完成
-- =============================================================================

SELECT '多厂区租户隔离改造完成！' AS status;
SELECT 
    (SELECT COUNT(*) FROM tenants) AS tenant_count,
    (SELECT COUNT(*) FROM users WHERE is_global_admin = TRUE) AS global_admin_count,
    (SELECT COUNT(*) FROM users WHERE tenant_id IS NOT NULL) AS tenant_user_count,
    (SELECT COUNT(*) FROM user_tenant_roles) AS role_mapping_count;
