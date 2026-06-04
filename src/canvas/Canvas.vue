<template>
  <div class="canvas-container">
    <div class="canvas-toolbar">
      <button
        class="toolbar-btn"
        :class="{ active: isEditMode }"
        @click="toggleEditMode"
      >
        <Edit v-if="!isEditMode" :size="18" />
        <Eye v-else :size="18" />
        {{ isEditMode ? '预览模式' : '编辑模式' }}
      </button>
      <button class="toolbar-btn" @click="saveLayout" :disabled="!isEditMode">
        <Save :size="18" />
        保存布局
      </button>
      <button class="toolbar-btn" @click="clearCanvas" :disabled="!isEditMode">
        <Trash2 :size="18" />
        清空画布
      </button>
      <div class="canvas-stats">
        <span class="stat-item">
          <Activity :size="14" />
          在线: {{ onlineCount }}
        </span>
        <span class="stat-item warning">
          <AlertTriangle :size="14" />
          告警: {{ alertCount }}
        </span>
      </div>
    </div>

    <div class="canvas-workspace">
      <div
        ref="canvasRef"
        class="canvas-board"
        :style="canvasStyle"
        @dragover.prevent="onDragOver"
        @drop="onDrop"
        @mousedown="onCanvasMouseDown"
      >
        <div
          v-for="point in canvasPoints"
          :key="point.id"
          class="temperature-point"
          :class="[
            point.type,
            getTemperatureStatus(point.deviceId),
            { dragging: draggingId === point.id, selected: selectedId === point.id }
          ]"
          :style="getPointStyle(point)"
          draggable="true"
          @dragstart="onPointDragStart($event, point)"
          @dragend="onPointDragEnd"
          @click.stop="selectPoint(point)"
          @mousedown.stop="onPointMouseDown($event, point)"
        >
          <div class="point-inner">
            <span class="point-temp">
              {{ getTemperature(point.deviceId).toFixed(1) }}°C
            </span>
            <span class="point-label">{{ point.label }}</span>
          </div>
          <div v-if="getTemperatureStatus(point.deviceId) === 'alert'" class="alert-pulse"></div>
          <button
            v-if="isEditMode && selectedId === point.id"
            class="delete-btn"
            @click.stop="deletePoint(point.id)"
          >
            <X :size="14" />
          </button>
        </div>

        <div v-if="canvasPoints.length === 0 && !isEditMode" class="empty-state">
          <Thermometer :size="48" />
          <p>暂无测温点位，请在编辑模式下添加设备</p>
        </div>

        <div v-if="isEditMode && canvasPoints.length === 0" class="empty-state">
          <MousePointerClick :size="48" />
          <p>从左侧设备列表拖拽设备到画布</p>
        </div>
      </div>
    </div>

    <div v-if="selectedPoint" class="point-config-panel" v-show="isEditMode">
      <h4>点位配置</h4>
      <div class="form-group">
        <label>显示标签</label>
        <input v-model="selectedPoint.label" type="text" class="form-input" />
      </div>
      <div class="form-group">
        <label>点位类型</label>
        <select v-model="selectedPoint.type" class="form-select">
          <option value="circle">圆形</option>
          <option value="rect">方形</option>
        </select>
      </div>
      <div class="form-group">
        <label>宽度: {{ selectedPoint.width }}px</label>
        <input v-model.number="selectedPoint.width" type="range" min="60" max="200" />
      </div>
      <div class="form-group">
        <label>高度: {{ selectedPoint.height }}px</label>
        <input v-model.number="selectedPoint.height" type="range" min="60" max="200" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, reactive, onMounted, onUnmounted } from 'vue'
import { Edit, Eye, Save, Trash2, X, Activity, AlertTriangle, Thermometer, MousePointerClick } from 'lucide-vue-next'
import { useDraggable } from '@vueuse/core'

const props = defineProps({
  devices: {
    type: Array,
    default: () => []
  },
  temperatureData: {
    type: Object,
    default: () => ({})
  }
})

const emit = defineEmits(['save', 'layout-change'])

const canvasRef = ref(null)
const isEditMode = ref(false)
const canvasPoints = ref([])
const selectedId = ref(null)
const draggingId = ref(null)
const dragOffset = reactive({ x: 0, y: 0 })

const canvasStyle = computed(() => ({
  width: '100%',
  height: '100%',
  backgroundImage: 'radial-gradient(circle, #1e293b 1px, transparent 1px)',
  backgroundSize: '20px 20px'
}))

