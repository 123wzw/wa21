import asyncio
import logging
import json
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Callable
from datetime import datetime
from collections import deque

from .protocol_decoder import ProtocolDecoder, ParsedSensorData

logger = logging.getLogger(__name__)


@dataclass
class LoRaPacket:
    timestamp: int
    dev_addr: str
    f_port: int
    f_cnt: int
    payload: str
    rssi: int
    snr: float
    gateway_id: str = "default_gateway"


@dataclass
class GatewayStats:
    gateway_id: str
    packets_received: int = 0
    packets_parsed: int = 0
    packets_dropped: int = 0
    bytes_processed: int = 0
    devices_seen: Dict[str, int] = field(default_factory=dict)
    start_time: datetime = field(default_factory=datetime.now)
    last_packet_time: Optional[datetime] = None


@dataclass
class TransformedData:
    device_code: str
    device_id: Optional[str]
    device_name: str
    location: str
    temperature: float
    threshold: float
    status: Dict[str, bool]
    status_code: int
    battery_voltage: int
    signal_strength: int
    lora_rssi: int
    lora_snr: float
    dev_addr: str
    raw_frame: str
    sensor_timestamp: int
    gateway_received_at: int
    server_received_at: int
    alert_level: str


class LoRaGateway:
    def __init__(self, gateway_id: str = "default_gateway"):
        self.gateway_id = gateway_id
        self.decoder = ProtocolDecoder()
        self.stats = GatewayStats(gateway_id=gateway_id)
        self.device_mapping: Dict[str, Dict[str, Any]] = {}
        self.data_callbacks: List[Callable[[TransformedData], None]] = []
        self.alert_callbacks: List[Callable[[TransformedData], None]] = []
        self.packet_queue: deque = deque(maxlen=10000)
        self.processed_data: deque = deque(maxlen=10000)
        self._running = False
        self._process_task: Optional[asyncio.Task] = None

    def set_device_mapping(self, devices: List[Dict[str, Any]]):
        self.device_mapping.clear()
        for device in devices:
            self.device_mapping[device['device_code']] = device
        logger.info(f"已加载 {len(devices)} 个设备映射")

    def add_device(self, device_code: str, device_info: Dict[str, Any]):
        self.device_mapping[device_code] = device_info

    def register_data_callback(self, callback: Callable[[TransformedData], None]):
        self.data_callbacks.append(callback)

    def register_alert_callback(self, callback: Callable[[TransformedData], None]):
        self.alert_callbacks.append(callback)

    async def start(self):
        self._running = True
        self._process_task = asyncio.create_task(self._process_loop())
        logger.info(f"LoRa 网关 {self.gateway_id} 已启动")

    async def stop(self):
        self._running = False
        if self._process_task:
            self._process_task.cancel()
            try:
                await self._process_task
            except asyncio.CancelledError:
                pass
        logger.info(f"LoRa 网关 {self.gateway_id} 已停止")

    async def _process_loop(self):
        while self._running:
            try:
                await asyncio.sleep(0.01)
            except asyncio.CancelledError:
                break

    def receive_packet(self, packet: LoRaPacket) -> List[TransformedData]:
        self.stats.packets_received += 1
        self.stats.last_packet_time = datetime.now()
        self.stats.bytes_processed += len(packet.payload) // 2
        self.packet_queue.append(packet)

        if packet.dev_addr not in self.stats.devices_seen:
            self.stats.devices_seen[packet.dev_addr] = 0
        self.stats.devices_seen[packet.dev_addr] += 1

        parsed_list = self.decoder.parse_hex(packet.payload)
        transformed_list = []

        for parsed in parsed_list:
            transformed = self._transform_data(parsed, packet)
            if transformed:
                self.stats.packets_parsed += 1
                transformed_list.append(transformed)
                self.processed_data.append(transformed)

                for callback in self.data_callbacks:
                    try:
                        callback(transformed)
                    except Exception as e:
                        logger.error(f"数据回调执行失败: {e}")

                if transformed.alert_level in ('warning', 'critical'):
                    for callback in self.alert_callbacks:
                        try:
                            callback(transformed)
                        except Exception as e:
                            logger.error(f"告警回调执行失败: {e}")
            else:
                self.stats.packets_dropped += 1

        if not parsed_list:
            self.stats.packets_dropped += 1

        return transformed_list

    def receive_raw(self, payload_hex: str, dev_addr: str, rssi: int = -70,
                    snr: float = 8.0, f_port: int = 1, f_cnt: int = 0) -> List[TransformedData]:
        packet = LoRaPacket(
            timestamp=int(datetime.now().timestamp() * 1000),
            dev_addr=dev_addr,
            f_port=f_port,
            f_cnt=f_cnt,
            payload=payload_hex,
            rssi=rssi,
            snr=snr,
            gateway_id=self.gateway_id
        )
        return self.receive_packet(packet)

    def _transform_data(self, parsed: ParsedSensorData,
                        packet: LoRaPacket) -> Optional[TransformedData]:
        device_info = self.device_mapping.get(parsed.device_code)

        if not device_info:
            logger.warning(f"未知设备: {parsed.device_code}")
            device_info = {
                'id': None,
                'name': '未知设备',
                'location': '',
                'threshold': 80.0
            }

        alert_level = self._calculate_alert_level(
            parsed.temperature,
            device_info.get('threshold', 80.0)
        )

        return TransformedData(
            device_code=parsed.device_code,
            device_id=device_info.get('id'),
            device_name=device_info.get('name', '未知设备'),
            location=device_info.get('location', ''),
            temperature=parsed.temperature,
            threshold=device_info.get('threshold', 80.0),
            status=parsed.status,
            status_code=parsed.status_code,
            battery_voltage=parsed.battery_voltage,
            signal_strength=parsed.signal_strength,
            lora_rssi=packet.rssi,
            lora_snr=packet.snr,
            dev_addr=packet.dev_addr,
            raw_frame=parsed.raw_frame,
            sensor_timestamp=parsed.timestamp,
            gateway_received_at=packet.timestamp,
            server_received_at=int(datetime.now().timestamp() * 1000),
            alert_level=alert_level
        )

    @staticmethod
    def _calculate_alert_level(temperature: float, threshold: float) -> str:
        if temperature >= threshold:
            return 'critical'
        if temperature >= threshold * 0.9:
            return 'warning'
        return 'normal'

    def get_stats(self) -> Dict[str, Any]:
        decoder_stats = self.decoder.get_stats()
        return {
            'gateway_id': self.gateway_id,
            'packets_received': self.stats.packets_received,
            'packets_parsed': self.stats.packets_parsed,
            'packets_dropped': self.stats.packets_dropped,
            'bytes_processed': self.stats.bytes_processed,
            'unique_devices': len(self.stats.devices_seen),
            'decoder_total': decoder_stats.total_packets,
            'decoder_valid': decoder_stats.valid_packets,
            'decoder_invalid': decoder_stats.invalid_packets,
            'decoder_checksum_errors': decoder_stats.checksum_errors,
            'uptime_seconds': int((datetime.now() - self.stats.start_time).total_seconds()),
            'last_packet_time': self.stats.last_packet_time.isoformat() if self.stats.last_packet_time else None,
            'start_time': self.stats.start_time.isoformat()
        }

    def get_recent_packets(self, count: int = 100) -> List[Dict[str, Any]]:
        recent = list(self.processed_data)[-count:]
        return [self._data_to_dict(d) for d in recent]

    def get_alerts(self, count: int = 50) -> List[Dict[str, Any]]:
        alerts = [d for d in self.processed_data if d.alert_level != 'normal']
        return [self._data_to_dict(d) for d in alerts[-count:]]

    def get_device_data(self, device_code: str, count: int = 100) -> List[Dict[str, Any]]:
        device_data = [d for d in self.processed_data if d.device_code == device_code]
        return [self._data_to_dict(d) for d in device_data[-count:]]

    @staticmethod
    def _data_to_dict(data: TransformedData) -> Dict[str, Any]:
        return {
            'device_code': data.device_code,
            'device_id': data.device_id,
            'device_name': data.device_name,
            'location': data.location,
            'temperature': data.temperature,
            'threshold': data.threshold,
            'status': data.status,
            'status_code': data.status_code,
            'battery_voltage': data.battery_voltage,
            'signal_strength': data.signal_strength,
            'lora_rssi': data.lora_rssi,
            'lora_snr': data.lora_snr,
            'alert_level': data.alert_level,
            'timestamp': data.server_received_at,
            'raw_frame': data.raw_frame
        }

    def to_influx_format(self, data: TransformedData) -> Optional[Dict[str, Any]]:
        if not data.device_id:
            return None
        return {
            'measurement': 'temperature',
            'tags': {
                'device_id': data.device_id,
                'device_code': data.device_code,
                'location': data.location
            },
            'fields': {
                'temperature': data.temperature,
                'signal_strength': data.signal_strength,
                'battery_voltage': data.battery_voltage,
                'lora_rssi': data.lora_rssi,
                'lora_snr': data.lora_snr
            },
            'timestamp': data.sensor_timestamp
        }

    def to_websocket_format(self, data_list: List[TransformedData]) -> str:
        return json.dumps({
            'type': 'temperature_update',
            'data': [self._data_to_dict(d) for d in data_list],
            'timestamp': int(datetime.now().timestamp() * 1000)
        })

    def reset_stats(self):
        self.stats = GatewayStats(gateway_id=self.gateway_id)
        self.decoder.reset_stats()
        self.packet_queue.clear()
        self.processed_data.clear()
        logger.info("网关统计已重置")

    def get_online_devices(self, timeout_seconds: int = 300) -> List[str]:
        cutoff = datetime.now().timestamp() - timeout_seconds
        online = []
        for data in reversed(self.processed_data):
            if data.server_received_at / 1000 >= cutoff:
                if data.device_code not in online:
                    online.append(data.device_code)
        return online

    async def simulate_data(self, device_codes: List[str], interval: float = 3.0):
        import random

        base_temp = {code: 60.0 + random.random() * 20 for code in device_codes}

        while self._running:
            for device_code in device_codes:
                temp_change = (random.random() - 0.5) * 2
                temp = max(20, min(100, base_temp[device_code] + temp_change))
                base_temp[device_code] = temp

                temp_int = int(temp * 100)
                temp_bytes = temp_int.to_bytes(2, 'little', signed=True)

                status_byte = 0x00
                if temp > 80:
                    status_byte |= 0x08
                if random.random() < 0.01:
                    status_byte |= 0x01

                battery = int(3500 + random.random() * 300)
                battery_bytes = battery.to_bytes(2, 'little')

                addr_bytes = bytes.fromhex(device_code)[::-1]
                rssi = int(-60 - random.random() * 40)

                frame = bytearray()
                frame.append(0x68)
                frame.append(0x68)
                frame.extend(addr_bytes)
                frame.append(0x11)
                frame.append(0x07)
                frame.extend(temp_bytes)
                frame.append(status_byte)
                frame.extend(battery_bytes)
                frame.append(rssi + 256)

                checksum = sum(frame) & 0xFF
                frame.append(checksum)
                frame.append(0x16)

                payload_hex = frame.hex()
                self.receive_raw(
                    payload_hex=payload_hex,
                    dev_addr=device_code[-8:],
                    rssi=rssi,
                    snr=8.0 + random.random() * 4
                )

            await asyncio.sleep(interval)
