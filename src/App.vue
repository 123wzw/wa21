<template>
  <div class="app-container" :class="{ 'sidebar-collapsed': sidebarCollapsed }">
    <header class="app-header">
      <div class="header-left">
        <button class="toggle-btn" @click="sidebarCollapsed = !sidebarCollapsed">
          <Menu :size="20" />
        </button>
        <div class="logo">
          <Zap :size="28" class="logo-icon" />
          <span class="logo-text">电力无源测温监控系统</span>
        </div>
      </div>
      <nav class="header-nav">
        <button
          v-for="tab in tabs"
          :key="tab.id"
          class="nav-tab"
          :class="{ active: activeTab === tab.id }"
          @click="activeTab = tab.id"
        >
          <component :is="tab.icon" :size="18" />
          {{ tab.label }}
        </button>
      </nav>
      <div class="header-right">
        <el-dropdown
          v-if="tenantStore.isLoggedIn && tenantStore.tenants.length > 0"
          trigger="click"
          @command="handleSwitchTenant"
        >
          <div class="tenant-switcher">
            <Building2 :size="16" />
            <span class="tenant-name">
              {{ tenantStore.currentTenant?.name || '选择厂区' }}
            </span>
            <ChevronDown :size="14" />
          </div>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item
                v-for="tenant in tenantStore.tenants"
                :key="tenant.id"
                :command="tenant.id"
                :class="{ active: tenant.id === tenantStore.currentTenantId }"
              >
                <span class="flex items-center gap-2">
                  <Building2 :size="14" />
                  {{ tenant.name }}
                  <el-tag
                    v-if="tenant.id === tenantStore.currentTenantId"
                    size="small"
                    type="success"
                    effect="light"
                  >
                    当前
                  </el-tag>
                </span>
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>

        <div class="status-indicator">
          <span class="status-dot" :class="connectionStatus"></span>
          <span class="status-label">{{ connectionStatusText }}</span>
        </div>
        <div class="user-info">
          <div class="user-avatar">
            <User :size="18" />
          </div>
          <div class="user-details">
            <span class="username">{{ tenantStore.userInfo?.username || currentUser.username }}</span>
            <span class="user-role">
              <el-tag size="small" :type="roleTagType" effect="dark">
                {{ roleText }}
              </el-tag>
            </span>
          </div>
          <button class="logout-btn" @click="handleLogout" title="退出登录">
            <LogOut :size="16" />
          </button>
        </div>
      </div>
    </header>

    <div class="app-body">
      <aside class="sidebar" v-show="!sidebarCollapsed">
        <DevicePanel
          :devices="devices"
          :temperature-data="temperatureData"
          @refresh="loadDevices"
          @add="showAddDevice = true"
          @select="selectDevice"
        />
      </aside>

      <main class="main-content">
        <div v-show="activeTab === 'monitor'" class="tab-content">
          <Canvas
            ref="canvasRef"
            :devices="devices"
            :temperature-data="temperatureData"
            @save="saveLayout"
            @layout-change="onLayoutChange"
          />
        </div>

        <div v-show="activeTab === 'gateway'" class="tab-content">
          <div class="gateway-dashboard">
            <div class="dashboard-header">
              <h3>
                <Radio :size="20" />
                LoRa 网关监控
              </h3>
              <button class="action-btn" @click="refreshGatewayStats">
                <RefreshCw :size="16" />
                刷新
              </button>
            </div>
            <div class="stats-grid">
              <div class="stat-card">
                <div class="stat-icon packets">
                  <Package :size="24" />
                </div>
                <div class="stat-info">
                  <span class="stat-value">{{ gatewayStats.totalPackets }}</span>
                  <span class="stat-label">接收报文</span>
                </div>
              </div>
              <div class="stat-card">
                <div class="stat-icon success">
                  <CheckCircle :size="24" />
                </div>
                <div class="stat-info">
                  <span class="stat-value">{{ gatewayStats.validPackets }}</span>
                  <span class="stat-label">解析成功</span>
                </div>
              </div>
              <div class="stat-card">
                <div class="stat-icon error">
                  <XCircle :size="24" />
                </div>
                <div class="stat-info">
                  <span class="stat-value">{{ gatewayStats.invalidPackets }}</span>
                  <span class="stat-label">解析失败</span>
                </div>
              </div>
              <div class="stat-card">
                <div class="stat-icon online">
                  <Activity :size="24" />
                </div>
                <div class="stat-info">
                  <span class="stat-value">{{ onlineDeviceCount }}</span>
                  <span class="stat-label">在线设备</span>
                </div>
              </div>
            </div>
            <div class="log-panel">
              <h4>报文转发日志</h4>
              <div class="log-list">
                <div
                  v-for="log in gatewayLogs.slice(-10).reverse()"
                  :key="log.timestamp"
                  class="log-item"
                  :class="log.type"
                >
                  <span class="log-time">{{ formatTime(log.timestamp) }}</span>
                  <span class="log-device">{{ log.deviceCode }}</span>
                  <span class="log-temp">{{ log.temperature.toFixed(1) }}°C</span>
                  <span class="log-status" :class="log.alertLevel">{{ log.status }}</span>
                </div>
                <div v-if="gatewayLogs.length === 0" class="empty-logs">
                  暂无报文数据
                </div>
              </div>
            </div>
          </div>
        </div>

        <div v-show="activeTab === 'alerts'" class="tab-content">
          <div class="alerts-panel">
            <div class="dashboard-header">
              <h3>
                <AlertTriangle :size="20" />
                告警中心
              </h3>
              <div class="alert-filters">
                <button
                  v-for="filter in alertFilters"
                  :key="filter.value"
                  class="filter-btn"
                  :class="{ active: alertFilter === filter.value }"
                  @click="alertFilter = filter.value"
                >
                  {{ filter.label }}
                </button>
              </div>
            </div>
            <div class="alerts-list">
              <div
                v-for="alert in filteredAlerts"
                :key="alert.id"
                class="alert-item"
                :class="[alert.level, { acknowledged: alert.acknowledged }]"
              >
                <div class="alert-header">
                  <span class="alert-level-tag">{{ alert.levelText }}</span>
                  <span class="alert-time">{{ formatTime(alert.timestamp) }}</span>
                </div>
                <div class="alert-content">
                  <span class="alert-device">{{ alert.deviceName }}</span>
                  <span class="alert-message">
                    {{ alert.message }} 当前: {{ alert.value.toFixed(1) }}°C / 阈值: {{ alert.threshold }}°C
                  </span>
                </div>
                <button
                  v-if="!alert.acknowledged"
                  class="ack-btn"
                  @click="acknowledgeAlert(alert.id)"
                >
                  确认告警
                </button>
              </div>
              <div v-if="filteredAlerts.length === 0" class="empty-alerts">
                <CheckCircle :size="48" />
                <p>暂无告警信息</p>
              </div>
            </div>
          </div>
        </div>
      </main>
    </div>

    <div v-if="showAddDevice" class="modal-overlay" @click="showAddDevice = false">
      <div class="modal-content" @click.stop>
        <h3>添加测温设备</h3>
        <div class="form-group">
          <label>设备名称</label>
          <input v-model="newDevice.name" type="text" class="form-input" placeholder="请输入设备名称" />
        </div>
        <div class="form-group">
          <label>设备编号</label>
          <input v-model="newDevice.deviceCode" type="text" class="form-input" placeholder="请输入设备编号" />
        </div>
        <div class="form-group">
          <label>LoRa 地址</label>
          <input v-model="newDevice.loraAddr" type="text" class="form-input" placeholder="请输入 LoRa 地址" />
        </div>
        <div class="form-group">
          <label>安装位置</label>
          <input v-model="newDevice.location" type="text" class="form-input" placeholder="请输入安装位置" />
        </div>
        <div class="form-group">
          <label>告警阈值 (°C)</label>
          <input v-model.number="newDevice.threshold" type="number" class="form-input" placeholder="80" />
        </div>
        <div class="modal-actions">
          <button class="btn-cancel" @click="showAddDevice = false">取消</button>
          <button class="btn-confirm" @click="addDevice">确认添加</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Menu, Zap, User, LogOut, LayoutDashboard, Radio, AlertTriangle,
  RefreshCw, Package, CheckCircle, XCircle, Activity, Building2, ChevronDown
} from 'lucide-vue-next'
import { Canvas } from './canvas'
import DevicePanel from './device/DevicePanel.vue'
import { DataTransformer } from './parser/DataTransformer'
import { useTenantStore } from './stores/tenant'

