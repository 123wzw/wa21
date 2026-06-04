import logging
import asyncio
import json
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.websockets import WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from .gateway import LoRaGateway, ProtocolDecoder, ParsedSensorData
from .storage import InfluxDBClient, DataRepository
from .auth import AuthService, UserRole, TokenData

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    username: str
    password: str


class RefreshTokenRequest(BaseModel):
    refreshToken: str


class DeviceCreateRequest(BaseModel):
    name: str
    deviceCode: str
    loraAddr: str
    location: str
    threshold: float = 80.0


class DeviceUpdateRequest(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    threshold: Optional[float] = None
    status: Optional[str] = None


class CanvasLayoutRequest(BaseModel):
    name: str
    width: int
    height: int
    points: List[Dict[str, Any]]
    backgroundImage: Optional[str] = None
    layoutId: Optional[str] = None


class AlertAckRequest(BaseModel):
    userId: str


class HistoryQueryRequest(BaseModel):
    deviceId: str
    startTime: int
    endTime: Optional[int] = None
    aggregation: str = 'mean'
    window: str = '5m'


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("正在启动电力无源测温监控系统...")

    app.state.auth_service = AuthService()
    app.state.influx_client = InfluxDBClient()
    app.state.data_repo = DataRepository()
    app.state.lora_gateway = LoRaGateway(gateway_id="main_gateway")

    await app.state.influx_client.connect()

    devices = await app.state.data_repo.get_devices()
    device_mapping = [
        {
            'device_code': d.device_code,
            'device_id': d.id,
            'device_name': d.name,
            'location': d.location,
            'threshold': d.threshold
        }
        for d in devices
    ]
    app.state.lora_gateway.set_device_mapping(device_mapping)

    async def on_data_received(data):
        logger.debug(f"收到数据: {data.device_code} - {data.temperature}℃")

        try:
            await app.state.influx_client.write_temperature(
                device_id=data.device_id or 'unknown',
                device_code=data.device_code,
                location=data.location,
                temperature=data.temperature,
                signal_strength=data.signal_strength,
                battery_voltage=data.battery_voltage,
                lora_rssi=data.lora_rssi,
                lora_snr=data.lora_snr,
                timestamp=data.server_received_at
            )

            await app.state.data_repo.cache_realtime_data(
                device_id=data.device_id or data.device_code,
                data={
                    'temperature': data.temperature,
                    'signal_strength': data.signal_strength,
                    'battery_voltage': data.battery_voltage,
                    'timestamp': data.server_received_at,
                    'alert_level': data.alert_level
                }
            )

            if data.device_id:
                await app.state.data_repo.update_device_status(
                    device_id=data.device_id,
                    status='online' if data.alert_level != 'fault' else 'fault',
                    last_online=datetime.fromtimestamp(data.server_received_at / 1000)
                )

            for connection in app.state.active_connections:
                try:
                    await connection.send_json({
                        'type': 'temperature',
                        'data': {
                            'deviceId': data.device_id,
                            'deviceCode': data.device_code,
                            'deviceName': data.device_name,
                            'temperature': data.temperature,
                            'timestamp': data.server_received_at,
                            'alertLevel': data.alert_level,
                            'batteryVoltage': data.battery_voltage,
                            'signalStrength': data.signal_strength
                        }
                    })
                except Exception as e:
                    logger.debug(f"WebSocket 发送失败: {e}")

        except Exception as e:
            logger.error(f"数据处理失败: {e}")

    async def on_alert_triggered(data):
        logger.warning(f"告警触发: {data.device_name} - {data.alert_level} - {data.temperature}℃")

        if data.device_id:
            alert_type = 'over_temp'
            if data.temperature >= data.threshold:
                level = 'critical' if data.temperature >= data.threshold + 5 else 'warning'
            else:
                level = 'warning'
                alert_type = 'battery_low' if data.status.get('low_battery') else 'communication_error'

            await app.state.data_repo.create_alert(
                device_id=data.device_id,
                alert_type=alert_type,
                level=level,
                value=data.temperature,
                threshold=data.threshold
            )

    app.state.lora_gateway.register_data_callback(on_data_received)
    app.state.lora_gateway.register_alert_callback(on_alert_triggered)

    await app.state.lora_gateway.start()

    app.state.active_connections: List[WebSocket] = []

    app.state.simulation_task = asyncio.create_task(
        run_simulation(app.state.lora_gateway, app.state.data_repo)
    )

    logger.info("电力无源测温监控系统启动完成")
    logger.info(f"默认用户: admin/admin123, engineer/engineer123, viewer/viewer123")

    yield

    logger.info("正在关闭系统...")

    if hasattr(app.state, 'simulation_task'):
        app.state.simulation_task.cancel()

    await app.state.lora_gateway.stop()
    await app.state.influx_client.flush_buffer()
    await app.state.influx_client.disconnect()
    await app.state.data_repo.close()

    logger.info("系统已关闭")


async def run_simulation(gateway: LoRaGateway, data_repo: DataRepository):
    logger.info("数据模拟已启动")

    try:
        while True:
            devices = await data_repo.get_devices()
            online_devices = [d for d in devices if d.status != 'offline']

            for device in online_devices:
                try:
                    import random
                    base_temp = 65 + random.random() * 15

                    if device.status == 'warning':
                        base_temp = device.threshold + random.random() * 3

                    temp = round(base_temp + random.uniform(-1, 1), 2)
                    battery = 3600 + random.randint(0, 400)
                    signal = random.randint(-95, -60)
                    rssi = random.randint(-110, -70)
                    snr = round(random.uniform(-5, 10), 1)

                    device_code_bytes = bytes.fromhex(device.lora_addr.replace(':', ''))
                    if len(device_code_bytes) < 6:
                        device_code_bytes = device_code_bytes + b'\x00' * (6 - len(device_code_bytes))

                    temp_raw = int(temp * 100) & 0xFFFF
                    temp_bytes = bytes([temp_raw & 0xFF, (temp_raw >> 8) & 0xFF])

                    status_byte = 0x00
                    if battery < 3400:
                        status_byte |= 0x01
                    if temp > device.threshold + 10:
                        status_byte |= 0x02

                    battery_bytes = bytes([battery & 0xFF, (battery >> 8) & 0xFF])
                    signal_byte = bytes([signal & 0xFF])

                    frame = bytearray()
                    frame.append(0x68)
                    frame.append(0x68)
                    frame.extend(device_code_bytes[:6])
                    frame.append(0x11)
                    frame.append(0x07)
                    frame.extend(temp_bytes)
                    frame.append(status_byte)
                    frame.extend(battery_bytes)
                    frame.extend(signal_byte)

                    checksum = sum(frame[2:]) & 0xFF
                    frame.append(checksum)
                    frame.append(0x16)

                    hex_payload = frame.hex()

                    packet = {
                        'timestamp': int(datetime.now().timestamp() * 1000),
                        'dev_addr': device.lora_addr,
                        'f_port': 1,
                        'f_cnt': random.randint(1, 10000),
                        'payload': hex_payload,
                        'rssi': rssi,
                        'snr': snr
                    }

                    await gateway.receive_packet(packet)

                except Exception as e:
                    logger.debug(f"模拟数据生成失败: {e}")

            await asyncio.sleep(3)

    except asyncio.CancelledError:
        logger.info("数据模拟已停止")
    except Exception as e:
        logger.error(f"数据模拟异常: {e}")


app = FastAPI(
    title="电力无源测温监控系统 API",
    description="基于电力国标通信协议的无源测温监控系统后端服务",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TenantContext:
    def __init__(self, token_data: TokenData):
        self.user_id = token_data.user_id
        self.username = token_data.username
        self.role = token_data.role
        self.is_global_admin = token_data.is_global_admin
        self.tenant_id = token_data.tenant_id
        self.tenant_roles = token_data.tenant_roles
        self.current_tenant = token_data.current_tenant

    def can_access_tenant(self, tenant_id: str) -> bool:
        if self.is_global_admin:
            return True
        return tenant_id in self.tenant_roles

    def get_role_for_tenant(self, tenant_id: str) -> Optional[UserRole]:
        if self.is_global_admin:
            return UserRole.ADMIN
        role_str = self.tenant_roles.get(tenant_id)
        return UserRole(role_str) if role_str else None

    def get_visible_tenants(self) -> List[str]:
        if self.is_global_admin:
            return ['tenant_001', 'tenant_002', 'tenant_003']
        return list(self.tenant_roles.keys())

    def to_dict(self) -> Dict[str, Any]:
        return {
            'userId': self.user_id,
            'username': self.username,
            'role': self.role,
            'isGlobalAdmin': self.is_global_admin,
            'tenantId': self.tenant_id,
            'tenantRoles': self.tenant_roles,
            'currentTenant': self.current_tenant.to_dict() if self.current_tenant else None,
            'visibleTenants': self.get_visible_tenants()
        }


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    auth_service: AuthService = Depends(lambda: app.state.auth_service)
) -> Optional[TenantContext]:
    if not credentials:
        return None

    token = credentials.credentials
    token_data = await auth_service.validate_token(token)

    if not token_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的认证令牌"
        )

    return TenantContext(token_data)


