import { createApp } from 'vue'
import './style.css'
import App from './App.vue'
import router from './router'
import { pinia } from './stores'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import zhCn from 'element-plus/dist/locale/zh-cn.mjs'

const app = createApp(App)

app.use(pinia)
app.use(router)
app.use(ElementPlus, { locale: zhCn })

app.mount('#app')

console.log('[电力测温监控系统] 前端已启动')
console.log('[系统信息] 支持拖拽式组态画布、LoRa 网关报文解析、InfluxDB 数据持久化')
console.log('[多租户支持] 已启用厂区权限隔离机制')
