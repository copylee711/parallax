// 极简路由：只有 3 个页面，不引入 vue-router。后端对非 /api 路径一律返回 index.html。
import { ref } from 'vue'

export type Route = { name: 'home' } | { name: 'topic'; id: string } | { name: 'about' } | { name: 'lab' } | { name: 'missing' }

function parse(path: string): Route {
  if (path === '/' || path === '') return { name: 'home' }
  if (path === '/about') return { name: 'about' }
  if (path === '/lab/planb') return { name: 'lab' }   // 主题 Plan B 原型（05），不挂入口
  const m = path.match(/^\/t\/([\w-]+)\/?$/)
  if (m) return { name: 'topic', id: m[1] }
  return { name: 'missing' }
}

export const route = ref<Route>(parse(location.pathname))

export function go(path: string) {
  if (path === location.pathname) return
  history.pushState(null, '', path)
  route.value = parse(location.pathname)
  window.scrollTo({ top: 0 })
}

window.addEventListener('popstate', () => { route.value = parse(location.pathname) })

/** 站内链接统一走这个，保留新标签页打开等浏览器默认行为 */
export function linkClick(e: MouseEvent, path: string) {
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
  e.preventDefault()
  go(path)
}
