// 艺术字里三颗小行星的地貌（规格 05 §7）：海洋星、岩石卫星、气态巨行星。
// 纹理是一条横向循环的带子（周期 TILE），在球面裁切里缓慢平移，看起来像在自转；明暗、边缘光另画在上面不动。
// 只输出 SVG 片段字符串，颜色全用 currentColor（行星的主色）、--pl-light（云、高光）和 --pl-shade（暗部），
// 这两个变量由 Wordmark 按主题给：深色主题暗部就是底色，浅色主题暗部仍是深色、云仍是白色，不会反相。
// 种子固定，每次打开长得一样。
import { rand } from './rng'

export type SkinKind = 'ocean' | 'rock' | 'gas'
export const TILE = 76          // 纹理一圈的宽度（SVG 单位）
const R = 36                    // 球半径（与 Wordmark 里一致）

const INK = 'var(--pl-light)'
const DARK = 'var(--pl-shade)'
const f = (n: number) => +n.toFixed(1)

/** 不规则的团块：极坐标下半径带两三阶起伏 */
function blob(r: () => number, cx: number, cy: number, rad: number, squash = 1) {
  const k1 = 2 + Math.floor(r() * 2), k2 = 4 + Math.floor(r() * 3), p1 = r() * 6, p2 = r() * 6, n = 18
  let d = ''
  for (let i = 0; i < n; i++) {
    const a = (i / n) * Math.PI * 2
    const rr = rad * (1 + 0.22 * Math.sin(a * k1 + p1) + 0.12 * Math.sin(a * k2 + p2))
    d += (i ? 'L' : 'M') + f(cx + Math.cos(a) * rr) + ' ' + f(cy + Math.sin(a) * rr * squash)
  }
  return d + 'Z'
}

/** 纬度 → 球面上的 y：越靠两极越挤 */
const latY = (lat: number) => R * Math.sin(lat)

/** 一个周期内的纹理；横向超出 [0, TILE) 的部分由相邻周期自然接上 */
function tile(kind: SkinKind, r: () => number): string {
  const out: string[] = []
  if (kind === 'gas') {
    // 纬向条带：边缘是整周期的正弦波，首尾相接
    const tones = [
      ['currentColor', 0.7], [DARK, 0.28], [INK, 0.13], ['currentColor', 0.45], [DARK, 0.2], [INK, 0.2], [DARK, 0.34],
    ] as const
    let lat = -1.45, i = 0
    while (lat < 1.45) {
      const h = 0.14 + r() * 0.22
      const [fill, op] = tones[i++ % tones.length]
      const amp = 0.6 + r() * 1.6, k = 1 + Math.floor(r() * 3), ph = r() * 6
      const y0 = latY(lat), y1 = latY(Math.min(lat + h, 1.5))
      let d = ''
      for (let x = 0; x <= TILE; x += 4) d += (x ? 'L' : 'M') + x + ' ' + f(y0 + amp * Math.sin((x / TILE) * k * Math.PI * 2 + ph))
      for (let x = TILE; x >= 0; x -= 4) d += 'L' + x + ' ' + f(y1 + amp * Math.sin((x / TILE) * k * Math.PI * 2 + ph + 1.3))
      out.push(`<path d="${d}Z" fill="${fill}" fill-opacity="${op}"/>`)
      lat += h
    }
    // 大红斑式的风暴眼，外一圈暗、里面亮
    const sx = TILE * 0.62, sy = latY(0.36)
    out.push(`<ellipse cx="${sx}" cy="${f(sy)}" rx="8.5" ry="4.6" fill="${DARK}" fill-opacity=".32"/>`)
    out.push(`<ellipse cx="${sx}" cy="${f(sy)}" rx="6" ry="3" fill="currentColor" fill-opacity=".85"/>`)
    out.push(`<ellipse cx="${sx - 1}" cy="${f(sy - 0.6)}" rx="3" ry="1.4" fill="${INK}" fill-opacity=".35"/>`)
    // 几个小白斑
    for (let j = 0; j < 3; j++) {
      out.push(`<ellipse cx="${f(r() * TILE)}" cy="${f(latY(-0.9 + r() * 0.5))}" rx="${f(1.6 + r() * 1.6)}" ry="1" fill="${INK}" fill-opacity=".4"/>`)
    }
  } else if (kind === 'rock') {
    // 月海：大片暗色团块
    for (let j = 0; j < 3; j++) {
      out.push(`<path d="${blob(r, r() * TILE, -18 + r() * 34, 7 + r() * 7, 0.75)}" fill="${DARK}" fill-opacity="${f(0.22 + r() * 0.16)}"/>`)
    }
    // 环形山：坑底暗、左上内壁背光，右下坑沿受光
    for (let j = 0; j < 9; j++) {
      const cx = r() * TILE, cy = -30 + r() * 60, cr = j < 2 ? 4 + r() * 2.5 : 1.2 + r() * 2.4
      out.push(`<circle cx="${f(cx)}" cy="${f(cy)}" r="${f(cr)}" fill="${DARK}" fill-opacity=".34"/>`)
      out.push(`<path d="M${f(cx - cr * 0.8)} ${f(cy + cr * 0.6)}A${f(cr)} ${f(cr)} 0 0 0 ${f(cx + cr * 0.6)} ${f(cy - cr * 0.8)}" fill="none" stroke="${INK}" stroke-opacity=".38" stroke-width="${f(0.5 + cr * 0.12)}"/>`)
    }
    // 细碎的小坑
    for (let j = 0; j < 14; j++) {
      out.push(`<circle cx="${f(r() * TILE)}" cy="${f(-33 + r() * 66)}" r="${f(0.4 + r() * 0.7)}" fill="${DARK}" fill-opacity=".4"/>`)
    }
  } else {
    // 海洋星：几块亮色陆地 + 一道道白色云带，外加一个气旋
    for (let j = 0; j < 3; j++) {
      out.push(`<path d="${blob(r, r() * TILE, -20 + r() * 40, 5 + r() * 6, 0.8)}" fill="${INK}" fill-opacity=".16"/>`)
    }
    for (let j = 0; j < 7; j++) {
      const x0 = r() * TILE, y0 = latY(-1.1 + r() * 2.2), len = 16 + r() * 26, amp = 1 + r() * 2.5
      let d = ''
      for (let s = 0; s <= 8; s++) d += (s ? 'L' : 'M') + f(x0 + (len * s) / 8) + ' ' + f(y0 + amp * Math.sin(s * 0.9 + j))
      out.push(`<path d="${d}" fill="none" stroke="${INK}" stroke-opacity="${f(0.28 + r() * 0.3)}" stroke-width="${f(1.2 + r() * 1.8)}" stroke-linecap="round"/>`)
    }
    // 气旋：几段收紧的弧
    const cx = TILE * 0.3, cy = latY(0.42)
    let d = ''
    for (let s = 0; s <= 28; s++) {
      const a = s * 0.42, rr = 7 - s * 0.22
      d += (s ? 'L' : 'M') + f(cx + Math.cos(a) * rr) + ' ' + f(cy + Math.sin(a) * rr * 0.6)
    }
    out.push(`<path d="${d}" fill="none" stroke="${INK}" stroke-opacity=".45" stroke-width="1.3" stroke-linecap="round"/>`)
  }
  return out.join('')
}

/** 循环带子：同一周期复制几份，覆盖平移一整圈时球面需要的横向范围 */
export function skin(kind: SkinKind, seed: string): string {
  const t = tile(kind, rand('planet-' + seed))
  return [-2, -1, 0, 1].map(k => `<g transform="translate(${k * TILE} 0)">${t}</g>`).join('')
}