const router = useRouter()
const tenantStore = useTenantStore()

const canvasRef = ref(null)
const sidebarCollapsed = ref(false)
const activeTab = ref('monitor')
const showAddDevice = ref(false)
const alertFilter = ref('all')
const connectionStatus = ref('online')

const currentUser = reactive({
  id: 'user_001',
  username: 'admin',
  role: 'admin'
})

const tabs = [
  { id: 'monitor', label: '监控画布', icon: LayoutDashboard },
  { id: 'gateway', label: '网关监控', icon: Radio },
  { id: 'alerts', label: '告警中心', icon: AlertTriangle }
]

const alertFilters = [
  { label: '全部', value: 'all' },
  { label: '未确认', value: 'unack' },
  { label: '严重', value: 'critical' },
  { label: '预警', value: 'warning' }
]

const devices = ref([])
const temperatureData = ref({})
const gatewayLogs = ref([])
const alerts = ref([])

const gatewayStats = reactive({
  totalPackets: 0,
  validPackets: 0,
  invalidPackets: 0,
  checksumErrors: 0
})

const newDevice = reactive({
  name: '',
  deviceCode: '',
  loraAddr: '',
  location: '',
  threshold: 80
})

const dataTransformer = new DataTransformer()

const connectionStatusText = computed(() => {
  const map = { online: '已连接', offline: '已断开', reconnecting: '重连中' }
  return map[connectionStatus.value]
})

