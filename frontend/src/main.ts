import { createApp } from 'vue'
import './style.css'
import './lib/theme'   // 最先设好 data-theme，避免首屏闪一下深色
import App from './App.vue'
import { reveal } from './lib/reveal'

// 刷新或进入页面一律从顶部开始：浏览器默认会把刷新前的滚动位置还原回来，
// 首页主视觉（星球、刘看山）只在顶部看着完整
if ('scrollRestoration' in history) history.scrollRestoration = 'manual'
window.scrollTo(0, 0)

createApp(App).directive('reveal', reveal).mount('#app')
import('./fonts')
