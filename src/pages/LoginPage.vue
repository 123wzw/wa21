<template>
  <div class="min-h-screen bg-gradient-to-br from-slate-900 via-blue-900 to-slate-900 flex items-center justify-center p-4">
    <div class="w-full max-w-md">
      <div class="text-center mb-8">
        <div class="inline-flex items-center justify-center w-16 h-16 rounded-xl bg-blue-600 mb-4">
          <Thermometer class="w-8 h-8 text-white" />
        </div>
        <h1 class="text-3xl font-bold text-white mb-2">电力无源测温监控系统</h1>
        <p class="text-blue-200">Power Passive Temperature Monitoring System</p>
      </div>

      <div class="bg-slate-800/80 backdrop-blur rounded-2xl p-8 shadow-2xl border border-slate-700">
        <h2 class="text-xl font-semibold text-white mb-6 text-center">用户登录</h2>

        <el-form
          ref="loginFormRef"
          :model="loginForm"
          :rules="loginRules"
          class="space-y-5"
          @submit.prevent="handleLogin"
        >
          <el-form-item prop="username">
            <el-input
              v-model="loginForm.username"
              placeholder="请输入用户名"
              size="large"
              :prefix-icon="User"
              class="w-full"
            />
          </el-form-item>

          <el-form-item prop="password">
            <el-input
              v-model="loginForm.password"
              type="password"
              placeholder="请输入密码"
              size="large"
              :prefix-icon="Lock"
              show-password
              class="w-full"
              @keyup.enter="handleLogin"
            />
          </el-form-item>

          <el-button
            type="primary"
            size="large"
            class="w-full h-12 text-base font-medium bg-blue-600 hover:bg-blue-500"
            :loading="loading"
            @click="handleLogin"
          >
            {{ loading ? '登录中...' : '登 录' }}
          </el-button>
        </el-form>

        <div class="mt-6 pt-6 border-t border-slate-700">
          <p class="text-sm text-slate-400 text-center mb-3">测试账号</p>
          <div class="grid grid-cols-3 gap-2 text-xs">
            <div class="bg-slate-700/50 rounded-lg p-3 text-center">
              <p class="text-blue-300 font-medium">admin</p>
              <p class="text-slate-400">admin123</p>
              <p class="text-slate-500 mt-1">全局管理员</p>
            </div>
            <div class="bg-slate-700/50 rounded-lg p-3 text-center">
              <p class="text-blue-300 font-medium">engineer</p>
              <p class="text-slate-400">engineer123</p>
              <p class="text-slate-500 mt-1">厂区1工程师</p>
            </div>
            <div class="bg-slate-700/50 rounded-lg p-3 text-center">
              <p class="text-blue-300 font-medium">viewer</p>
              <p class="text-slate-400">viewer123</p>
              <p class="text-slate-500 mt-1">厂区2查看者</p>
            </div>
          </div>
        </div>
      </div>

      <p class="text-center text-slate-500 text-sm mt-6">
        © 2024 电力无源测温监控系统 v2.0
      </p>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Thermometer, User, Lock } from 'lucide-vue-next'
import { useTenantStore } from '@/stores/tenant'

const tenantStore = useTenantStore()
const route = useRoute()
const router = useRouter()

const loginFormRef = ref()
const loading = ref(false)

const loginForm = reactive({
  username: '',
  password: ''
})

const loginRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }]
}

async function handleLogin() {
  if (!loginFormRef.value) return

  try {
    await loginFormRef.value.validate()
    loading.value = true

    await tenantStore.login(loginForm.username, loginForm.password)

    ElMessage.success('登录成功')

    const redirect = route.query.redirect || '/'
    router.push(redirect)
  } catch (error) {
    console.error('登录失败:', error)
  } finally {
    loading.value = false
  }
}
</script>