const roleText = computed(() => {
  if (tenantStore.isGlobalAdmin) return '全局管理员'
  const tenantRoles = tenantStore.userInfo?.tenantRoles || {}
  const currentRole = tenantRoles[tenantStore.currentTenantId] || tenantStore.userInfo?.role
  const roleMap = { admin: '管理员', engineer: '工程师', viewer: '查看者' }
  return roleMap[currentRole] || currentRole
})

const roleTagType = computed(() => {
  if (tenantStore.isGlobalAdmin) return 'danger'
  const tenantRoles = tenantStore.userInfo?.tenantRoles || {}
  const currentRole = tenantRoles[tenantStore.currentTenantId] || tenantStore.userInfo?.role
  const typeMap = { admin: 'danger', engineer: 'warning', viewer: 'info' }
  return typeMap[currentRole] || 'info'
})

const canEdit = computed(() => tenantStore.canEdit())
const canManage = computed(() => tenantStore.canManage())

const onlineDeviceCount = computed(() => {
  return devices.value.filter(d => d.status === 'online').length
})

const filteredAlerts = computed(() => {
  if (alertFilter.value === 'all') return alerts.value
  if (alertFilter.value === 'unack') return alerts.value.filter(a => !a.acknowledged)
  return alerts.value.filter(a => a.level === alertFilter.value)
})

function formatTime(timestamp) {
  return new Date(timestamp).toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit'
  })
}

