// 明暗主题（规格 05 §3.1）：深色是夜空，亮色是冷调纯白的"星图集"（参考 GitHub Universe 的白）。
// CSS 走 style.css 的变量；画布与 3D 场景用这里的 pal() 取色和混合方式。
// 首页、快答、关于页只用 CSS 变量和会监听 theme 的画布，换主题就地换色、不刷新。
// 星图与巡航的 3D 场景、透镜卡片色是模块加载时算好的常量：这些模块加载时调用 bakesTheme() 登记，
// 登记过（也就是本次浏览打开过星图或分析页）再换主题时才刷新页面，让常量按新主题重新求值。
// 只做类型导入：main.ts 最先加载本文件，真的导入 three.js 会让首屏等它下载完
import type { Blending } from 'three'
import { ref } from 'vue'

// three.js 的混合常量（THREE.NormalBlending = 1、THREE.AdditiveBlending = 2）
const NORMAL = 1 as Blending, ADDITIVE = 2 as Blending

export type Theme = 'dark' | 'light'
const KEY = 'parallax.theme'

function initial(): Theme {
  try {
    const saved = localStorage.getItem(KEY)
    if (saved === 'dark' || saved === 'light') return saved
  } catch { /* 读不到就跟随系统 */ }
  return matchMedia?.('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
}

export const theme = ref<Theme>(initial())
document.documentElement.dataset.theme = theme.value

let baked = false
/** 把主题色算成模块常量的模块（3D 场景、透镜）在加载时调用：之后换主题需要刷新页面 */
export function bakesTheme() { baked = true }

export function setTheme(t: Theme) {
  if (t === theme.value) return
  try { localStorage.setItem(KEY, t) } catch { /* 存不了就只换这一次 */ }
  // 先换 CSS 变量，页面立刻变色；加载过 3D 场景或透镜时再刷新，让它们按新调色板重建
  document.documentElement.dataset.theme = t
  theme.value = t
  if (baked) setTimeout(() => location.reload(), 180)
}
export const isLight = () => theme.value === 'light'

export interface Palette {
  light: boolean
  /** 正文前景、高光、细线、尘埃星 */
  ink: string; hi: string; line: string; dust: string
  sup: string; opp: string
  camps: string[]
  /** "R,G,B" 形式，给 2D 画布拼 rgba 用 */
  fgRgb: string; hiRgb: string
  /** 发光点、光晕用的混合方式：夜空里叠加发光，纸上普通覆盖 */
  blend: Blending
  /** 光晕强度系数 */
  glow: number
}

const DARK: Palette = {
  light: false, ink: '#e6edf3', hi: '#f0f6fc', line: '#c9d1d9', dust: '#8b949e', sup: '#3fb950', opp: '#f85149',
  camps: ['#56d4dd', '#f0883e', '#a371f7', '#e3b341'], fgRgb: '230,237,243', hiRgb: '240,246,252',
  blend: ADDITIVE, glow: 1,
}
const LIGHT: Palette = {
  light: true, ink: '#1f2328', hi: '#0d1117', line: '#59636e', dust: '#9aa3ad', sup: '#1a7f37', opp: '#cf222e',
  camps: ['#0a7d86', '#bc4c00', '#8250df', '#9a6700'], fgRgb: '31,35,40', hiRgb: '13,17,23',
  blend: NORMAL, glow: 0.35,
}

export const pal = (): Palette => (isLight() ? LIGHT : DARK)

/** 深色版颜色 → 当前主题下的颜色（场景里散落的个别写死颜色用它换） */
const MAP: Record<string, string> = Object.fromEntries(DARK.camps.map((c, i) => [c, LIGHT.camps[i]]))
Object.assign(MAP, {
  '#e6edf3': LIGHT.ink, '#f0f6fc': LIGHT.hi, '#c9d1d9': LIGHT.line, '#8b949e': LIGHT.dust, '#ffffff': LIGHT.hi, '#fff': LIGHT.hi,
  '#3fb950': LIGHT.sup, '#f85149': LIGHT.opp, '#9be9a8': '#116329', '#ffa198': '#a40e26', '#7ee787': '#1a7f37',
  // 透镜色
  '#f0c06e': '#9a6a00', '#d2a8ff': '#7c4dce', '#79c0ff': '#0969da', '#ffa657': '#bc4c00', '#ff9bce': '#bf3989',
  '#0a0c10': '#ffffff', '#0b0d11': '#ffffff', '#3f8f96': '#2f6f75', '#e3b341': '#9a6a00',
})
export function tc(c: string): string {
  return isLight() ? (MAP[c.toLowerCase()] ?? c) : c
}
export function tcHex(n: number): number {
  return isLight() ? parseInt(tc('#' + n.toString(16).padStart(6, '0')).slice(1), 16) : n
}
