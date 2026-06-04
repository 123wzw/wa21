import logging
import asyncio
from typing import List, Dict, Any, Optional, Union
from datetime import datetime, timedelta
from dataclasses import dataclass

logger = logging.getLogger(__name__)

try:
    from influxdb_client import InfluxDBClient as OfficialClient
    from influxdb_client.client.write_api import SYNCHRONOUS, ASYNCHRONOUS
    from influxdb_client.domain import WritePrecision
    HAS_INFLUXDB = True
except ImportError:
    HAS_INFLUXDB = False
    logger.warning("未安装 influxdb-client，将使用模拟模式")


@dataclass
class InfluxConfig:
    url: str = "http://localhost:8086"
    token: str = "my-token"
    org: str = "power-monitor"
    bucket: str = "temperature_data"
    timeout: int = 30


@dataclass
class TemperaturePoint:
    measurement: str
    tags: Dict[str, str]
    fields: Dict[str, Union[int, float, str, bool]]
    timestamp: Optional[int] = None


class InfluxDBClient:
    def __init__(self, config: Optional[InfluxConfig] = None):
        self.config = config or InfluxConfig()
        self._client = None
        self._write_api = None
        self._query_api = None
        self._connected = False
        self._buffer: List[TemperaturePoint] = []
        self._buffer_size = 1000
        self._stats = {
            'points_written': 0,
            'points_dropped': 0,
            'queries_executed': 0,
            'write_errors': 0,
            'query_errors': 0
        }

        if HAS_INFLUXDB:
            self._init_client()

    def _init_client(self):
        try:
            self._client = OfficialClient(
                url=self.config.url,
                token=self.config.token,
                org=self.config.org,
                timeout=self.config.timeout * 1000
            )
            self._write_api = self._client.write_api(write_options=SYNCHRONOUS)
            self._query_api = self._client.query_api()
            self._connected = True
            logger.info(f"InfluxDB 客户端已初始化，连接到 {self.config.url}")
        except Exception as e:
            logger.error(f"InfluxDB 客户端初始化失败: {e}")
            self._connected = False

    async def connect(self) -> bool:
        if not HAS_INFLUXDB:
            logger.warning("InfluxDB 客户端不可用，使用模拟模式")
            self._connected = True
            return True

        try:
            if self._client.ping():
                self._connected = True
                logger.info("已连接到 InfluxDB")
                return True
        except Exception as e:
            logger.error(f"连接 InfluxDB 失败: {e}")
            self._connected = False
        return False

    async def disconnect(self):
        if self._buffer:
            await self.flush_buffer()

        if self._client:
            try:
                self._client.close()
            except Exception as e:
                logger.error(f"关闭 InfluxDB 连接失败: {e}")

        self._connected = False
        logger.info("InfluxDB 连接已关闭")

    def _validate_tags(self, tags: Dict[str, str]) -> Dict[str, str]:
        validated = {}
        for k, v in tags.items():
            if v is not None and str(v).strip():
                validated[str(k)] = str(v).strip()
            else:
                validated[str(k)] = 'unknown'
        return validated

    def _validate_fields(self, fields: Dict[str, Any]) -> Dict[str, Any]:
        validated = {}
        for k, v in fields.items():
            if v is None:
                continue
            try:
                if isinstance(v, (int, float)):
                    if isinstance(v, bool):
                        validated[str(k)] = bool(v)
                    else:
                        validated[str(k)] = float(v) if isinstance(v, float) else int(v)
                elif isinstance(v, str):
                    if v.strip():
                        validated[str(k)] = v.strip()
                elif isinstance(v, bool):
                    validated[str(k)] = v
            except (ValueError, TypeError):
                continue
        return validated

    def _create_point(self, measurement: str, tags: Dict[str, str],
                      fields: Dict[str, Any], timestamp: Optional[int] = None) -> Optional[TemperaturePoint]:
        if not measurement:
            logger.warning("测量值不能为空")
            return None

        validated_tags = self._validate_tags(tags)
        validated_fields = self._validate_fields(fields)

        if not validated_fields:
            logger.warning(f"字段全部为空，跳写入: {measurement}")
            return None

        return TemperaturePoint(
            measurement=measurement,
            tags=validated_tags,
            fields=validated_fields,
            timestamp=timestamp
        )

    async def write_point(self, measurement: str, tags: Dict[str, str],
                       fields: Dict[str, Any], timestamp: Optional[int] = None) -> bool:
        point = self._create_point(measurement, tags, fields, timestamp)
        if not point:
            return False
        return await self._write_internal(point)

    async def write_points(self, points: List[Dict[str, Any]]) -> int:
        count = 0
        for point_data in points:
            point = self._create_point(
                measurement=point_data.get('measurement', 'temperature'),
                tags=point_data.get('tags', {}),
                fields=point_data.get('fields', {}),
                timestamp=point_data.get('timestamp')
            )
            if point and await self._write_internal(point):
                count += 1
        return count

    async def write_temperature(self, device_id: str, device_code: str, location: str,
                             temperature: float, signal_strength: int,
                             battery_voltage: int, lora_rssi: int = 0,
                             lora_snr: float = 0.0, timestamp: Optional[int] = None) -> bool:
        try:
            temp_float = float(temperature)
            if not (-50 <= temp_float <= 300):
                logger.warning(f"温度值超出有效范围: {temp_float}")
                temp_float = max(-50, min(300, temp_float))
        except (ValueError, TypeError):
            logger.warning(f"无效的温度值: {temperature}")
            return False

        try:
            signal_int = int(signal_strength)
        except (ValueError, TypeError):
            signal_int = -100

        try:
            battery_int = int(battery_voltage)
            if battery_int < 0:
                battery_int = 0
        except (ValueError, TypeError):
            battery_int = 0

        try:
            rssi_int = int(lora_rssi)
        except (ValueError, TypeError):
            rssi_int = 0

        try:
            snr_float = float(lora_snr)
        except (ValueError, TypeError):
            snr_float = 0.0

        point = self._create_point(
            measurement='temperature',
            tags={
                'device_id': device_id,
                'device_code': device_code,
                'location': location
            },
            fields={
                'temperature': temp_float,
                'signal_strength': signal_int,
                'battery_voltage': battery_int,
                'lora_rssi': rssi_int,
                'lora_snr': snr_float
            },
            timestamp=timestamp
        )

        if not point:
            logger.warning(f"温度数据点创建失败: device_id={device_id}")
            return False

        return await self._write_internal(point)

    async def _write_internal(self, point: TemperaturePoint) -> bool:
        self._buffer.append(point)

        if len(self._buffer) >= self._buffer_size:
            await self.flush_buffer()
            return True

        if self._connected and HAS_INFLUXDB:
            try:
                await self._flush_to_influx([point])
                self._stats['points_written'] += 1
                return True
            except Exception as e:
                logger.error(f"写入 InfluxDB 失败: {e}")
                self._stats['write_errors'] += 1
                return False
        else:
            self._stats['points_written'] += 1
            return True

    async def flush_buffer(self) -> int:
        if not self._buffer:
            return 0

        points = list(self._buffer)
        self._buffer.clear()

        if self._connected and HAS_INFLUXDB:
            try:
                await self._flush_to_influx(points)
                self._stats['points_written'] += len(points)
                logger.info(f"批量写入 {len(points)} 个点到 InfluxDB")
                return len(points)
            except Exception as e:
                logger.error(f"批量写入 InfluxDB 失败: {e}")
                self._stats['write_errors'] += 1
                self._stats['points_dropped'] += len(points)
                return 0
        else:
            self._stats['points_written'] += len(points)
            return len(points)

    async def _flush_to_influx(self, points: List[TemperaturePoint]):
        if not HAS_INFLUXDB or not self._write_api:
            return

        from influxdb_client import Point

        records = []
        for p in points:
            point = Point(p.measurement)
            for k, v in p.tags.items():
                point.tag(k, str(v))
            for k, v in p.fields.items():
                point.field(k, v)
            if p.timestamp:
                point.time(p.timestamp, WritePrecision.MS)
            records.append(point)

        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None,
            self._write_api.write,
            self.config.bucket,
            self.config.org,
            records
        )

    async def query_temperature(self, device_id: str, start_time: datetime,
                              end_time: Optional[datetime] = None,
                              aggregation: str = 'mean',
                              window: str = '5m') -> List[Dict[str, Any]]:
        self._stats['queries_executed'] += 1

        if not HAS_INFLUXDB or not self._connected:
            return self._mock_query(device_id, start_time, end_time)

        try:
            end_time = end_time or datetime.now()

            flux_query = f'''
                from(bucket: "{self.config.bucket}")
                |> range(start: {int(start_time.timestamp())}, stop: {int(end_time.timestamp())})
                |> filter(fn: (r) => r._measurement == "temperature" and r.device_id == "{device_id}")
                |> filter(fn: (r) => r._field == "temperature")
                |> aggregateWindow(every: {window}, fn: {aggregation})
                |> yield(name: "{aggregation}")
            '''

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self._query_api.query,
                flux_query
            )

            data = []
            for table in result:
                for record in table.records:
                    data.append({
                        'time': record.get_time().isoformat(),
                        'value': record.get_value(),
                        'device_id': record.values.get('device_id', ''),
                        'device_code': record.values.get('device_code', ''),
                        'location': record.values.get('location', '')
                    })

            return data

        except Exception as e:
            logger.error(f"查询 InfluxDB 失败: {e}")
            self._stats['query_errors'] += 1
            return []

    async def query_realtime(self, device_ids: List[str], limit: int = 1) -> Dict[str, List[Dict[str, Any]]]:
        result = {}
        for device_id in device_ids:
            end_time = datetime.now()
            start_time = end_time - timedelta(hours=1)
            data = await self.query_temperature(
                device_id, start_time, end_time,
                aggregation='last',
                window='1m'
            )
            result[device_id] = data[-limit:] if data else []
        return result

    async def get_device_stats(self, device_id: str, hours: int = 24) -> Dict[str, Any]:
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=hours)

        data = await self.query_temperature(
            device_id, start_time, end_time,
            aggregation='mean',
            window='1h'
        )

        if not data:
            return {
                'device_id': device_id,
                'count': 0,
                'min': 0,
                'max': 0,
                'avg': 0,
                'period_hours': hours
            }

        values = [d['value'] for d in data if d['value'] is not None]

        return {
            'device_id': device_id,
            'count': len(values),
            'min': min(values) if values else 0,
            'max': max(values) if values else 0,
            'avg': sum(values) / len(values) if values else 0,
            'period_hours': hours
        }

    async def get_gateway_metrics(self, gateway_id: str,
                                  start_time: Optional[datetime] = None,
                                  end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
        if not start_time:
            start_time = datetime.now() - timedelta(hours=24)
        if not end_time:
            end_time = datetime.now()

        if not HAS_INFLUXDB or not self._connected:
            return []

        try:
            flux_query = f'''
                from(bucket: "{self.config.bucket}")
                |> range(start: {int(start_time.timestamp())}, stop: {int(end_time.timestamp())})
                |> filter(fn: (r) => r._measurement == "gateway_metrics")
                |> filter(fn: (r) => r.gateway_id == "{gateway_id}")
                |> yield(name: "metrics")
            '''

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self._query_api.query,
                flux_query
            )

            data = []
            for table in result:
                for record in table.records:
                    data.append({
                        'time': record.get_time().isoformat(),
                        'metric_type': record.values.get('metric_type', ''),
                        'value': record.get_value()
                    })

            return data

        except Exception as e:
            logger.error(f"查询网关指标失败: {e}")
            return []

    def _mock_query(self, device_id: str, start_time: datetime,
                    end_time: datetime) -> List[Dict[str, Any]]:
        import random

        data = []
        current = start_time
        while current < end_time:
            data.append({
                'time': current.isoformat(),
                'value': 60 + random.random() * 20,
                'device_id': device_id,
                'device_code': 'MOCK001',
                'location': '模拟位置'
            })
            current += timedelta(minutes=5)

        logger.info(f"模拟查询返回 {len(data)} 条数据")
        return data

    def get_stats(self) -> Dict[str, Any]:
        return {
            'connected': self._connected,
            'has_influxdb': HAS_INFLUXDB,
            'buffer_size': len(self._buffer),
            'points_written': self._stats['points_written'],
            'points_dropped': self._stats['points_dropped'],
            'queries_executed': self._stats['queries_executed'],
            'write_errors': self._stats['write_errors'],
            'query_errors': self._stats['query_errors'],
            'config': {
                'url': self.config.url,
                'org': self.config.org,
                'bucket': self.config.bucket
            }
        }

    def reset_stats(self):
        self._stats = {
            'points_written': 0,
            'points_dropped': 0,
            'queries_executed': 0,
            'write_errors': 0,
            'query_errors': 0
        }
        logger.info("InfluxDB 统计已重置")

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def buffer_size(self) -> int:
        return self._buffer_size

    @buffer_size.setter
    def buffer_size(self, value: int):
        self._buffer_size = max(1, value)