async def require_tenant(
    context: Optional[TenantContext] = Depends(get_current_user),
    tenant_id_header: Optional[str] = None
) -> str:
    if not context:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未授权"
        )

    target_tenant = tenant_id_header or context.tenant_id

    if not target_tenant and not context.is_global_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="缺少厂区上下文"
        )

    if target_tenant and not context.can_access_tenant(target_tenant):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"无权访问厂区: {target_tenant}"
        )

    return target_tenant or 'all'


@app.get("/api/health")
async def health_check():
    return {
        'status': 'ok',
        'timestamp': int(datetime.now().timestamp() * 1000),
        'version': '1.0.0'
    }


@app.post("/api/auth/login")
async def login(
    request: LoginRequest,
    auth_service: AuthService = Depends(lambda: app.state.auth_service)
):
    result = await auth_service.login(request.username, request.password)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误"
        )
    return result


@app.post("/api/auth/logout")
async def logout(
    current_user: TokenData = Depends(get_current_user),
    auth_service: AuthService = Depends(lambda: app.state.auth_service)
):
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未授权"
        )
    return {'success': True}


@app.post("/api/auth/refresh")
async def refresh_token(
    request: RefreshTokenRequest,
    auth_service: AuthService = Depends(lambda: app.state.auth_service)
):
    result = await auth_service.refresh_token(request.refreshToken)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的刷新令牌"
        )
    return result


