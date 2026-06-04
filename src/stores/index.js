import { createPinia } from 'pinia'
import { useTenantStore } from './tenant'

const pinia = createPinia()

export { pinia, useTenantStore }