const selectedPoint = computed(() => {
  return canvasPoints.value.find(p => p.id === selectedId.value) || null
})

const onlineCount = computed(() => {
  return props.devices.filter(d => d.status === 'online').length
})

const alertCount = computed(() => {
  return canvasPoints.value.filter(p => getTemperatureStatus(p.deviceId) === 'alert').length
})

function getTemperature(deviceId) {
  const data = props.temperatureData[deviceId]
  return data ? data.temperature : 0
}

function getTemperatureStatus(deviceId) {
  const temp = getTemperature(deviceId)
  const device = props.devices.find(d => d.id === deviceId)
  if (!device) return 'normal'
  if (temp >= device.threshold) return 'alert'
  if (temp >= device.threshold * 0.9) return 'warning'
  return 'normal'
}

function getPointStyle(point) {
  return {
    left: point.x + 'px',
    top: point.y + 'px',
    width: point.width + 'px',
    height: point.height + 'px'
  }
}

function toggleEditMode() {
  isEditMode.value = !isEditMode.value
  if (!isEditMode.value) {
    selectedId.value = null
  }
}

function onDragOver(e) {
  if (!isEditMode.value) return
  e.dataTransfer.dropEffect = 'copy'
}

function onDrop(e) {
  if (!isEditMode.value) return
  const deviceData = e.dataTransfer.getData('device')
  if (!deviceData) return

  const device = JSON.parse(deviceData)
  const rect = canvasRef.value.getBoundingClientRect()
  const workspace = canvasRef.value.parentElement
  const scrollLeft = workspace ? workspace.scrollLeft : 0
  const scrollTop = workspace ? workspace.scrollTop : 0

  const x = e.clientX - rect.left + scrollLeft - 40
  const y = e.clientY - rect.top + scrollTop - 40

  const newPoint = {
    id: 'point_' + Date.now(),
    deviceId: device.id,
    x: Math.round(Math.max(0, x)),
    y: Math.round(Math.max(0, y)),
    width: 80,
    height: 80,
    type: 'circle',
    label: device.name
  }

  canvasPoints.value.push(newPoint)
  emit('layout-change', canvasPoints.value)
}

function onPointDragStart(e, point) {
  if (!isEditMode.value) {
    e.preventDefault()
    return
  }
  draggingId.value = point.id
  e.dataTransfer.effectAllowed = 'move'
  e.dataTransfer.setData('point', JSON.stringify(point))
}

function onPointDragEnd() {
  draggingId.value = null
}

function onPointMouseDown(e, point) {
  if (!isEditMode.value) return
  selectedId.value = point.id

  const rect = canvasRef.value.getBoundingClientRect()
  const workspace = canvasRef.value.parentElement
  const scrollLeft = workspace ? workspace.scrollLeft : 0
  const scrollTop = workspace ? workspace.scrollTop : 0

  dragOffset.x = e.clientX - rect.left + scrollLeft - point.x
  dragOffset.y = e.clientY - rect.top + scrollTop - point.y

  const onMouseMove = (moveEvent) => {
    const newX = moveEvent.clientX - rect.left + scrollLeft - dragOffset.x
    const newY = moveEvent.clientY - rect.top + scrollTop - dragOffset.y
    point.x = Math.round(Math.max(0, Math.min(newX, rect.width - point.width)))
    point.y = Math.round(Math.max(0, Math.min(newY, rect.height - point.height)))
  }

  const onMouseUp = () => {
    document.removeEventListener('mousemove', onMouseMove)
    document.removeEventListener('mouseup', onMouseUp)
    emit('layout-change', canvasPoints.value)
  }

  document.addEventListener('mousemove', onMouseMove)
  document.addEventListener('mouseup', onMouseUp)
}

function onCanvasMouseDown() {
  if (isEditMode.value) {
    selectedId.value = null
  }
}

function selectPoint(point) {
  if (isEditMode.value) {
    selectedId.value = point.id
  }
}

function deletePoint(pointId) {
  canvasPoints.value = canvasPoints.value.filter(p => p.id !== pointId)
  selectedId.value = null
  emit('layout-change', canvasPoints.value)
}

function saveLayout() {
  emit('save', canvasPoints.value)
}

function clearCanvas() {
  canvasPoints.value = []
  selectedId.value = null
  emit('layout-change', canvasPoints.value)
}