@app.get("/api/devices")
async def get_devices(
    status: Optional[str] = None,
    search: Optional[str] = None,
    current_user: TenantContext = Depends(get_current_user),
    data_repo: DataRepository = Depends(lambda: app.state.data_repo)
):
    visible_tenants = current_user.get_visible_tenants()
    devices = await data_repo.get_devices(
        status=status,
        search=search,
        visible_tenants=visible_tenants
    )
    return [d.to_dict() for d in devices]


@app.post("/api/devices")
async def create_device(
    request: DeviceCreateRequest,
    current_user: TenantContext = Depends(get_current_user),
    auth_service: AuthService = Depends(lambda: app.state.auth_service),
    data_repo: DataRepository = Depends(lambda: app.state.data_repo),
    lora_gateway: LoRaGateway = Depends(lambda: app.state.lora_gateway)
):
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未授权"
        )

    tenant_id = current_user.tenant_id
    if not tenant_id and not current_user.is_global_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="缺少厂区上下文"
        )

    role = current_user.get_role_for_tenant(tenant_id) if tenant_id else UserRole.ADMIN
    if not role or role not in [UserRole.ADMIN, UserRole.ENGINEER]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="权限不足"
        )

    device = await data_repo.create_device(
        name=request.name,
        device_code=request.deviceCode,
        lora_addr=request.loraAddr,
        location=request.location,
        threshold=request.threshold,
        tenant_id=tenant_id
    )

    lora_gateway.add_device(request.deviceCode, {
        'device_id': device.id,
        'device_name': device.name,
        'location': device.location,
        'threshold': device.threshold
    })

    return device.to_dict()


