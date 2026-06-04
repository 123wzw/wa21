import logging
import uuid
import asyncio
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

try:
    import aiomysql
    import redis.asyncio as redis
    HAS_RELATIONAL_DB = True
except ImportError:
    HAS_RELATIONAL_DB = False
    logger.warning("未安装 aiomysql 或 redis，将使用模拟模式")


@dataclass
class DBConfig:
    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = "password"
    mysql_db: str = "power_monitor"
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    pool_size: int = 10


@dataclass
class Device:
    id: str
    name: str
    device_code: str
    lora_addr: str
    location: str
    threshold: float
    status: str
    created_at: datetime
    last_online: Optional[datetime] = None
    tenant_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            'id': self.id,
            'name': self.name,
            'deviceCode': self.device_code,
            'loraAddr': self.lora_addr,
            'location': self.location,
            'threshold': self.threshold,
            'status': self.status,
            'createdAt': int(self.created_at.timestamp() * 1000),
            'lastOnline': int(self.last_online.timestamp() * 1000) if self.last_online else None,
            'tenantId': self.tenant_id
        }


@dataclass
class CanvasLayout:
    id: str
    name: str
    width: int
    height: int
    background_image: Optional[str]
    created_by: str
    created_at: datetime
    updated_at: datetime
    points: List[Dict[str, Any]] = field(default_factory=list)
    tenant_id: Optional[str] = None
    is_global: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            'id': self.id,
            'name': self.name,
            'width': self.width,
            'height': self.height,
            'backgroundImage': self.background_image,
            'createdBy': self.created_by,
            'createdAt': int(self.created_at.timestamp() * 1000),
            'updatedAt': int(self.updated_at.timestamp() * 1000),
            'points': self.points,
            'tenantId': self.tenant_id,
            'isGlobal': self.is_global
        }


@dataclass
class Alert:
    id: str
    device_id: str
    device_name: str
    type: str
    level: str
    value: float
    threshold: float
    timestamp: datetime
    acknowledged: bool = False
    acknowledged_by: Optional[str] = None
    acknowledged_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            'id': self.id,
            'deviceId': self.device_id,
            'deviceName': self.device_name,
            'type': self.type,
            'level': self.level,
            'value': self.value,
            'threshold': self.threshold,
            'timestamp': int(self.timestamp.timestamp() * 1000),
            'acknowledged': self.acknowledged,
            'acknowledgedBy': self.acknowledged_by,
            'acknowledgedAt': int(self.acknowledged_at.timestamp() * 1000) if self.acknowledged_at else None
        }