function loadLayout(points) {
  canvasPoints.value = points || []
}

defineExpose({ loadLayout, canvasPoints })
</script>

<style scoped>
.canvas-container {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: #0f172a;
}

.canvas-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 20px;
  background: #1e293b;
  border-bottom: 1px solid #334155;
}

.toolbar-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  background: transparent;
  border: 2px solid #3b82f6;
  color: #3b82f6;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.toolbar-btn:hover:not(:disabled) {
  background: #3b82f6;
  color: white;
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(59, 130, 246, 0.4);
}

.toolbar-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.toolbar-btn.active {
  background: #3b82f6;
  color: white;
}

.canvas-stats {
  margin-left: auto;
  display: flex;
  gap: 20px;
}

.stat-item {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #059669;
  font-size: 13px;
  font-family: 'JetBrains Mono', monospace;
}

.stat-item.warning {
  color: #dc2626;
}

.canvas-workspace {
  flex: 1;
  overflow: auto;
  position: relative;
}

.canvas-board {
  position: relative;
  min-width: 1200px;
  min-height: 800px;
  background-color: #0f172a;
}

.temperature-point {
  position: absolute;
  cursor: pointer;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
  z-index: 1;
}

.temperature-point.circle .point-inner {
  border-radius: 50%;
}

.temperature-point.rect .point-inner {
  border-radius: 8px;
}

.temperature-point:hover {
  transform: scale(1.05);
  z-index: 10;
}

.temperature-point.selected {
  z-index: 20;
}

.temperature-point.selected .point-inner {
  box-shadow: 0 0 0 3px #3b82f6, 0 0 20px rgba(59, 130, 246, 0.5);
}

.temperature-point.dragging {
  opacity: 0.5;
}

.point-inner {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
  border: 2px solid #059669;
  transition: all 0.3s ease;
}

.temperature-point.warning .point-inner {
  border-color: #f59e0b;
  box-shadow: 0 0 15px rgba(245, 158, 11, 0.4);
}

.temperature-point.alert .point-inner {
  border-color: #dc2626;
  box-shadow: 0 0 20px rgba(220, 38, 38, 0.6);
}

.point-temp {
  font-family: 'JetBrains Mono', monospace;
  font-size: 18px;
  font-weight: bold;
  color: #e2e8f0;
}

.temperature-point.alert .point-temp {
  color: #fca5a5;
}

.temperature-point.warning .point-temp {
  color: #fcd34d;
}

.point-label {
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 11px;
  color: #94a3b8;
  margin-top: 2px;
  max-width: 90%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.alert-pulse {
  position: absolute;
  inset: -4px;
  border-radius: inherit;
  border: 2px solid #dc2626;
  animation: pulse 1.5s ease-in-out infinite;
  pointer-events: none;
}

@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0; transform: scale(1.1); }
}

.delete-btn {
  position: absolute;
  top: -8px;
  right: -8px;
  width: 24px;
  height: 24px;
  background: #dc2626;
  border: none;
  border-radius: 50%;
  color: white;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 21;
  transition: transform 0.2s ease;
}

.delete-btn:hover {
  transform: scale(1.1);
}

.empty-state {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  text-align: center;
  color: #64748b;
}

.empty-state svg {
  margin-bottom: 16px;
  opacity: 0.5;
}

.empty-state p {
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 14px;
}

.point-config-panel {
  position: absolute;
  right: 20px;
  top: 80px;
  width: 240px;
  padding: 16px;
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 8px;
}

.point-config-panel h4 {
  margin: 0 0 16px 0;
  color: #e2e8f0;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 14px;
}

.form-group {
  margin-bottom: 16px;
}

.form-group label {
  display: block;
  margin-bottom: 6px;
  color: #94a3b8;
  font-size: 12px;
  font-family: 'Noto Sans SC', sans-serif;
}

.form-input,
.form-select {
  width: 100%;
  padding: 8px 12px;
  background: #0f172a;
  border: 1px solid #334155;
  border-radius: 4px;
  color: #e2e8f0;
  font-size: 13px;
  font-family: 'Noto Sans SC', sans-serif;
  box-sizing: border-box;
}

.form-input:focus,
.form-select:focus {
  outline: none;
  border-color: #3b82f6;
}

.form-group input[type="range"] {
  width: 100%;
}
</style>
