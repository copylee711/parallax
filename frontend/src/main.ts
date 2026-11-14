import { createApp, type Component } from 'vue'
import './style.css'
import App from './App.vue'

// PROTOTYPE 入口：仅开发环境，/?proto=ridgemap 打开 RidgeMap 视觉原型。原型定稿后删除这段。
const proto = import.meta.env.DEV ? new URLSearchParams(location.search).get('proto') : null
// 用 glob 而不是字面量 import：类型检查不跟进原型目录，生产构建里这段被整体剔除（原型数据不进仓库）。
const protos = import.meta.env.DEV ? import.meta.glob('./prototype/*/*Prototype.vue') : {}
const load = proto ? protos[`./prototype/${proto}/${proto[0].toUpperCase()}${proto.slice(1)}Prototype.vue`] : undefined
if (load) {
  load().then(m => createApp((m as { default: Component }).default).mount('#app'))
} else {
  createApp(App).mount('#app')
}