@app.put("/api/devices/{device_id}")
async def update_device(
    device_id: str,
    request: DeviceUpdateRequest,
    current_user: TenantContext = Depends(get_current_user),
    data_repo: DataRepository = Depends(lambda: app.state.data_repo)
):
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未授权"
        )

    device = await data_repo.get_device_by_id(device_id, current_user.get_visible_tenants())
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="设备不存在或无权限访问"
        )

    tenant_id = device.tenant_id
    role = current_user.get_role_for_tenant(tenant_id) if tenant_id else UserRole.ADMIN
    if not role or role not in [UserRole.ADMIN, UserRole.ENGINEER]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="权限不足"
        )

    update_data = {}
    if request.name:
        update_data['name'] = request.name
    if request.location:
        update_data['location'] = request.location
    if request.threshold is not None:
        update_data['threshold'] = request.threshold
    if request.status:
        update_data['status'] = request.status

    device = await data_repo.update_device(device_id, **update_data)
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="设备不存在"
        )

    return device.to_dict()


@app.delete("/api/devices/{device_id}")
async def delete_device(
    device_id: str,
    current_user: TenantContext = Depends(get_current_user),
    data_repo: DataRepository = Depends(lambda: app.state.data_repo)
):
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未授权"
        )

    device = await data_repo.get_device_by_id(device_id, current_user.get_visible_tenants())
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="设备不存在或无权限访问"
        )

    role = current_user.get_role_for_tenant(device.tenant_id) if device.tenant_id else UserRole.ADMIN
    if not role or role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="权限不足"
        )

    success = await data_repo.delete_device(device_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="设备不存在"
        )

    return {'success': True}


@app.get("/api/devices/statistics")
async def get_device_statistics(
    current_user: TenantContext = Depends(get_current_user),
    data_repo: DataRepository = Depends(lambda: app.state.data_repo)
):
    visible_tenants = current_user.get_visible_tenants()
    devices = await data_repo.get_devices(visible_tenants=visible_tenants)
    total = len(devices)
    online = len([d for d in devices if d.status == 'online'])
    offline = len([d for d in devices if d.status == 'offline'])
    fault = len([d for d in devices if d.status == 'fault'])
    warning = len([d for d in devices if d.status == 'warning'])

    alerts = await data_repo.get_alerts(acknowledged=False, visible_tenants=visible_tenants)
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


@app.get("/api/canvas/layout")
async def get_canvas_layout(
    layout_id: Optional[str] = None,
    current_user: TenantContext = Depends(get_current_user),
    data_repo: DataRepository = Depends(lambda: app.state.data_repo)
):
    visible_tenants = current_user.get_visible_tenants()
    layout = await data_repo.get_canvas_layout(
        layout_id=layout_id,
        visible_tenants=visible_tenants
    )
    if not layout:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="画布布局不存在或无权限访问"
        )
    return layout.to_dict()


@app.post("/api/canvas/layout")
async def save_canvas_layout(
    request: CanvasLayoutRequest,
    current_user: TenantContext = Depends(get_current_user),
    data_repo: DataRepository = Depends(lambda: app.state.data_repo)
):
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未授权"
        )

    tenant_id = current_user.tenant_id
    if not tenant_id and not current_user.is_global_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="缺少厂区上下文"
        )

    role = current_user.get_role_for_tenant(tenant_id) if tenant_id else UserRole.ADMIN
    if not role or role not in [UserRole.ADMIN, UserRole.ENGINEER]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="权限不足"
        )

    layout = await data_repo.save_canvas_layout(
        name=request.name,
        width=request.width,
        height=request.height,
        points=request.points,
        created_by=current_user.user_id,
        layout_id=request.layoutId,
        background_image=request.backgroundImage,
        tenant_id=tenant_id
    )

    return layout.to_dict()


