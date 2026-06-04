import { ProtocolParser } from './ProtocolParser'

export class DataTransformer {
  constructor() {
    this.parser = new ProtocolParser()
    this.deviceMapping = new Map()
  }

  setDeviceMapping(mapping) {
    this.deviceMapping.clear()
    mapping.forEach(device => {
      this.deviceMapping.set(device.deviceCode, device)
    })
  }

  addDeviceMapping(deviceCode, deviceId) {
    this.deviceMapping.set(deviceCode, deviceId)
  }

  transformRawPacket(rawPacket) {
    const { payload, timestamp, devAddr, rssi, snr } = rawPacket

    const parsedResults = this.parser.parseHexString(payload)

    return parsedResults.map(parsed => {
      if (parsed.type !== 'temperature_report') {
        return {
          ...parsed,
          devAddr,
          rssi,
          snr,
          gatewayReceivedAt: timestamp
        }
      }

      const deviceInfo = this.deviceMapping.get(parsed.deviceCode)

      return {
        deviceCode: parsed.deviceCode,
        deviceId: deviceInfo?.id || null,
        deviceName: deviceInfo?.name || '未知设备',
        location: deviceInfo?.location || '',
        temperature: parsed.temperature,
        threshold: deviceInfo?.threshold || 80,
        status: parsed.status,
        statusCode: parsed.statusCode,
        batteryVoltage: parsed.batteryVoltage,
        signalStrength: parsed.signalStrength,
        loraRssi: rssi,
        loraSnr: snr,
        devAddr,
        rawFrame: parsed.rawFrame,
        sensorTimestamp: parsed.timestamp,
        gatewayReceivedAt: timestamp,
        serverReceivedAt: Date.now(),
        alertLevel: this.calculateAlertLevel(parsed.temperature, deviceInfo?.threshold)
      }
    })
  }

  transformToWebSocketFormat(data) {
    return {
      type: 'temperature_update',
      data: Array.isArray(data) ? data : [data],
      timestamp: Date.now()
    }
  }

  transformToInfluxFormat(data) {
    if (!data.deviceId) return null

    return {
      measurement: 'temperature',
      tags: {
        device_id: data.deviceId,
        device_code: data.deviceCode,
        location: data.location || ''
      },
      fields: {
        temperature: data.temperature,
        signal_strength: data.signalStrength,
        battery_voltage: data.batteryVoltage,
        lora_rssi: data.loraRssi,
        lora_snr: data.loraSnr
      },
      timestamp: data.sensorTimestamp || Date.now()
    }
  }

  transformToDatabaseFormat(data) {
    return {
      device_id: data.deviceId,
      temperature: data.temperature,
      signal_strength: data.signalStrength,
      battery_voltage: data.batteryVoltage,
      status_code: data.statusCode,
      alert_level: data.alertLevel,
      timestamp: data.sensorTimestamp || Date.now()
    }
  }

  calculateAlertLevel(temperature, threshold = 80) {
    if (temperature >= threshold) return 'critical'
    if (temperature >= threshold * 0.9) return 'warning'
    return 'normal'
  }

  batchTransform(rawPackets) {
    const allResults = []
    rawPackets.forEach(packet => {
      const results = this.transformRawPacket(packet)
      allResults.push(...results)
    })
    return allResults
  }

  filterAlerts(dataList) {
    return dataList.filter(d => d.alertLevel !== 'normal')
  }

  aggregateByDevice(dataList, timeWindow = 300000) {
    const deviceData = new Map()
    const now = Date.now()

    dataList.forEach(data => {
      if (!data.deviceId) return
      if (now - data.timestamp > timeWindow) return

      if (!deviceData.has(data.deviceId)) {
        deviceData.set(data.deviceId, {
          deviceId: data.deviceId,
          deviceCode: data.deviceCode,
          deviceName: data.deviceName,
          samples: [],
          minTemp: Infinity,
          maxTemp: -Infinity,
          avgTemp: 0
        })
      }

      const agg = deviceData.get(data.deviceId)
      agg.samples.push(data.temperature)
      agg.minTemp = Math.min(agg.minTemp, data.temperature)
      agg.maxTemp = Math.max(agg.maxTemp, data.temperature)
      agg.avgTemp = agg.samples.reduce((a, b) => a + b, 0) / agg.samples.length
    })

    return Array.from(deviceData.values())
  }

  formatTemperatureDisplay(temperature, withUnit = true) {
    const value = temperature.toFixed(1)
    return withUnit ? `${value}°C` : value
  }

  formatTimestamp(timestamp, format = 'full') {
    const date = new Date(timestamp)

    switch (format) {
      case 'full':
        return date.toLocaleString('zh-CN', {
          year: 'numeric',
          month: '2-digit',
          day: '2-digit',
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit'
        })
      case 'time':
        return date.toLocaleTimeString('zh-CN', {
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit'
        })
      case 'date':
        return date.toLocaleDateString('zh-CN', {
          year: 'numeric',
          month: '2-digit',
          day: '2-digit'
        })
      default:
        return date.toISOString()
    }
  }

  getStatusText(statusCode) {
    const statuses = []
    if (statusCode & 0x01) statuses.push('低电量')
    if (statusCode & 0x02) statuses.push('传感器故障')
    if (statusCode & 0x04) statuses.push('通信异常')
    if (statusCode & 0x08) statuses.push('超温')
    return statuses.length > 0 ? statuses.join('、') : '正常'
  }

  getAlertText(alertLevel) {
    const map = {
      normal: '正常',
      warning: '预警',
      critical: '告警'
    }
    return map[alertLevel] || '未知'
  }

  getParserStats() {
    return this.parser.getStats()
  }

  resetParser() {
    this.parser.resetStats()
    this.parser.clearBuffer()
  }
}

export default DataTransformer
