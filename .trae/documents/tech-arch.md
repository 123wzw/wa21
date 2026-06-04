## 1. 架构设计

系统采用前后端分离架构，分为前端组态画布层、后端服务层、数据持久化层三个主要层级，通过 LoRa 网关实现硬件数据接入。各模块独立部署，通过标准化接口通信。

```mermaid
graph TB
    subgraph "前端展示层"
        A["Vue3 组态画布"]
        B["设备管理组件"]
        C["协议解析模块"]
    end
    
    subgraph "后端服务层"
        D["API 网关 / FastAPI"]
        E["认证服务 Auth"]
        F["LoRa 消息网关"]
        G["数据处理服务"]
    end
    
    subgraph "数据持久化层"
        H["InfluxDB 时序数据库"]
        I["MySQL 关系数据库"]
        J["Redis 缓存"]
    end
    
    subgraph "硬件接入层"
        K["无源测温传感器"]
        L["LoRa 集中器"]
    end
    
    K --> L
    L --> F
    F --> G
    G --> H
    G --> J
    D --> E
    D --> G
    A --> D
    B --> D
    C --> D
    E --> I
```

## 2. 技术选型

### 2.1 前端技术栈
- **框架**: Vue@3.4 + Vite@5.0
- **状态管理**: Pinia@2.1
- **UI 组件库**: Element Plus@2.4
- **图表库**: ECharts@5.4
- **拖拽库**: @vueuse/core + 原生 HTML5 Drag API
- **样式**: TailwindCSS@3.4
- **WebSocket**: Socket.io-client@4.7
- **图标**: @element-plus/icons-vue

### 2.2 后端技术栈
- **Web 框架**: FastAPI@0.104
- **异步框架**: asyncio + aiohttp
- **认证**: PyJWT@2.8 + passlib@1.7
- **数据库驱动**: influxdb-client@1.39 + aiomysql@0.2
- **消息队列**: Redis Streams
- **LoRa 协议解析**: 自定义二进制解析器
- **部署**: Uvicorn@0.24 ASGI 服务器

### 2.3 数据库选型
- **时序数据**: InfluxDB 2.7 - 存储温度历史数据
- **关系数据**: MySQL 8.0 - 存储用户、设备、配置信息
- **缓存**: Redis 7.2 - 实时数据缓存、消息队列

## 3. 项目结构

### 3.1 前端目录结构
```
src/
├── canvas/              # 组态画布模块 (2 files)
│   ├── Canvas.vue       # 主画布组件，支持拖拽布局
│   └── index.js         # 画布模块导出
├── device/              # 设备管理模块 (2 files)
│   ├── DevicePanel.vue  # 设备列表面板
│   └── DeviceItem.vue   # 设备项组件
├── parser/              # 协议解析模块 (2 files)
│   ├── ProtocolParser.js # 国标协议解析
│   └── DataTransformer.js # 数据格式转换
├── App.vue              # 根组件
└── main.js              # 入口文件
```
**前端合计: 8 个文件**

### 3.2 后端目录结构
```
backend/
├── gateway/             # 网关模块 (2 files)
│   ├── lora_gateway.py  # LoRa 消息网关主逻辑
│   └── protocol_decoder.py # 二进制报文解码器
├── storage/             # 存储模块 (2 files)
│   ├── influxdb_client.py # InfluxDB 客户端封装
│   └── data_repository.py # 数据仓储层
├── auth/                # 认证模块 (1 file)
│   └── auth_service.py  # 认证与权限服务
└── main.py              # 后端应用入口 (1 file)
```
**后端合计: 6 个文件**

**总计: 14 个代码文件**

## 4. 路由定义

| 路由路径 | HTTP 方法 | 模块归属 | 功能描述 |
|----------|-----------|----------|----------|
| `/api/auth/login` | POST | auth | 用户登录，获取 Token |
| `/api/auth/logout` | POST | auth | 用户登出 |
| `/api/devices` | GET | device | 获取设备列表 |
| `/api/devices` | POST | device | 新增测温设备 |
| `/api/devices/:id` | PUT | device | 更新设备配置 |
| `/api/devices/:id` | DELETE | device | 删除设备 |
| `/api/canvas/layout` | GET | canvas | 获取画布布局配置 |
| `/api/canvas/layout` | POST | canvas | 保存画布布局 |
| `/api/temperature/realtime` | GET | storage | 获取实时温度数据 |
| `/api/temperature/history` | GET | storage | 查询历史温度数据 |
| `/api/gateway/statistics` | GET | gateway | 获取网关统计信息 |
| `/api/alerts` | GET | storage | 获取告警列表 |
| `/api/alerts/:id/ack` | POST | storage | 确认告警 |
| `/ws/realtime` | WebSocket | gateway | 实时数据推送 |