@app.get("/api/temperature/realtime")
async def get_realtime_temperature(
    device_ids: Optional[str] = None,
    current_user: TenantContext = Depends(get_current_user),
    data_repo: DataRepository = Depends(lambda: app.state.data_repo),
    influx_client: InfluxDBClient = Depends(lambda: app.state.influx_client)
):
    visible_tenants = current_user.get_visible_tenants()

    if device_ids:
        device_id_list = device_ids.split(',')
        devices = await data_repo.get_devices(visible_tenants=visible_tenants)
        visible_device_ids = {d.id for d in devices}
        device_id_list = [d for d in device_id_list if d in visible_device_ids]
    else:
        devices = await data_repo.get_devices(visible_tenants=visible_tenants)
        device_id_list = [d.id for d in devices]

    result = {}
    for device_id in device_id_list:
        cached = await data_repo.get_cached_realtime_data(device_id)
        if cached:
            result[device_id] = {
                'temperature': float(cached.get('temperature', 0)),
                'signalStrength': int(cached.get('signal_strength', 0)),
                'batteryVoltage': int(cached.get('battery_voltage', 0)),
                'timestamp': int(cached.get('timestamp', 0)),
                'alertLevel': cached.get('alert_level', 'normal')
            }

    if not result:
        history = await influx_client.query_realtime(device_id_list)
        for device_id, data in history.items():
            if data:
                latest = data[-1]
                result[device_id] = {
                    'temperature': latest.get('value', 0),
                    'timestamp': latest.get('time'),
                    'alertLevel': 'normal'
                }

    return result


@app.post("/api/temperature/history")
async def get_temperature_history(
    request: HistoryQueryRequest,
    current_user: TokenData = Depends(get_current_user),
    influx_client: InfluxDBClient = Depends(lambda: app.state.influx_client)
):
    start_time = datetime.fromtimestamp(request.startTime / 1000)
    end_time = datetime.fromtimestamp(request.endTime / 1000) if request.endTime else None

    data = await influx_client.query_temperature(
        device_id=request.deviceId,
        start_time=start_time,
        end_time=end_time,
        aggregation=request.aggregation,
        window=request.window
    )

    return data


@app.post("/api/auth/switch-tenant")
async def switch_tenant(
    request: Dict[str, Any],
    current_user: TenantContext = Depends(get_current_user),
    auth_service: AuthService = Depends(lambda: app.state.auth_service)
):
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未授权"
        )

    tenant_id = request.get('tenantId')
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="缺少厂区ID"
        )

    if not current_user.can_access_tenant(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"无权访问厂区: {tenant_id}"
        )

    tenant_info = auth_service.switch_tenant(current_user.user_id, tenant_id)
    if not tenant_info:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="切换厂区失败"
        )

    user = await auth_service.get_user_by_id(current_user.user_id)
    if user:
        user.tenant_id = tenant_id
        new_token = auth_service._create_token(user, "access")
        return {
            'success': True,
            'accessToken': new_token,
            'currentTenant': tenant_info.to_dict(),
            'tenantId': tenant_id
        }

    return {'success': True, 'tenantId': tenant_id}


@app.get("/api/auth/tenants")
async def get_user_tenants(
    current_user: TenantContext = Depends(get_current_user),
    auth_service: AuthService = Depends(lambda: app.state.auth_service)
):
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未授权"
        )

    tenants = auth_service.get_user_tenants(current_user.user_id)
    return {
        'tenants': [t.to_dict() for t in tenants],
        'currentTenant': current_user.current_tenant.to_dict() if current_user.current_tenant else None
    }


@app.get("/api/gateway/statistics")
async def get_gateway_statistics(
    current_user: TenantContext = Depends(get_current_user),
    lora_gateway: LoRaGateway = Depends(lambda: app.state.lora_gateway),
    influx_client: InfluxDBClient = Depends(lambda: app.state.influx_client)
):
    if not current_user or not current_user.is_global_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅全局管理员可访问"
        )

    gateway_stats = lora_gateway.get_stats()
    influx_stats = influx_client.get_stats()

    return {
        'gateway': gateway_stats,
        'influxdb': influx_stats,
        'timestamp': int(datetime.now().timestamp() * 1000)
    }


