// 极简路由：只有几个页面，不引入 vue-router。后端对非 /api 路径一律返回 index.html。
// 离线演示版（单个 HTML，以 file:// 打开）没有路径可用，改用 #/t/{id} 这样的哈希地址。
import { ref } from 'vue'

const HASH = import.meta.env.MODE === 'offline'

/** 当前站内地址（路径 + 查询串），线上取 pathname，离线版取 # 后面的部分 */
export function here(): string {
  return HASH ? (location.hash.slice(1) || '/') : location.pathname + location.search
}

/** 当前地址的查询参数 */
export function query(): URLSearchParams {
  return new URLSearchParams(here().split('?')[1] ?? '')
}

/** 站内路径对应的 href：离线版加 # */
export const href = (path: string) => (HASH ? '#' + path : path)

/** 只换地址、不换页（快答拿到 id 后用） */
export function replacePath(path: string) {
  history.replaceState(null, '', href(path))
}

export type Route = { name: 'home' } | { name: 'topic'; id: string } | { name: 'quick'; id: string | null; q: string | null }
  | { name: 'about' } | { name: 'activate' } | { name: 'missing' }

function parse(full: string): Route {
  const path = full.split('?')[0]
  if (path === '/' || path === '') return { name: 'home' }
  if (path === '/about') return { name: 'about' }
  if (path === '/activate') return { name: 'activate' }
  if (path === '/lab/planb') return { name: 'home' }   // 原型地址已发给队友，转到首页
  // 快答：/q?q=问题 现场生成，拿到 id 后地址换成 /q/{id}（可分享、刷新后从库里读）
  if (path === '/q') return { name: 'quick', id: null, q: new URLSearchParams(full.split('?')[1] ?? '').get('q') }
  const qm = path.match(/^\/q\/([\w-]+)\/?$/)
  if (qm) return { name: 'quick', id: qm[1], q: null }
  const m = path.match(/^\/t\/([\w-]+)\/?$/)
  if (m) return { name: 'topic', id: m[1] }
  return { name: 'missing' }
}

export const route = ref<Route>(parse(here()))

export function go(path: string) {
  if (path === here()) return
  history.pushState(null, '', href(path))
  route.value = parse(here())
  window.scrollTo({ top: 0 })
}

window.addEventListener('popstate', () => { route.value = parse(here()) })
if (HASH) window.addEventListener('hashchange', () => { route.value = parse(here()) })

/** 站内链接统一走这个，保留新标签页打开等浏览器默认行为 */
export function linkClick(e: MouseEvent, path: string) {
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
  e.preventDefault()
  go(path)
}
