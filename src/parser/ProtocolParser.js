const FRAME_HEADER = 0x68
const FRAME_TAIL = 0x16
const MIN_FRAME_LENGTH = 18
const TEMP_REPORT_CONTROL = 0x11

export class ProtocolParser {
  constructor() {
    this.buffer = []
    this.stats = {
      totalPackets: 0,
      validPackets: 0,
      invalidPackets: 0,
      checksumErrors: 0
    }
  }

  parseHexString(hexString) {
    const bytes = this.hexToBytes(hexString)
    return this.parseBytes(bytes)
  }

  parseBytes(bytes) {
    this.buffer.push(...bytes)
    const results = []

    while (this.buffer.length >= MIN_FRAME_LENGTH) {
      const frameStart = this.findFrameHeader()
      if (frameStart === -1) break

      if (frameStart > 0) {
        this.buffer = this.buffer.slice(frameStart)
      }

      if (this.buffer.length < MIN_FRAME_LENGTH) break

      const dataLength = this.buffer[9]
      const totalLength = 10 + dataLength + 2

      if (this.buffer.length < totalLength) break

      if (this.buffer[totalLength - 1] !== FRAME_TAIL) {
        this.buffer.shift()
        this.stats.invalidPackets++
        continue
      }

      const frame = this.buffer.slice(0, totalLength)
      this.buffer = this.buffer.slice(totalLength)

      const result = this.parseFrame(frame)
      if (result) {
        results.push(result)
      }
    }

    return results
  }

  findFrameHeader() {
    for (let i = 0; i < this.buffer.length - 1; i++) {
      if (this.buffer[i] === FRAME_HEADER && this.buffer[i + 1] === FRAME_HEADER) {
        return i
      }
    }
    return -1
  }

  parseFrame(frame) {
    this.stats.totalPackets++

    const calculatedChecksum = this.calculateChecksum(frame, 16)
    const receivedChecksum = frame[16]

    if (calculatedChecksum !== receivedChecksum) {
      this.stats.checksumErrors++
      this.stats.invalidPackets++
      return null
    }

    const controlCode = frame[8]

    if (controlCode !== TEMP_REPORT_CONTROL) {
      return {
        type: 'other',
        controlCode,
        deviceAddress: this.parseDeviceAddress(frame.slice(2, 8)),
        timestamp: Date.now()
      }
    }

    this.stats.validPackets++

    return {
      type: 'temperature_report',
      deviceCode: this.parseDeviceAddress(frame.slice(2, 8)),
      temperature: this.parseTemperature(frame.slice(10, 12)),
      statusCode: frame[12],
      status: this.parseStatus(frame[12]),
      batteryVoltage: this.parseBatteryVoltage(frame.slice(13, 15)),
      signalStrength: frame[15] - 256,
      timestamp: Date.now(),
      rawFrame: this.bytesToHex(frame)
    }
  }

  parseDeviceAddress(bytes) {
    return Array.from(bytes)
      .reverse()
      .map(b => b.toString(16).padStart(2, '0'))
      .join('')
      .toUpperCase()
  }

  parseTemperature(bytes) {
    const rawValue = bytes[0] | (bytes[1] << 8)
    const sign = rawValue & 0x8000 ? -1 : 1
    const magnitude = rawValue & 0x7FFF
    return sign * magnitude * 0.01
  }

  parseStatus(statusByte) {
    return {
      lowBattery: !!(statusByte & 0x01),
      sensorFault: !!(statusByte & 0x02),
      communicationError: !!(statusByte & 0x04),
      overTemperature: !!(statusByte & 0x08)
    }
  }

  parseBatteryVoltage(bytes) {
    return bytes[0] | (bytes[1] << 8)
  }

  calculateChecksum(frame, length) {
    let sum = 0
    for (let i = 0; i < length; i++) {
      sum += frame[i]
    }
    return sum & 0xFF
  }

  hexToBytes(hexString) {
    const hex = hexString.replace(/\s/g, '')
    const bytes = []
    for (let i = 0; i < hex.length; i += 2) {
      bytes.push(parseInt(hex.substr(i, 2), 16))
    }
    return bytes
  }

  bytesToHex(bytes) {
    return Array.from(bytes)
      .map(b => b.toString(16).padStart(2, '0'))
      .join(' ')
      .toUpperCase()
  }

  getStats() {
    return { ...this.stats }
  }

  resetStats() {
    this.stats = {
      totalPackets: 0,
      validPackets: 0,
      invalidPackets: 0,
      checksumErrors: 0
    }
  }

  clearBuffer() {
    this.buffer = []
  }

  static createResponse(deviceAddress, commandCode, data = []) {
    const addrBytes = deviceAddress.match(/.{2}/g)
      .reverse()
      .map(h => parseInt(h, 16))

    const frame = [
      FRAME_HEADER,
      FRAME_HEADER,
      ...addrBytes,
      commandCode,
      data.length,
      ...data
    ]

    const checksum = frame.reduce((sum, b) => sum + b, 0) & 0xFF
    frame.push(checksum, FRAME_TAIL)

    return frame
  }
}

export default ProtocolParser