@app.post("/api/gateway/decode")
async def decode_packet(
    request: Dict[str, Any],
    current_user: TenantContext = Depends(get_current_user),
    lora_gateway: LoRaGateway = Depends(lambda: app.state.lora_gateway)
):
    if not current_user or not current_user.is_global_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅全局管理员可访问"
        )
    hex_payload = request.get('payload', '')
    if not hex_payload:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="缺少 payload 参数"
        )

    try:
        decoded = lora_gateway.decoder.parse_hex(hex_payload)
        return {
            'success': True,
            'count': len(decoded),
            'data': [d.to_dict() for d in decoded]
        }
    except Exception as e:
        return {
            'success': False,
            'error': str(e)
        }


@app.get("/api/alerts")
async def get_alerts(
    acknowledged: Optional[bool] = None,
    level: Optional[str] = None,
    limit: int = 100,
    current_user: TenantContext = Depends(get_current_user),
    data_repo: DataRepository = Depends(lambda: app.state.data_repo)
):
    visible_tenants = current_user.get_visible_tenants()
    alerts = await data_repo.get_alerts(
        acknowledged=acknowledged,
        level=level,
        limit=limit,
        visible_tenants=visible_tenants
    )
    return [a.to_dict() for a in alerts]


@app.post("/api/alerts/{alert_id}/ack")
async def acknowledge_alert(
    alert_id: str,
    request: AlertAckRequest,
    current_user: TenantContext = Depends(get_current_user),
    data_repo: DataRepository = Depends(lambda: app.state.data_repo)
):
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未授权"
        )

    visible_tenants = current_user.get_visible_tenants()
    alerts = await data_repo.get_alerts(visible_tenants=visible_tenants)
    alert = next((a for a in alerts if a.id == alert_id), None)

    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="告警不存在或无权限访问"
        )

    device = await data_repo.get_device_by_id(alert.device_id, visible_tenants)
    if not device:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权限操作此告警"
        )

    role = current_user.get_role_for_tenant(device.tenant_id) if device.tenant_id else UserRole.ADMIN
    if not role or role not in [UserRole.ADMIN, UserRole.ENGINEER]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="权限不足"
        )

    alert = await data_repo.acknowledge_alert(alert_id, request.userId)
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="告警不存在"
        )

    return alert.to_dict()


@app.websocket("/ws/realtime")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    app.state.active_connections.append(websocket)

    logger.info(f"WebSocket 连接已建立，当前连接数: {len(app.state.active_connections)}")

    try:
        devices = await app.state.data_repo.get_devices()
        device_data = []
        for device in devices:
            cached = await app.state.data_repo.get_cached_realtime_data(device.id)
            if cached:
                device_data.append({
                    'deviceId': device.id,
                    'deviceCode': device.device_code,
                    'deviceName': device.name,
                    'temperature': float(cached.get('temperature', 0)),
                    'timestamp': int(cached.get('timestamp', 0)),
                    'alertLevel': cached.get('alert_level', 'normal'),
                    'status': device.status
                })

        await websocket.send_json({
            'type': 'initial',
            'data': device_data
        })

        while True:
            try:
                data = await asyncio.wait_for(websocket.receive_text(), timeout=30)
                message = json.loads(data)
                logger.debug(f"收到 WebSocket 消息: {message.get('type')}")
            except asyncio.TimeoutError:
                await websocket.send_json({'type': 'ping'})
            except WebSocketDisconnect:
                break
            except Exception as e:
                logger.debug(f"WebSocket 接收异常: {e}")
                break

    except WebSocketDisconnect:
        logger.info("WebSocket 连接已断开")
    finally:
        if websocket in app.state.active_connections:
            app.state.active_connections.remove(websocket)
        logger.info(f"WebSocket 连接已关闭，当前连接数: {len(app.state.active_connections)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