function loadDevices() {
  devices.value = [
    {
      id: 'dev_001',
      name: '1#主变高压侧',
      deviceCode: 'A1B2C3D4E5F6',
      loraAddr: '00000001',
      location: '1号主变压器',
      status: 'online',
      currentTemp: 65.5,
      threshold: 80,
      lastUpdate: Date.now(),
      batteryVoltage: 3650,
      signalStrength: -75
    },
    {
      id: 'dev_002',
      name: '2#主变低压侧',
      deviceCode: 'B2C3D4E5F6A1',
      loraAddr: '00000002',
      location: '2号主变压器',
      status: 'online',
      currentTemp: 72.3,
      threshold: 80,
      lastUpdate: Date.now(),
      batteryVoltage: 3580,
      signalStrength: -68
    },
    {
      id: 'dev_003',
      name: '10kV开关柜A相',
      deviceCode: 'C3D4E5F6A1B2',
      loraAddr: '00000003',
      location: '10kV配电室',
      status: 'online',
      currentTemp: 45.2,
      threshold: 75,
      lastUpdate: Date.now(),
      batteryVoltage: 3720,
      signalStrength: -82
    },
    {
      id: 'dev_004',
      name: '10kV开关柜B相',
      deviceCode: 'D4E5F6A1B2C3',
      loraAddr: '00000004',
      location: '10kV配电室',
      status: 'online',
      currentTemp: 82.1,
      threshold: 75,
      lastUpdate: Date.now(),
      batteryVoltage: 3450,
      signalStrength: -70
    },
    {
      id: 'dev_005',
      name: '35kV线路接头',
      deviceCode: 'E5F6A1B2C3D4',
      loraAddr: '00000005',
      location: '35kV出线间隔',
      status: 'offline',
      currentTemp: 0,
      threshold: 80,
      lastUpdate: Date.now() - 3600000,
      batteryVoltage: 0,
      signalStrength: 0
    }
  ]

  dataTransformer.setDeviceMapping(devices.value)

  devices.value.forEach(d => {
    temperatureData.value[d.id] = {
      temperature: d.currentTemp,
      timestamp: d.lastUpdate,
      signalStrength: d.signalStrength,
      batteryVoltage: d.batteryVoltage
    }
  })

  alerts.value = [
    {
      id: 'alert_001',
      deviceId: 'dev_004',
      deviceName: '10kV开关柜B相',
      type: 'over_temp',
      level: 'critical',
      levelText: '严重',
      message: '温度超过告警阈值',
      value: 82.1,
      threshold: 75,
      timestamp: Date.now() - 120000,
      acknowledged: false
    }
  ]
}

function saveLayout(points) {
  console.log('保存画布布局:', points)
}

function onLayoutChange(points) {
  console.log('布局变更:', points)
}

function selectDevice(device) {
  console.log('选中设备:', device)
}

function addDevice() {
  const device = {
    id: 'dev_' + Date.now(),
    ...newDevice,
    status: 'offline',
    currentTemp: 0,
    lastUpdate: Date.now(),
    batteryVoltage: 3700,
    signalStrength: 0
  }
  devices.value.push(device)
  dataTransformer.addDeviceMapping(device.deviceCode, device)
  showAddDevice.value = false
  Object.assign(newDevice, { name: '', deviceCode: '', loraAddr: '', location: '', threshold: 80 })
}

function refreshGatewayStats() {
  console.log('刷新网关统计')
}

function acknowledgeAlert(alertId) {
  const alert = alerts.value.find(a => a.id === alertId)
  if (alert) {
    alert.acknowledged = true
    alert.acknowledgedAt = Date.now()
    alert.acknowledgedBy = currentUser.id
  }
}

async function handleSwitchTenant(tenantId) {
  try {
    await tenantStore.switchTenant(tenantId)
    ElMessage.success('已切换到: ' + tenantStore.currentTenant?.name)
    loadDevices()
    loadLayout()
  } catch (error) {
    console.error('切换厂区失败:', error)
  }
}

async function handleLogout() {
  try {
    await ElMessageBox.confirm('确定要退出登录吗？', '确认退出', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })
    await tenantStore.logout()
    router.push('/login')
  } catch (error) {
    if (error !== 'cancel') {
      console.error('登出失败:', error)
    }
  }
}

async function initApp() {
  if (tenantStore.isLoggedIn && !tenantStore.currentTenantId) {
    try {
      await tenantStore.fetchUserTenants()
    } catch (error) {
      console.error('初始化厂区信息失败:', error)
    }
  }
}

watch(() => tenantStore.currentTenantId, (newVal, oldVal) => {
  if (newVal && newVal !== oldVal) {
    console.log('厂区已切换:', newVal)
  }
})

let simulationInterval = null