## 5. API 数据定义

### 5.1 TypeScript 类型定义

```typescript
// 测温设备
interface TemperatureDevice {
  id: string;
  name: string;
  deviceCode: string;
  location: string;
  status: 'online' | 'offline' | 'fault';
  currentTemp: number;
  threshold: number;
  lastUpdate: number;
  loraAddr: string;
}

// 画布点位
interface CanvasPoint {
  id: string;
  deviceId: string;
  x: number;
  y: number;
  width: number;
  height: number;
  type: 'circle' | 'rect' | 'custom';
  label: string;
}

// 画布布局
interface CanvasLayout {
  id: string;
  name: string;
  width: number;
  height: number;
  points: CanvasPoint[];
  backgroundImage?: string;
  createdAt: number;
  updatedAt: number;
}

// 温度数据点
interface TemperatureData {
  deviceId: string;
  temperature: number;
  timestamp: number;
  signalStrength: number;
  batteryVoltage: number;
}

// LoRa 原始报文
interface LoRaRawPacket {
  timestamp: number;
  devAddr: string;
  fPort: number;
  fCnt: number;
  payload: string; // hex string
  rssi: number;
  snr: number;
}

// 解析后的数据
interface ParsedSensorData {
  deviceCode: string;
  temperature: number;
  humidity?: number;
  batteryVoltage: number;
  statusCode: number;
  timestamp: number;
}

// 登录请求
interface LoginRequest {
  username: string;
  password: string;
}

// 登录响应
interface LoginResponse {
  accessToken: string;
  refreshToken: string;
  expiresIn: number;
  userInfo: {
    id: string;
    username: string;
    role: 'admin' | 'engineer' | 'viewer';
  };
}

// 告警信息
interface Alert {
  id: string;
  deviceId: string;
  deviceName: string;
  type: 'over_temp' | 'offline' | 'battery_low' | 'communication_error';
  level: 'critical' | 'warning' | 'info';
  value: number;
  threshold: number;
  timestamp: number;
  acknowledged: boolean;
  acknowledgedAt?: number;
  acknowledgedBy?: string;
}
```

### 5.2 国标协议格式 (DL/T 645 / 自定义电力测温协议)

**上行报文格式 (传感器 → 网关):**
| 字节偏移 | 长度 | 字段名 | 说明 |
|----------|------|--------|------|
| 0 | 2 | 帧头 | 固定 0x68 0x68 |
| 2 | 6 | 设备地址 | 传感器唯一标识 |
| 8 | 1 | 控制码 | 0x11 = 温度数据上报 |
| 9 | 1 | 数据长度 | 后续数据字节数 |
| 10 | 2 | 温度值 | 小端模式，精度 0.01℃ |
| 12 | 1 | 状态字 | 位0:低电量, 位1:传感器故障 |
| 13 | 2 | 电池电压 | 单位 mV |
| 15 | 1 | 信号强度 | RSSI 值 |
| 16 | 1 | 校验和 | 累加校验 |
| 17 | 1 | 帧尾 | 固定 0x16 |

## 6. 后端服务架构

```mermaid
graph TD
    subgraph "接入层"
        A["WebSocket 服务"]
        B["HTTP API 服务"]
        C["LoRa 报文监听器"]
    end
    
    subgraph "业务逻辑层"
        D["认证中间件"]
        E["设备管理服务"]
        F["数据解析服务"]
        G["告警规则引擎"]
        H["画布配置服务"]
    end
    
    subgraph "数据访问层"
        I["InfluxDB 仓储"]
        J["MySQL 仓储"]
        K["Redis 缓存"]
    end
    
    A --> D
    B --> D
    C --> F
    D --> E
    D --> H
    F --> G
    F --> I
    G --> B
    E --> J
    H --> J
    I --> K
    J --> K
```

## 7. 数据模型

### 7.1 ER 图

