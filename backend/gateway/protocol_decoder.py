import struct
import logging
import asyncio
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

FRAME_HEADER = 0x68
FRAME_TAIL = 0x16
MIN_FRAME_LENGTH = 18
TEMP_REPORT_CONTROL = 0x11
MAX_BUFFER_SIZE = 1024 * 1024
FRAGMENT_TIMEOUT_MS = 5000


@dataclass
class ParsedSensorData:
    device_code: str
    temperature: float
    status_code: int
    status: Dict[str, bool]
    battery_voltage: int
    signal_strength: int
    timestamp: int
    raw_frame: str
    type: str = "temperature_report"


@dataclass
class DecoderStats:
    total_packets: int = 0
    valid_packets: int = 0
    invalid_packets: int = 0
    checksum_errors: int = 0
    fragment_received: int = 0
    fragment_merged: int = 0
    fragment_dropped: int = 0
    last_packet_time: Optional[datetime] = None


@dataclass
class FragmentBuffer:
    buffer: bytearray = field(default_factory=bytearray)
    last_received: datetime = field(default_factory=datetime.now)
    expected_length: int = 0


class ProtocolDecoder:
    def __init__(self):
        self.buffer: bytearray = bytearray()
        self.stats = DecoderStats()
        self.device_mapping: Dict[str, str] = {}
        self._fragment_buffers: Dict[str, FragmentBuffer] = {}
        self._cleanup_task: Optional[asyncio.Task] = None

    def set_device_mapping(self, mapping: Dict[str, str]):
        self.device_mapping = mapping

    def parse_hex(self, hex_string: str) -> List[ParsedSensorData]:
        hex_string = hex_string.replace(' ', '').replace('\n', '')
        try:
            bytes_data = bytes.fromhex(hex_string)
            return self.parse_bytes(bytes_data)
        except ValueError as e:
            logger.error(f"无效的十六进制数据: {e}")
            self.stats.invalid_packets += 1
            return []

    def parse_bytes(self, data: bytes) -> List[ParsedSensorData]:
        if not data:
            return []

        self.buffer.extend(data)

        if len(self.buffer) > MAX_BUFFER_SIZE:
            logger.warning(f"缓冲区溢出，丢弃 {len(self.buffer) - MAX_BUFFER_SIZE} 字节")
            self.buffer = self.buffer[-MAX_BUFFER_SIZE:]

        results = []
        parsed_any = True

        while parsed_any and len(self.buffer) >= 4:
            parsed_any = False

            frame_start = self._find_frame_header()
            if frame_start == -1:
                if len(self.buffer) > 1024:
                    logger.debug(f"未找到帧头，丢弃 {len(self.buffer) - 3} 字节")
                    self.buffer = self.buffer[-3:]
                break

            if frame_start > 0:
                logger.debug(f"丢弃 {frame_start} 字节无效前缀数据")
                self.stats.fragment_dropped += frame_start
                self.buffer = self.buffer[frame_start:]
                parsed_any = True

            if len(self.buffer) < 10:
                logger.debug(f"等待完整帧头，当前 {len(self.buffer)} 字节")
                self.stats.fragment_received += 1
                break

            try:
                data_length = self.buffer[9]
                total_length = 10 + data_length + 2
            except IndexError:
                break

            if total_length < MIN_FRAME_LENGTH or total_length > 4096:
                logger.warning(f"无效的帧长度: {total_length}，丢弃帧头")
                self.buffer.pop(0)
                self.buffer.pop(0)
                self.stats.invalid_packets += 1
                parsed_any = True
                continue

            if len(self.buffer) < total_length:
                logger.debug(f"分片等待，需要 {total_length} 字节，当前 {len(self.buffer)} 字节")
                self.stats.fragment_received += 1
                break

            if self.buffer[total_length - 1] != FRAME_TAIL:
                logger.warning("帧尾不匹配，尝试重新搜索")
                tail_pos = self._find_frame_tail(10)
                if tail_pos > 0:
                    total_length = tail_pos + 1
                else:
                    self.buffer.pop(0)
                    self.buffer.pop(0)
                    self.stats.invalid_packets += 1
                    parsed_any = True
                    continue

            try:
                frame = bytes(self.buffer[:total_length])
                self.buffer = self.buffer[total_length:]

                parsed = self._parse_frame(frame)
                if parsed:
                    results.append(parsed)
                    self.stats.fragment_merged += 1
                    parsed_any = True
            except Exception as e:
                logger.error(f"解析帧失败: {e}")
                self.stats.invalid_packets += 1
                self.buffer.pop(0)
                self.buffer.pop(0)
                parsed_any = True

        return results

    def _find_frame_header(self) -> int:
        for i in range(len(self.buffer) - 1):
            if self.buffer[i] == FRAME_HEADER and self.buffer[i + 1] == FRAME_HEADER:
                return i
        return -1

    def _find_frame_tail(self, start_pos: int) -> int:
        for i in range(start_pos, min(len(self.buffer), start_pos + 100)):
            if self.buffer[i] == FRAME_TAIL:
                return i
        return -1

    def _parse_frame(self, frame: bytes) -> Optional[ParsedSensorData]:
        self.stats.total_packets += 1

        data_length = frame[9]
        checksum_position = 10 + data_length
        calculated_checksum = self._calculate_checksum(frame[2:checksum_position])
        received_checksum = frame[checksum_position]

        if calculated_checksum != received_checksum:
            self.stats.checksum_errors += 1
            self.stats.invalid_packets += 1
            logger.warning(
                f"校验和错误: 计算值={calculated_checksum:02X}, "
                f"接收值={received_checksum:02X}, 帧长度={len(frame)}"
            )
            return None

        control_code = frame[8]

        if control_code != TEMP_REPORT_CONTROL:
            logger.debug(f"非温度上报报文，控制码: {control_code:02X}")
            return None

        self.stats.valid_packets += 1
        self.stats.last_packet_time = datetime.now()

        return ParsedSensorData(
            device_code=self._parse_device_address(frame[2:8]),
            temperature=self._parse_temperature(frame[10:12]),
            status_code=frame[12],
            status=self._parse_status(frame[12]),
            battery_voltage=self._parse_battery_voltage(frame[13:15]),
            signal_strength=frame[15] - 256,
            timestamp=int(datetime.now().timestamp() * 1000),
            raw_frame=self._bytes_to_hex(frame)
        )

    def _parse_device_address(self, bytes_data: bytes) -> str:
        return bytes_data[::-1].hex().upper()

    def _parse_temperature(self, bytes_data: bytes) -> float:
        raw_value = struct.unpack('<H', bytes_data)[0]
        sign = -1 if (raw_value & 0x8000) else 1
        magnitude = raw_value & 0x7FFF
        return sign * magnitude * 0.01

    def _parse_status(self, status_byte: int) -> Dict[str, bool]:
        return {
            'low_battery': bool(status_byte & 0x01),
            'sensor_fault': bool(status_byte & 0x02),
            'communication_error': bool(status_byte & 0x04),
            'over_temperature': bool(status_byte & 0x08)
        }

    def _parse_battery_voltage(self, bytes_data: bytes) -> int:
        return struct.unpack('<H', bytes_data)[0]

    def _calculate_checksum(self, data: bytes, length: int = None) -> int:
        if length is None:
            length = len(data)
        return sum(data[:length]) & 0xFF

    def _bytes_to_hex(self, data: bytes) -> str:
        return ' '.join(f'{b:02X}' for b in data)

    def get_stats(self) -> DecoderStats:
        return DecoderStats(
            total_packets=self.stats.total_packets,
            valid_packets=self.stats.valid_packets,
            invalid_packets=self.stats.invalid_packets,
            checksum_errors=self.stats.checksum_errors,
            last_packet_time=self.stats.last_packet_time
        )

    def reset_stats(self):
        self.stats = DecoderStats()

    def clear_buffer(self):
        self.buffer.clear()

    @staticmethod
    def create_response(device_address: str, command_code: int, data: List[int] = None) -> bytes:
        if data is None:
            data = []

        addr_bytes = bytes.fromhex(device_address)[::-1]

        frame = bytearray()
        frame.append(FRAME_HEADER)
        frame.append(FRAME_HEADER)
        frame.extend(addr_bytes)
        frame.append(command_code)
        frame.append(len(data))
        frame.extend(data)

        checksum = sum(frame[2:]) & 0xFF
        frame.append(checksum)
        frame.append(FRAME_TAIL)

        return bytes(frame)

    def validate_frame(self, frame: bytes) -> bool:
        if len(frame) < MIN_FRAME_LENGTH:
            return False
        if frame[0] != FRAME_HEADER or frame[1] != FRAME_HEADER:
            return False
        if frame[-1] != FRAME_TAIL:
            return False

        data_length = frame[9]
        total_length = 10 + data_length + 2
        if len(frame) < total_length:
            return False

        checksum_position = 10 + data_length
        calculated = self._calculate_checksum(frame[2:checksum_position])
        return calculated == frame[checksum_position]
