// 极简路由：只有几个页面，不引入 vue-router。后端对非 /api 路径一律返回 index.html。
import { ref } from 'vue'

export type Route = { name: 'home' } | { name: 'topic'; id: string } | { name: 'quick'; id: string | null; q: string | null }
  | { name: 'about' } | { name: 'activate' } | { name: 'missing' }

function parse(path: string): Route {
  if (path === '/' || path === '') return { name: 'home' }
  if (path === '/about') return { name: 'about' }
  if (path === '/activate') return { name: 'activate' }
  if (path === '/lab/planb') return { name: 'home' }   // 原型地址已发给队友，转到首页
  // 快答：/q?q=问题 现场生成，拿到 id 后地址换成 /q/{id}（可分享、刷新后从库里读）
  if (path === '/q') return { name: 'quick', id: null, q: new URLSearchParams(location.search).get('q') }
  const qm = path.match(/^\/q\/([\w-]+)\/?$/)
  if (qm) return { name: 'quick', id: qm[1], q: null }
  const m = path.match(/^\/t\/([\w-]+)\/?$/)
  if (m) return { name: 'topic', id: m[1] }
  return { name: 'missing' }
}

export const route = ref<Route>(parse(location.pathname))

export function go(path: string) {
  if (path === location.pathname + location.search) return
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