```mermaid
erDiagram
    USER ||--o{ CANVAS_LAYOUT : creates
    USER ||--o{ ALERT : acknowledges
    DEVICE ||--o{ TEMPERATURE_DATA : generates
    DEVICE ||--o{ ALERT : triggers
    DEVICE ||--o{ CANVAS_POINT : "placed on"
    CANVAS_LAYOUT ||--o{ CANVAS_POINT : contains
    
    USER {
        string id PK
        string username
        string password_hash
        string role
        datetime created_at
    }
    
    DEVICE {
        string id PK
        string name
        string device_code UK
        string lora_addr
        string location
        float threshold
        string status
        datetime created_at
        datetime last_online
    }
    
    TEMPERATURE_DATA {
        timestamp time PK
        string device_id FK
        float temperature
        int signal_strength
        float battery_voltage
    }
    
    CANVAS_LAYOUT {
        string id PK
        string name
        int width
        int height
        string created_by FK
        datetime created_at
        datetime updated_at
    }
    
    CANVAS_POINT {
        string id PK
        string canvas_id FK
        string device_id FK
        int x
        int y
        int width
        int height
        string type
        string label
    }
    
    ALERT {
        string id PK
        string device_id FK
        string type
        string level
        float value
        float threshold
        datetime timestamp
        boolean acknowledged
        string acknowledged_by FK
        datetime acknowledged_at
    }
```

### 7.2 DDL 语句

```sql
-- 用户表
CREATE TABLE users (
    id VARCHAR(36) PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('admin', 'engineer', 'viewer') NOT NULL DEFAULT 'viewer',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 设备表
CREATE TABLE devices (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    device_code VARCHAR(20) UNIQUE NOT NULL,
    lora_addr VARCHAR(12) UNIQUE NOT NULL,
    location VARCHAR(200),
    threshold DECIMAL(5,2) NOT NULL DEFAULT 80.00,
    status ENUM('online', 'offline', 'fault') NOT NULL DEFAULT 'offline',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_online DATETIME
);

-- 画布布局表
CREATE TABLE canvas_layouts (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    width INT NOT NULL DEFAULT 1920,
    height INT NOT NULL DEFAULT 1080,
    background_image VARCHAR(500),
    created_by VARCHAR(36) NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES users(id)
);

-- 画布点位表
CREATE TABLE canvas_points (
    id VARCHAR(36) PRIMARY KEY,
    canvas_id VARCHAR(36) NOT NULL,
    device_id VARCHAR(36) NOT NULL,
    x INT NOT NULL,
    y INT NOT NULL,
    width INT NOT NULL DEFAULT 80,
    height INT NOT NULL DEFAULT 80,
    type ENUM('circle', 'rect', 'custom') NOT NULL DEFAULT 'circle',
    label VARCHAR(100),
    FOREIGN KEY (canvas_id) REFERENCES canvas_layouts(id) ON DELETE CASCADE,
    FOREIGN KEY (device_id) REFERENCES devices(id)
);

-- 告警表
CREATE TABLE alerts (
    id VARCHAR(36) PRIMARY KEY,
    device_id VARCHAR(36) NOT NULL,
    type ENUM('over_temp', 'offline', 'battery_low', 'communication_error') NOT NULL,
    level ENUM('critical', 'warning', 'info') NOT NULL,
    value DECIMAL(6,2),
    threshold DECIMAL(6,2),
    timestamp DATETIME NOT NULL,
    acknowledged BOOLEAN DEFAULT FALSE,
    acknowledged_by VARCHAR(36),
    acknowledged_at DATETIME,
    FOREIGN KEY (device_id) REFERENCES devices(id),
    FOREIGN KEY (acknowledged_by) REFERENCES users(id)
);

-- 索引
CREATE INDEX idx_temp_data_time ON temperature_data(timestamp DESC);
CREATE INDEX idx_temp_data_device ON temperature_data(device_id, timestamp DESC);
CREATE INDEX idx_alerts_time ON alerts(timestamp DESC);
CREATE INDEX idx_alerts_unack ON alerts(acknowledged, timestamp DESC);
```

### 7.3 InfluxDB Bucket 设计

**Bucket**: `temperature_data` (保留期: 365 天)

**Measurement**: `temperature`
- Tags: `device_id`, `device_code`, `location`
- Fields: `temperature` (float), `signal_strength` (int), `battery_voltage` (float)
- Timestamp: 数据采集时间

**Measurement**: `gateway_metrics`
- Tags: `gateway_id`, `metric_type`
- Fields: `packets_received` (int), `packets_parsed` (int), `packets_dropped` (int)
- Timestamp: 统计时间
