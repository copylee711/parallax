import './boot'   // 必须在第一行：离线演示版的接口拦截
import { createApp } from 'vue'
import './style.css'
// 标题字体 Mona Sans 的拉丁分片随首屏同步加载并预取（其余字体仍在 fonts.ts 里异步加载）
import '@fontsource-variable/mona-sans/standard.css'
import monaLatin from '@fontsource-variable/mona-sans/files/mona-sans-latin-standard-normal.woff2?url'
import './lib/theme'   // 最先设好 data-theme，避免首屏闪一下深色
import App from './App.vue'
import { reveal } from './lib/reveal'
const pre = Object.assign(document.createElement('link'), { rel: 'preload', as: 'font', type: 'font/woff2', href: monaLatin, crossOrigin: 'anonymous' })
document.head.appendChild(pre)

// 刷新或进入页面一律从顶部开始：浏览器默认会把刷新前的滚动位置还原回来，
// 首页主视觉（星球、刘看山）只在顶部看着完整
if ('scrollRestoration' in history) history.scrollRestoration = 'manual'
window.scrollTo(0, 0)

// 零停机发版后，已打开旧页签的用户点到懒加载模块时平滑刷新拿新资源
window.addEventListener('vite:preloadError', () => { location.reload() })

createApp(App).directive('reveal', reveal).mount('#app')
// 离线演示版的中文字体用系统雅黑 / 苹方，不内嵌几十 MB 的 Noto Sans SC
if (import.meta.env.MODE === 'offline') import('@fontsource-variable/jetbrains-mono')
else import('./fonts')
