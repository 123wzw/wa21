<template>
  <div class="device-panel">
    <div class="panel-header">
      <h3>
        <Cpu :size="18" />
        设备列表
      </h3>
      <div class="panel-actions">
        <button class="action-btn" @click="$emit('refresh')" title="刷新">
          <RefreshCw :size="16" />
        </button>
        <button class="action-btn" @click="$emit('add')" title="添加设备">
          <Plus :size="16" />
        </button>
      </div>
    </div>

    <div class="panel-search">
      <div class="search-box">
        <Search :size="16" />
        <input
          v-model="searchKeyword"
          type="text"
          placeholder="搜索设备名称/编号..."
          class="search-input"
        />
      </div>
      <div class="filter-tabs">
        <button
          v-for="tab in filterTabs"
          :key="tab.value"
          class="filter-tab"
          :class="{ active: currentFilter === tab.value }"
          @click="currentFilter = tab.value"
        >
          {{ tab.label }}
          <span class="count">{{ getFilterCount(tab.value) }}</span>
        </button>
      </div>
    </div>

    <div class="device-list">
      <div v-if="filteredDevices.length === 0" class="empty-list">
        <PackageX :size="32" />
        <p>暂无设备</p>
      </div>
      <DeviceItem
        v-for="device in filteredDevices"
        :key="device.id"
        :device="device"
        :temperature-data="temperatureData"
        @select="$emit('select', $event)"
      />
    </div>

    <div class="panel-footer">
      <div class="stat-row">
        <span class="stat-label">在线率</span>
        <div class="stat-bar">
          <div class="stat-fill" :style="{ width: onlineRate + '%' }"></div>
        </div>
        <span class="stat-value">{{ onlineRate.toFixed(1) }}%</span>
      </div>
      <div class="stat-row">
        <span class="stat-label">告警设备</span>
        <span class="stat-value alert">{{ alertCount }} 台</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { Cpu, RefreshCw, Plus, Search, PackageX } from 'lucide-vue-next'
import DeviceItem from './DeviceItem.vue'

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

const emit = defineEmits(['refresh', 'add', 'select'])

const searchKeyword = ref('')
const currentFilter = ref('all')

const filterTabs = [
  { label: '全部', value: 'all' },
  { label: '在线', value: 'online' },
  { label: '离线', value: 'offline' },
  { label: '告警', value: 'alert' }
]

const filteredDevices = computed(() => {
  let result = [...props.devices]

  if (searchKeyword.value) {
    const keyword = searchKeyword.value.toLowerCase()
    result = result.filter(d =>
      d.name.toLowerCase().includes(keyword) ||
      d.deviceCode.toLowerCase().includes(keyword)
    )
  }

  if (currentFilter.value === 'all') {
    return result
  } else if (currentFilter.value === 'alert') {
    return result.filter(d => {
      const data = props.temperatureData[d.id]
      const temp = data ? data.temperature : d.currentTemp || 0
      return temp >= (d.threshold || 80)
    })
  } else {
    return result.filter(d => d.status === currentFilter.value)
  }
})

const onlineRate = computed(() => {
  if (props.devices.length === 0) return 0
  const online = props.devices.filter(d => d.status === 'online').length
  return (online / props.devices.length) * 100
})

const alertCount = computed(() => {
  return props.devices.filter(d => {
    const data = props.temperatureData[d.id]
    const temp = data ? data.temperature : d.currentTemp || 0
    return temp >= (d.threshold || 80)
  }).length
})

function getFilterCount(filterValue) {
  if (filterValue === 'all') return props.devices.length
  if (filterValue === 'alert') return alertCount.value
  return props.devices.filter(d => d.status === filterValue).length
}
</script>

<style scoped>
.device-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: #0f172a;
  border-right: 1px solid #334155;
}

.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid #334155;
}

.panel-header h3 {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  color: #e2e8f0;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 15px;
  font-weight: 500;
}

.panel-actions {
  display: flex;
  gap: 8px;
}

.action-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  background: transparent;
  border: 1px solid #334155;
  border-radius: 6px;
  color: #94a3b8;
  cursor: pointer;
  transition: all 0.2s ease;
}

.action-btn:hover {
  background: #1e293b;
  border-color: #3b82f6;
  color: #3b82f6;
}

.panel-search {
  padding: 12px 16px;
  border-bottom: 1px solid #334155;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.search-box {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 6px;
  color: #64748b;
  transition: all 0.2s ease;
}

.search-box:focus-within {
  border-color: #3b82f6;
}

.search-input {
  flex: 1;
  background: transparent;
  border: none;
  outline: none;
  color: #e2e8f0;
  font-size: 13px;
  font-family: 'Noto Sans SC', sans-serif;
}

.search-input::placeholder {
  color: #64748b;
}

.filter-tabs {
  display: flex;
  gap: 4px;
}

.filter-tab {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 6px 8px;
  background: transparent;
  border: none;
  border-radius: 4px;
  color: #64748b;
  font-size: 11px;
  font-family: 'Noto Sans SC', sans-serif;
  cursor: pointer;
  transition: all 0.2s ease;
}

.filter-tab:hover {
  background: #1e293b;
  color: #94a3b8;
}

.filter-tab.active {
  background: #3b82f6;
  color: white;
}

.filter-tab .count {
  padding: 1px 5px;
  background: #334155;
  border-radius: 8px;
  font-size: 10px;
  font-family: 'JetBrains Mono', monospace;
}

.filter-tab.active .count {
  background: rgba(255, 255, 255, 0.2);
}

.device-list {
  flex: 1;
  overflow-y: auto;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.device-list::-webkit-scrollbar {
  width: 6px;
}

.device-list::-webkit-scrollbar-track {
  background: #0f172a;
}

.device-list::-webkit-scrollbar-thumb {
  background: #334155;
  border-radius: 3px;
}

.empty-list {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #64748b;
}

.empty-list svg {
  margin-bottom: 8px;
  opacity: 0.5;
}

.empty-list p {
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 13px;
  margin: 0;
}

.panel-footer {
  padding: 12px 16px;
  border-top: 1px solid #334155;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.stat-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.stat-label {
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 12px;
  color: #64748b;
  min-width: 50px;
}

.stat-bar {
  flex: 1;
  height: 6px;
  background: #1e293b;
  border-radius: 3px;
  overflow: hidden;
}

.stat-fill {
  height: 100%;
  background: linear-gradient(90deg, #059669, #10b981);
  border-radius: 3px;
  transition: width 0.3s ease;
}

.stat-value {
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  color: #94a3b8;
  min-width: 50px;
  text-align: right;
}

.stat-value.alert {
  color: #dc2626;
}
</style>