class DataRepository:
    def __init__(self, config: Optional[DBConfig] = None):
        self.config = config or DBConfig()
        self._mysql_pool = None
        self._redis_client = None
        self._connected = False

        self._mock_devices: Dict[str, Device] = {}
        self._mock_layouts: Dict[str, CanvasLayout] = {}
        self._mock_alerts: Dict[str, Alert] = {}
        self._mock_points: Dict[str, List[Dict[str, Any]]] = {}

        self._init_mock_data()

        if HAS_RELATIONAL_DB:
            asyncio.create_task(self._init_connections())

    def _init_mock_data(self):
        now = datetime.now()
        mock_devices = [
            Device(
                id=str(uuid.uuid4()),
                name="1#主变高压侧A相",
                device_code="TEMP000001",
                lora_addr="AABBCC000001",
                location="第一变电站1号主变",
                threshold=80.0,
                status="online",
                created_at=now - timedelta(days=30),
                last_online=now,
                tenant_id="tenant_001"
            ),
            Device(
                id=str(uuid.uuid4()),
                name="1#主变高压侧B相",
                device_code="TEMP000002",
                lora_addr="AABBCC000002",
                location="第一变电站1号主变",
                threshold=80.0,
                status="online",
                created_at=now - timedelta(days=30),
                last_online=now,
                tenant_id="tenant_001"
            ),
            Device(
                id=str(uuid.uuid4()),
                name="1#主变高压侧C相",
                device_code="TEMP000003",
                lora_addr="AABBCC000003",
                location="第一变电站1号主变",
                threshold=80.0,
                status="online",
                created_at=now - timedelta(days=30),
                last_online=now,
                tenant_id="tenant_001"
            ),
            Device(
                id=str(uuid.uuid4()),
                name="2#主变低压侧A相",
                device_code="TEMP000004",
                lora_addr="AABBCC000004",
                location="第二变电站2号主变",
                threshold=75.0,
                status="warning",
                created_at=now - timedelta(days=25),
                last_online=now,
                tenant_id="tenant_002"
            ),
            Device(
                id=str(uuid.uuid4()),
                name="10kV开关柜进线",
                device_code="TEMP000005",
                lora_addr="AABBCC000005",
                location="第二变电站配电室",
                threshold=70.0,
                status="online",
                created_at=now - timedelta(days=20),
                last_online=now,
                tenant_id="tenant_002"
            ),
            Device(
                id=str(uuid.uuid4()),
                name="35kV母线接头",
                device_code="TEMP000006",
                lora_addr="AABBCC000006",
                location="第三变电站配电室",
                threshold=75.0,
                status="offline",
                created_at=now - timedelta(days=15),
                last_online=now - timedelta(hours=2),
                tenant_id="tenant_003"
            )
        ]

        for device in mock_devices:
            self._mock_devices[device.id] = device

        tenant1_devices = [d for d in mock_devices if d.tenant_id == 'tenant_001']
        tenant2_devices = [d for d in mock_devices if d.tenant_id == 'tenant_002']
        tenant3_devices = [d for d in mock_devices if d.tenant_id == 'tenant_003']

        layouts_configs = [
            {
                'tenant_id': 'tenant_001',
                'name': '第一变电站监控视图',
                'devices': tenant1_devices,
                'base_x': 200,
                'base_y': 200
            },
            {
                'tenant_id': 'tenant_002',
                'name': '第二变电站监控视图',
                'devices': tenant2_devices,
                'base_x': 250,
                'base_y': 250
            },
            {
                'tenant_id': 'tenant_003',
                'name': '第三变电站监控视图',
                'devices': tenant3_devices,
                'base_x': 300,
                'base_y': 300
            }
        ]

        for config in layouts_configs:
            layout_id = str(uuid.uuid4())
            points = []
            for i, device in enumerate(config['devices']):
                points.append({
                    'id': str(uuid.uuid4()),
                    'deviceId': device.id,
                    'x': config['base_x'] + i * 200,
                    'y': config['base_y'],
                    'width': 80,
                    'height': 80,
                    'type': 'circle' if i % 2 == 0 else 'rect',
                    'label': device.name
                })

            layout = CanvasLayout(
                id=layout_id,
                name=config['name'],
                width=1920,
                height=1080,
                background_image=None,
                created_by="system",
                created_at=now - timedelta(days=10),
                updated_at=now,
                points=points,
                tenant_id=config['tenant_id'],
                is_global=False
            )

            self._mock_layouts[layout_id] = layout
            self._mock_points[layout_id] = points

            logger.info(f"初始化画布布局: {config['name']} (tenant: {config['tenant_id']}, {len(points)} 个点位")

        mock_alerts = [
            Alert(
                id=str(uuid.uuid4()),
                device_id=mock_devices[3].id,
                device_name=mock_devices[3].name,
                type="over_temp",
                level="warning",
                value=78.5,
                threshold=75.0,
                timestamp=now - timedelta(minutes=15),
                acknowledged=False
            ),
            Alert(
                id=str(uuid.uuid4()),
                device_id=mock_devices[5].id,
                device_name=mock_devices[5].name,
                type="offline",
                level="critical",
                value=0,
                threshold=0,
                timestamp=now - timedelta(hours=2),
                acknowledged=False
            )
        ]

        for alert in mock_alerts:
            self._mock_alerts[alert.id] = alert

    async def _init_connections(self):
        try:
            self._mysql_pool = await aiomysql.create_pool(
                host=self.config.mysql_host,
                port=self.config.mysql_port,
                user=self.config.mysql_user,
                password=self.config.mysql_password,
                db=self.config.mysql_db,
                maxsize=self.config.pool_size,
                autocommit=True
            )

            self._redis_client = redis.Redis(
                host=self.config.redis_host,
                port=self.config.redis_port,
                db=self.config.redis_db,
                decode_responses=True
            )

            await self._redis_client.ping()
            self._connected = True
            logger.info("数据库连接池初始化成功")
        except Exception as e:
            logger.error(f"数据库连接初始化失败: {e}")
            self._connected = False

    async def close(self):
        if self._mysql_pool:
            self._mysql_pool.close()
            await self._mysql_pool.wait_closed()
        if self._redis_client:
            await self._redis_client.close()
        logger.info("数据库连接已关闭")

    async def get_devices(self, status: Optional[str] = None,
                          search: Optional[str] = None,
                          tenant_id: Optional[str] = None,
                          visible_tenants: Optional[List[str]] = None) -> List[Device]:
        devices = list(self._mock_devices.values())

        if visible_tenants is not None:
            if 'all' in visible_tenants:
                pass
            else:
                devices = [d for d in devices if d.tenant_id in visible_tenants]
        elif tenant_id:
            devices = [d for d in devices if d.tenant_id == tenant_id]

        if status:
            devices = [d for d in devices if d.status == status]

        if search:
            search_lower = search.lower()
            devices = [d for d in devices if
                       search_lower in d.name.lower() or
                       search_lower in d.device_code.lower() or
                       search_lower in d.location.lower()]

        return devices

    async def get_device_by_id(self, device_id: str,
                               visible_tenants: Optional[List[str]] = None) -> Optional[Device]:
        device = self._mock_devices.get(device_id)
        if device and visible_tenants is not None and 'all' not in visible_tenants:
            if device.tenant_id not in visible_tenants:
                return None
        return device

    async def get_device_by_code(self, device_code: str) -> Optional[Device]:
        for device in self._mock_devices.values():
            if device.device_code == device_code:
                return device
        return None

    async def create_device(self, name: str, device_code: str, lora_addr: str,
                            location: str, threshold: float = 80.0,
                            tenant_id: Optional[str] = None) -> Device:
        device = Device(
            id=str(uuid.uuid4()),
            name=name,
            device_code=device_code,
            lora_addr=lora_addr,
            location=location,
            threshold=threshold,
            status="offline",
            created_at=datetime.now(),
            tenant_id=tenant_id
        )
        self._mock_devices[device.id] = device
        logger.info(f"创建设备: {device.name} ({device.device_code}), 厂区: {tenant_id}")
        return device

    async def update_device(self, device_id: str, **kwargs) -> Optional[Device]:
        device = self._mock_devices.get(device_id)
        if not device:
            return None

        for key, value in kwargs.items():
            if hasattr(device, key):
                setattr(device, key, value)

        logger.info(f"更新设备: {device.name}")
        return device

    async def delete_device(self, device_id: str) -> bool:
        if device_id in self._mock_devices:
            del self._mock_devices[device_id]
            logger.info(f"删除设备: {device_id}")
            return True
        return False

    async def update_device_status(self, device_id: str, status: str,
                                   last_online: Optional[datetime] = None) -> bool:
        device = self._mock_devices.get(device_id)
        if not device:
            return False

        device.status = status
        if last_online:
            device.last_online = last_online
        return True

    async def get_canvas_layout(self, layout_id: Optional[str] = None,
                                 tenant_id: Optional[str] = None,
                                 visible_tenants: Optional[List[str]] = None) -> Optional[CanvasLayout]:
        layouts = list(self._mock_layouts.values())

        if visible_tenants is not None:
            if 'all' not in visible_tenants:
                layouts = [l for l in layouts if l.is_global or l.tenant_id in visible_tenants]
        elif tenant_id:
            layouts = [l for l in layouts if l.is_global or l.tenant_id == tenant_id]

        if layout_id:
            for layout in layouts:
                if layout.id == layout_id:
                    return layout
            return None

        if layouts:
            return layouts[0]

        return None

    async def save_canvas_layout(self, name: str, width: int, height: int,
                                 points: List[Dict[str, Any]],
                                 created_by: str = "system",
                                 layout_id: Optional[str] = None,
                                 background_image: Optional[str] = None,
                                 tenant_id: Optional[str] = None) -> CanvasLayout:
        now = datetime.now()

        if layout_id and layout_id in self._mock_layouts:
            layout = self._mock_layouts[layout_id]
            layout.name = name
            layout.width = width
            layout.height = height
            layout.background_image = background_image
            layout.updated_at = now
            layout.points = points
            self._mock_points[layout_id] = points
            logger.info(f"更新画布布局: {name}, 厂区: {layout.tenant_id}")
        else:
            layout_id = layout_id or str(uuid.uuid4())
            layout = CanvasLayout(
                id=layout_id,
                name=name,
                width=width,
                height=height,
                background_image=background_image,
                created_by=created_by,
                created_at=now,
                updated_at=now,
                points=points,
                tenant_id=tenant_id,
                is_global=False
            )
            self._mock_layouts[layout_id] = layout
            self._mock_points[layout_id] = points
            logger.info(f"创建画布布局: {name}, 厂区: {tenant_id}")

        return layout

    async def get_alerts(self, acknowledged: Optional[bool] = None,
                         level: Optional[str] = None,
                         limit: int = 100,
                         tenant_id: Optional[str] = None,
                         visible_tenants: Optional[List[str]] = None) -> List[Alert]:
        alerts = list(self._mock_alerts.values())

        if visible_tenants is not None and 'all' not in visible_tenants:
            device_tenants = {}
            for device in self._mock_devices.values():
                device_tenants[device.id] = device.tenant_id
            alerts = [a for a in alerts if device_tenants.get(a.device_id) in visible_tenants]
        elif tenant_id:
            device_tenants = {}
            for device in self._mock_devices.values():
                device_tenants[device.id] = device.tenant_id
            alerts = [a for a in alerts if device_tenants.get(a.device_id) == tenant_id]

        if acknowledged is not None:
            alerts = [a for a in alerts if a.acknowledged == acknowledged]

        if level:
            alerts = [a for a in alerts if a.level == level]

        alerts.sort(key=lambda a: a.timestamp, reverse=True)
        return alerts[:limit]

    async def create_alert(self, device_id: str, alert_type: str, level: str,
                           value: float, threshold: float) -> Alert:
        device = await self.get_device_by_id(device_id)
        device_name = device.name if device else "未知设备"

        alert = Alert(
            id=str(uuid.uuid4()),
            device_id=device_id,
            device_name=device_name,
            type=alert_type,
            level=level,
            value=value,
            threshold=threshold,
            timestamp=datetime.now(),
            acknowledged=False
        )

        self._mock_alerts[alert.id] = alert
        logger.warning(f"创建告警: {alert_type} - {device_name} - {value}℃")

        return alert

    async def acknowledge_alert(self, alert_id: str, user_id: str) -> Optional[Alert]:
        alert = self._mock_alerts.get(alert_id)
        if not alert:
            return None

        alert.acknowledged = True
        alert.acknowledged_by = user_id
        alert.acknowledged_at = datetime.now()

        logger.info(f"告警已确认: {alert_id} by {user_id}")
        return alert

    async def get_device_statistics(self) -> Dict[str, Any]:
        devices = list(self._mock_devices.values())
        total = len(devices)
        online = len([d for d in devices if d.status == 'online'])
        offline = len([d for d in devices if d.status == 'offline'])
        fault = len([d for d in devices if d.status == 'fault'])
        warning = len([d for d in devices if d.status == 'warning'])

        alerts = await self.get_alerts(acknowledged=False)
        unacknowledged = len(alerts)
        critical = len([a for a in alerts if a.level == 'critical'])
        warning_alerts = len([a for a in alerts if a.level == 'warning'])

        return {
            'total': total,
            'online': online,
            'offline': offline,
            'fault': fault,
            'warning': warning,
            'onlineRate': round(online / total * 100, 1) if total > 0 else 0,
            'alerts': {
                'unacknowledged': unacknowledged,
                'critical': critical,
                'warning': warning_alerts
            }
        }

    async def cache_realtime_data(self, device_id: str, data: Dict[str, Any],
                                  ttl: int = 60) -> bool:
        if not self._connected or not self._redis_client:
            return True

        try:
            key = f"realtime:{device_id}"
            await self._redis_client.hset(key, mapping=data)
            await self._redis_client.expire(key, ttl)
            return True
        except Exception as e:
            logger.error(f"缓存实时数据失败: {e}")
            return False

    async def get_cached_realtime_data(self, device_id: str) -> Optional[Dict[str, Any]]:
        if not self._connected or not self._redis_client:
            return None

        try:
            key = f"realtime:{device_id}"
            data = await self._redis_client.hgetall(key)
            return data if data else None
        except Exception as e:
            logger.error(f"获取缓存实时数据失败: {e}")
            return None

    def get_stats(self) -> Dict[str, Any]:
        return {
            'connected': self._connected,
            'has_relational_db': HAS_RELATIONAL_DB,
            'devices_count': len(self._mock_devices),
            'layouts_count': len(self._mock_layouts),
            'alerts_count': len(self._mock_alerts)
        }
