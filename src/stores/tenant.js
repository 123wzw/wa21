import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import api from '@/utils/request'

export const useTenantStore = defineStore('tenant', () => {
  const tenants = ref([])
  const currentTenant = ref(null)
  const userInfo = ref(null)
  const token = ref(localStorage.getItem('accessToken') || '')

  const isLoggedIn = computed(() => !!token.value && !!userInfo.value)
  const isGlobalAdmin = computed(() => userInfo.value?.isGlobalAdmin || false)
  const currentTenantId = computed(() => currentTenant.value?.id || userInfo.value?.tenantId)

  async function login(username, password) {
    try {
      const res = await api.post('/auth/login', { username, password })
      token.value = res.accessToken
      userInfo.value = res.userInfo
      tenants.value = res.tenants || []
      currentTenant.value = res.currentTenant || null

      localStorage.setItem('accessToken', res.accessToken)
      localStorage.setItem('refreshToken', res.refreshToken)
      localStorage.setItem('userInfo', JSON.stringify(res.userInfo))

      if (currentTenant.value) {
        localStorage.setItem('currentTenant', JSON.stringify(currentTenant.value))
      }

      return res
    } catch (error) {
      console.error('登录失败:', error)
      throw error
    }
  }

  async function logout() {
    try {
      await api.post('/auth/logout')
    } catch (error) {
      console.error('登出失败:', error)
    } finally {
      token.value = ''
      userInfo.value = null
      tenants.value = []
      currentTenant.value = null
      localStorage.removeItem('accessToken')
      localStorage.removeItem('refreshToken')
      localStorage.removeItem('userInfo')
      localStorage.removeItem('currentTenant')
    }
  }

  async function switchTenant(tenantId) {
    try {
      const res = await api.post('/auth/switch-tenant', { tenantId })
      if (res.success) {
        if (res.accessToken) {
          token.value = res.accessToken
          localStorage.setItem('accessToken', res.accessToken)
        }
        currentTenant.value = res.currentTenant
        localStorage.setItem('currentTenant', JSON.stringify(res.currentTenant))
      }
      return res
    } catch (error) {
      console.error('切换厂区失败:', error)
      throw error
    }
  }

  async function fetchUserTenants() {
    try {
      const res = await api.get('/auth/tenants')
      tenants.value = res.tenants || []
      if (res.currentTenant && !currentTenant.value) {
        currentTenant.value = res.currentTenant
      }
      return res
    } catch (error) {
      console.error('获取厂区列表失败:', error)
      throw error
    }
  }

  function restoreFromStorage() {
    const savedToken = localStorage.getItem('accessToken')
    const savedUserInfo = localStorage.getItem('userInfo')
    const savedTenant = localStorage.getItem('currentTenant')

    if (savedToken) {
      token.value = savedToken
    }
    if (savedUserInfo) {
      try {
        userInfo.value = JSON.parse(savedUserInfo)
      } catch (e) {
        console.error('解析用户信息失败:', e)
      }
    }
    if (savedTenant) {
      try {
        currentTenant.value = JSON.parse(savedTenant)
      } catch (e) {
        console.error('解析厂区信息失败:', e)
      }
    }
  }

  function hasPermission(requiredRole, tenantId = null) {
    if (!userInfo.value) return false

    const targetTenant = tenantId || currentTenantId.value
    const tenantRoles = userInfo.value.tenantRoles || {}

    if (isGlobalAdmin.value) return true

    const roleHierarchy = {
      'admin': ['admin', 'engineer', 'viewer'],
      'engineer': ['engineer', 'viewer'],
      'viewer': ['viewer']
    }

    const userRole = targetTenant ? tenantRoles[targetTenant] : userInfo.value.role
    if (!userRole) return false

    return roleHierarchy[userRole]?.includes(requiredRole) || false
  }

  function canEdit() {
    return hasPermission('engineer')
  }

  function canManage() {
    return hasPermission('admin')
  }

  return {
    tenants,
    currentTenant,
    userInfo,
    token,
    isLoggedIn,
    isGlobalAdmin,
    currentTenantId,
    login,
    logout,
    switchTenant,
    fetchUserTenants,
    restoreFromStorage,
    hasPermission,
    canEdit,
    canManage
  }
})
