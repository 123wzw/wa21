import { createRouter, createWebHistory } from 'vue-router'
import HomePage from '@/pages/HomePage.vue'
import LoginPage from '@/pages/LoginPage.vue'
import { useTenantStore } from '@/stores/tenant'

const routes = [
  {
    path: '/login',
    name: 'login',
    component: LoginPage,
    meta: { requiresAuth: false, title: '登录' }
  },
  {
    path: '/',
    name: 'home',
    component: HomePage,
    meta: { requiresAuth: true, title: '监控主页' }
  },
  {
    path: '/canvas',
    name: 'canvas',
    component: HomePage,
    meta: { requiresAuth: true, title: '组态画布' }
  },
  {
    path: '/devices',
    name: 'devices',
    component: HomePage,
    meta: { requiresAuth: true, title: '设备管理' }
  },
  {
    path: '/alerts',
    name: 'alerts',
    component: HomePage,
    meta: { requiresAuth: true, title: '告警中心' }
  },
  {
    path: '/about',
    name: 'about',
    component: {
      template: '<div class="text-center text-xl p-8">About Page - Coming Soon</div>',
    },
    meta: { requiresAuth: false }
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach(async (to, from, next) => {
  const tenantStore = useTenantStore()

  if (!tenantStore.isLoggedIn && tenantStore.token) {
    tenantStore.restoreFromStorage()
  }

  if (to.meta.requiresAuth && !tenantStore.isLoggedIn) {
    next({
      path: '/login',
      query: { redirect: to.fullPath }
    })
    return
  }

  if (to.path === '/login' && tenantStore.isLoggedIn) {
    next('/')
    return
  }

  if (to.meta.requiresAuth && tenantStore.isLoggedIn && !tenantStore.currentTenantId) {
    try {
      await tenantStore.fetchUserTenants()
    } catch (error) {
      console.error('获取厂区信息失败:', error)
    }
  }

  if (to.meta.title) {
    document.title = `${to.meta.title} - 电力无源测温监控系统`
  }

  next()
})

export default router
