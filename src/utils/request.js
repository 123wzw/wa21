import axios from 'axios'
import { ElMessage } from 'element-plus'
import { useTenantStore } from '@/stores/tenant'
import router from '@/router'

const request = axios.create({
  baseURL: '/api',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json'
  }
})

request.interceptors.request.use(
  (config) => {
    const tenantStore = useTenantStore()
    if (tenantStore.token) {
      config.headers.Authorization = `Bearer ${tenantStore.token}`
    }
    if (tenantStore.currentTenantId) {
      config.headers['X-Tenant-Id'] = tenantStore.currentTenantId
    }
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

request.interceptors.response.use(
  (response) => {
    return response.data
  },
  async (error) => {
    const tenantStore = useTenantStore()

    if (error.response) {
      const { status } = error.response

      if (status === 401) {
        ElMessage.error('登录已过期，请重新登录')
        tenantStore.logout()
        router.push('/login')
      } else if (status === 403) {
        ElMessage.error('权限不足，无法访问该资源')
      } else if (status === 404) {
        ElMessage.error('请求的资源不存在')
      } else if (status >= 500) {
        ElMessage.error('服务器错误，请稍后重试')
      } else if (error.response.data?.detail) {
        ElMessage.error(error.response.data.detail)
      }
    } else if (error.request) {
      ElMessage.error('网络错误，请检查网络连接')
    } else {
      ElMessage.error(error.message || '请求失败')
    }

    return Promise.reject(error)
  }
)

export default request
