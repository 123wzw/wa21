<template>
  <div
    class="device-item"
    :class="[device.status, { dragging: isDragging }]"
    draggable="true"
    @dragstart="onDragStart"
    @dragend="onDragEnd"
    @click="$emit('select', device)"
  >
    <div class="device-icon">
      <Thermometer :size="20" />
    </div>
    <div class="device-info">
      <span class="device-name">{{ device.name }}</span>
      <span class="device-code">{{ device.deviceCode }}</span>
    </div>
    <div class="device-status">
      <span class="status-dot" :class="device.status"></span>
      <span class="status-text">{{ statusText }}</span>
    </div>
    <div class="device-temp" :class="tempStatus">
      {{ currentTemp.toFixed(1) }}°C
    </div>
    <div class="device-meta">
      <div class="meta-item">
        <Battery :size="12" />
        <span>{{ (device.batteryVoltage / 1000).toFixed(2) }}V</span>
      </div>
      <div class="meta-item">
        <Wifi :size="12" />
        <span>{{ device.signalStrength }}dBm</span>
      </div>
    </div>
    <div class="drag-hint">
      <GripVertical :size="16" />
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { Thermometer, Battery, Wifi, GripVertical } from 'lucide-vue-next'

const props = defineProps({
  device: {
    type: Object,
    required: true
  },
  temperatureData: {
    type: Object,
    default: () => ({})
  }
})

const emit = defineEmits(['select'])

const isDragging = ref(false)

const currentTemp = computed(() => {
  const data = props.temperatureData[props.device.id]
  return data ? data.temperature : props.device.currentTemp || 0
})

const statusText = computed(() => {
  const map = {
    online: '在线',
    offline: '离线',
    fault: '故障'
  }
  return map[props.device.status] || '未知'
})

const tempStatus = computed(() => {
  const temp = currentTemp.value
  const threshold = props.device.threshold || 80
  if (temp >= threshold) return 'alert'
  if (temp >= threshold * 0.9) return 'warning'
  return 'normal'
})

function onDragStart(e) {
  isDragging.value = true
  e.dataTransfer.effectAllowed = 'copy'
  e.dataTransfer.setData('device', JSON.stringify(props.device))
}

function onDragEnd() {
  isDragging.value = false
}
</script>

<style scoped>
.device-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px;
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.2s ease;
  position: relative;
}

.device-item:hover {
  border-color: #3b82f6;
  transform: translateX(4px);
}

.device-item.dragging {
  opacity: 0.5;
}

.device-item.online {
  border-left: 3px solid #059669;
}

.device-item.offline {
  border-left: 3px solid #64748b;
}

.device-item.fault {
  border-left: 3px solid #dc2626;
}

.device-icon {
  width: 40px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #0f172a;
  border-radius: 8px;
  color: #3b82f6;
  flex-shrink: 0;
}

.device-info {
  flex: 1;
  min-width: 0;
}

.device-name {
  display: block;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 13px;
  font-weight: 500;
  color: #e2e8f0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.device-code {
  display: block;
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  color: #64748b;
  margin-top: 2px;
}

.device-status {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  background: #0f172a;
  border-radius: 4px;
}

.status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #64748b;
}

.status-dot.online {
  background: #059669;
  box-shadow: 0 0 6px #059669;
}

.status-dot.offline {
  background: #64748b;
}

.status-dot.fault {
  background: #dc2626;
  box-shadow: 0 0 6px #dc2626;
}

.status-text {
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 11px;
  color: #94a3b8;
}

.device-temp {
  font-family: 'JetBrains Mono', monospace;
  font-size: 16px;
  font-weight: bold;
  color: #059669;
  min-width: 60px;
  text-align: right;
}

.device-temp.warning {
  color: #f59e0b;
}

.device-temp.alert {
  color: #dc2626;
}

.device-meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 70px;
}

.meta-item {
  display: flex;
  align-items: center;
  gap: 4px;
  color: #64748b;
  font-size: 10px;
  font-family: 'JetBrains Mono', monospace;
}

.drag-hint {
  color: #475569;
  cursor: grab;
  padding: 4px;
  border-radius: 4px;
  transition: all 0.2s ease;
}

.drag-hint:hover {
  background: #334155;
  color: #94a3b8;
}

.device-item:active .drag-hint {
  cursor: grabbing;
}
</style>