function startDataSimulation() {
  simulationInterval = setInterval(() => {
    devices.value.forEach(device => {
      if (device.status === 'online') {
        const change = (Math.random() - 0.5) * 2
        const newTemp = Math.max(20, Math.min(100, device.currentTemp + change))
        device.currentTemp = newTemp

        temperatureData.value[device.id] = {
          temperature: newTemp,
          timestamp: Date.now(),
          signalStrength: device.signalStrength + Math.floor((Math.random() - 0.5) * 5),
          batteryVoltage: device.batteryVoltage
        }

        const logEntry = {
          timestamp: Date.now(),
          deviceCode: device.deviceCode,
          temperature: newTemp,
          alertLevel: newTemp >= device.threshold ? 'critical' : (newTemp >= device.threshold * 0.9 ? 'warning' : 'normal'),
          status: newTemp >= device.threshold ? '告警' : '正常'
        }
        gatewayLogs.value.push(logEntry)
        gatewayStats.totalPackets++
        gatewayStats.validPackets++

        if (newTemp >= device.threshold) {
          const existingAlert = alerts.value.find(
            a => a.deviceId === device.id && !a.acknowledged
          )
          if (!existingAlert) {
            alerts.value.unshift({
              id: 'alert_' + Date.now(),
              deviceId: device.id,
              deviceName: device.name,
              type: 'over_temp',
              level: 'critical',
              levelText: '严重',
              message: '温度超过告警阈值',
              value: newTemp,
              threshold: device.threshold,
              timestamp: Date.now(),
              acknowledged: false
            })
          }
        }
      }
    })

    if (gatewayLogs.value.length > 100) {
      gatewayLogs.value = gatewayLogs.value.slice(-100)
    }
    if (alerts.value.length > 100) {
      alerts.value = alerts.value.slice(0, 100)
    }
  }, 3000)
}

onMounted(async () => {
  tenantStore.restoreFromStorage()
  await initApp()

  loadDevices()
  startDataSimulation()

  if (canvasRef.value) {
    const mockPoints = [
      { id: 'p1', deviceId: 'dev_001', x: 150, y: 200, width: 80, height: 80, type: 'circle', label: '1#主变高压侧' },
      { id: 'p2', deviceId: 'dev_002', x: 350, y: 200, width: 80, height: 80, type: 'circle', label: '2#主变低压侧' },
      { id: 'p3', deviceId: 'dev_003', x: 550, y: 150, width: 80, height: 80, type: 'rect', label: '10kV开关柜A相' },
      { id: 'p4', deviceId: 'dev_004', x: 550, y: 300, width: 80, height: 80, type: 'rect', label: '10kV开关柜B相' }
    ]
    canvasRef.value.loadLayout(mockPoints)
  }
})

onUnmounted(() => {
  if (simulationInterval) {
    clearInterval(simulationInterval)
  }
})
</script>

<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600;700&family=Noto+Sans+SC:wght@300;400;500;600;700&display=swap');

* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

body {
  font-family: 'Noto Sans SC', sans-serif;
  background: #0f172a;
  color: #e2e8f0;
  overflow: hidden;
}
</style>

<style scoped>
.app-container {
  display: flex;
  flex-direction: column;
  height: 100vh;
  background: #0f172a;
}

.app-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 20px;
  height: 60px;
  background: linear-gradient(90deg, #1e293b 0%, #0f172a 100%);
  border-bottom: 1px solid #334155;
  flex-shrink: 0;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 16px;
}

.toggle-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  background: transparent;
  border: none;
  color: #94a3b8;
  cursor: pointer;
  border-radius: 6px;
  transition: all 0.2s ease;
}

.toggle-btn:hover {
  background: #334155;
  color: #e2e8f0;
}

.logo {
  display: flex;
  align-items: center;
  gap: 10px;
}

.logo-icon {
  color: #3b82f6;
  filter: drop-shadow(0 0 8px rgba(59, 130, 246, 0.5));
}

.logo-text {
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 18px;
  font-weight: 600;
  background: linear-gradient(135deg, #60a5fa 0%, #3b82f6 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}

.header-nav {
  display: flex;
  gap: 4px;
}

.nav-tab {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 20px;
  background: transparent;
  border: none;
  color: #64748b;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 14px;
  cursor: pointer;
  border-radius: 8px;
  transition: all 0.2s ease;
}

.nav-tab:hover {
  background: #1e293b;
  color: #94a3b8;
}

.nav-tab.active {
  background: #3b82f6;
  color: white;
  box-shadow: 0 4px 12px rgba(59, 130, 246, 0.4);
}

.header-right {
  display: flex;
  align-items: center;
  gap: 24px;
}

.status-indicator {
  display: flex;
  align-items: center;
  gap: 8px;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #059669;
  animation: blink 2s ease-in-out infinite;
}

.status-dot.online {
  background: #059669;
  box-shadow: 0 0 8px #059669;
}

.status-dot.offline {
  background: #dc2626;
  box-shadow: 0 0 8px #dc2626;
}

@keyframes blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

.status-label {
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 13px;
  color: #94a3b8;
}

.tenant-switcher {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.2s ease;
  color: #e2e8f0;
}

.tenant-switcher:hover {
  background: #334155;
  border-color: #475569;
}

.tenant-name {
  font-size: 13px;
  font-weight: 500;
  color: #60a5fa;
}

.user-info {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 4px 4px 12px;
  background: #1e293b;
  border-radius: 20px;
  border: 1px solid #334155;
}

.user-avatar {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #3b82f6;
  border-radius: 50%;
  color: white;
}

.user-details {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.username {
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 13px;
  color: #e2e8f0;
}

.user-role {
  display: flex;
}

.logout-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  background: transparent;
  border: none;
  color: #64748b;
  cursor: pointer;
  border-radius: 6px;
  transition: all 0.2s ease;
}

.logout-btn:hover {
  background: #334155;
  color: #dc2626;
}

.app-body {
  display: flex;
  flex: 1;
  overflow: hidden;
}

.sidebar {
  width: 340px;
  flex-shrink: 0;
  border-right: 1px solid #334155;
}

.sidebar-collapsed .sidebar {
  display: none;
}

.main-content {
  flex: 1;
  overflow: hidden;
  position: relative;
}

.tab-content {
  height: 100%;
  display: flex;
  flex-direction: column;
}

.gateway-dashboard,
.alerts-panel {
  height: 100%;
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 20px;
  overflow-y: auto;
}

.dashboard-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.dashboard-header h3 {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 0;
  color: #e2e8f0;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 18px;
}

.action-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  background: transparent;
  border: 1px solid #334155;
  border-radius: 6px;
  color: #94a3b8;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.action-btn:hover {
  border-color: #3b82f6;
  color: #3b82f6;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
}

.stat-card {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 20px;
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 12px;
  transition: all 0.3s ease;
}

.stat-card:hover {
  border-color: #3b82f6;
  transform: translateY(-2px);
}

.stat-icon {
  width: 56px;
  height: 56px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
}

.stat-icon.packets {
  background: rgba(59, 130, 246, 0.2);
  color: #3b82f6;
}

.stat-icon.success {
  background: rgba(5, 150, 105, 0.2);
  color: #059669;
}

.stat-icon.error {
  background: rgba(220, 38, 38, 0.2);
  color: #dc2626;
}

.stat-icon.online {
  background: rgba(245, 158, 11, 0.2);
  color: #f59e0b;
}

.stat-info {
  display: flex;
  flex-direction: column;
}

.stat-value {
  font-family: 'JetBrains Mono', monospace;
  font-size: 28px;
  font-weight: 700;
  color: #e2e8f0;
}

.stat-label {
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 13px;
  color: #64748b;
  margin-top: 4px;
}

.log-panel {
  flex: 1;
  display: flex;
  flex-direction: column;
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 12px;
  padding: 16px;
  min-height: 0;
}

.log-panel h4 {
  margin: 0 0 12px 0;
  color: #e2e8f0;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 15px;
}

.log-list {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.log-list::-webkit-scrollbar {
  width: 6px;
}

.log-list::-webkit-scrollbar-track {
  background: #0f172a;
}

.log-list::-webkit-scrollbar-thumb {
  background: #334155;
  border-radius: 3px;
}

.log-item {
  display: grid;
  grid-template-columns: 100px 150px 100px 80px;
  gap: 16px;
  padding: 10px 14px;
  background: #0f172a;
  border-radius: 6px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  border-left: 3px solid #334155;
}

.log-item.normal {
  border-left-color: #059669;
}

.log-item.warning {
  border-left-color: #f59e0b;
}

.log-item.critical {
  border-left-color: #dc2626;
  background: rgba(220, 38, 38, 0.1);
}

.log-time {
  color: #64748b;
}

.log-device {
  color: #94a3b8;
}

.log-temp {
  color: #e2e8f0;
  font-weight: 600;
}

.log-status {
  font-weight: 600;
}

.log-status.normal {
  color: #059669;
}

.log-status.warning {
  color: #f59e0b;
}

.log-status.critical {
  color: #dc2626;
}

.empty-logs {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: #64748b;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 14px;
}

.alert-filters {
  display: flex;
  gap: 8px;
}

.filter-btn {
  padding: 6px 16px;
  background: transparent;
  border: 1px solid #334155;
  border-radius: 6px;
  color: #64748b;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.filter-btn:hover {
  border-color: #3b82f6;
  color: #94a3b8;
}

.filter-btn.active {
  background: #3b82f6;
  border-color: #3b82f6;
  color: white;
}

.alerts-list {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 12px;
  overflow-y: auto;
}

.alerts-list::-webkit-scrollbar {
  width: 6px;
}

.alerts-list::-webkit-scrollbar-track {
  background: #0f172a;
}

.alerts-list::-webkit-scrollbar-thumb {
  background: #334155;
  border-radius: 3px;
}

.alert-item {
  padding: 16px;
  background: #1e293b;
  border: 1px solid #334155;
  border-left: 4px solid #334155;
  border-radius: 8px;
  transition: all 0.2s ease;
}

.alert-item.warning {
  border-left-color: #f59e0b;
}

.alert-item.critical {
  border-left-color: #dc2626;
  animation: alertPulse 2s ease-in-out infinite;
}

@keyframes alertPulse {
  0%, 100% { box-shadow: 0 0 0 0 rgba(220, 38, 38, 0.4); }
  50% { box-shadow: 0 0 0 8px rgba(220, 38, 38, 0); }
}

.alert-item.acknowledged {
  opacity: 0.6;
}

.alert-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.alert-level-tag {
  padding: 2px 10px;
  border-radius: 4px;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 11px;
  font-weight: 500;
}

.alert-item.warning .alert-level-tag {
  background: rgba(245, 158, 11, 0.2);
  color: #f59e0b;
}

.alert-item.critical .alert-level-tag {
  background: rgba(220, 38, 38, 0.2);
  color: #dc2626;
}

.alert-time {
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  color: #64748b;
}

.alert-content {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.alert-device {
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 14px;
  font-weight: 500;
  color: #e2e8f0;
}

.alert-message {
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 13px;
  color: #94a3b8;
}

.ack-btn {
  margin-top: 12px;
  padding: 6px 16px;
  background: #3b82f6;
  border: none;
  border-radius: 4px;
  color: white;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.ack-btn:hover {
  background: #2563eb;
}

.empty-alerts {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #64748b;
  gap: 12px;
}

.empty-alerts svg {
  color: #059669;
  opacity: 0.5;
}

.empty-alerts p {
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 14px;
  margin: 0;
}

.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.7);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.modal-content {
  width: 420px;
  padding: 24px;
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 12px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5);
}

.modal-content h3 {
  margin: 0 0 20px 0;
  color: #e2e8f0;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 18px;
}

.form-group {
  margin-bottom: 16px;
}

.form-group label {
  display: block;
  margin-bottom: 6px;
  color: #94a3b8;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 13px;
}

.form-input {
  width: 100%;
  padding: 10px 14px;
  background: #0f172a;
  border: 1px solid #334155;
  border-radius: 6px;
  color: #e2e8f0;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 14px;
  box-sizing: border-box;
  transition: all 0.2s ease;
}

.form-input:focus {
  outline: none;
  border-color: #3b82f6;
}

.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  margin-top: 24px;
}

.btn-cancel {
  padding: 10px 20px;
  background: transparent;
  border: 1px solid #334155;
  border-radius: 6px;
  color: #94a3b8;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-cancel:hover {
  background: #334155;
}

.btn-confirm {
  padding: 10px 20px;
  background: #3b82f6;
  border: none;
  border-radius: 6px;
  color: white;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-confirm:hover {
  background: #2563eb;
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(59, 130, 246, 0.4);
}
</style>
