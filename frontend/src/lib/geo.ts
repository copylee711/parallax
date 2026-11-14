// 主图用的小工具：命题外形（颜色之外的第二种编码）、确定性随机、阵营左右顺序。
import type { Answer, Camp, PropType, Proposition, Topic } from '../api'
import { contourDensity, type ContourMultiPolygon } from 'd3-contour'
import { geoPath } from 'd3-geo'

export function shape(type: PropType, cx: number, cy: number, r: number): string {
  switch (type) {
    case 'fact':
      return `M${cx - r},${cy}a${r},${r} 0 1,0 ${2 * r},0a${r},${r} 0 1,0 ${-2 * r},0`
    case 'value':
      return `M${cx},${cy - r * 1.25}L${cx + r * 1.25},${cy}L${cx},${cy + r * 1.25}L${cx - r * 1.25},${cy}Z`
    case 'definition':
      return `M${cx - r},${cy - r}h${2 * r}v${2 * r}h${-2 * r}Z`
    case 'prediction':
      return `M${cx},${cy - r * 1.3}L${cx + r * 1.2},${cy + r * 0.8}L${cx - r * 1.2},${cy + r * 0.8}Z`
  }
}

export const nodeR = (p: Proposition) => 4 + Math.sqrt(p.stated_by) * 0.9

/** 由字符串得到稳定的伪随机数，保证同一议题每次画出来一样 */
export function hash01(s: string, salt = 0): number {
  let h = 2166136261 ^ salt
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619)
  return ((h >>> 0) % 100000) / 100000
}

/** 近似正态（Irwin–Hall），范围约 ±2.4 */
export function gaussFrom(s: string): number {
  return (hash01(s, 1) + hash01(s, 2) + hash01(s, 3) + hash01(s, 4) - 2) * 1.7
}

export interface CampView extends Camp { center: number; side: 'left' | 'right' | 'mid' }

/** 按阵营成员在阵营轴上的平均位置从左到右排列 */
export function orderedCamps(t: Topic): CampView[] {
  const sum: Record<string, [number, number]> = {}
  for (const a of t.answers) {
    if (!a.camp || a.x == null) continue
    const s = (sum[a.camp] ??= [0, 0])
    s[0] += a.x
    s[1] += 1
  }
  const list = t.camps.map(c => ({ ...c, center: sum[c.id] ? sum[c.id][0] / sum[c.id][1] : 0.5, side: 'mid' as CampView['side'] }))
  list.sort((a, b) => a.center - b.center)
  if (list.length >= 2) {
    list[0].side = 'left'
    list[list.length - 1].side = 'right'
  }
  return list
}

export const hasCamps = (t: Topic) => t.sample_ok && t.camps.length >= 2 && t.camp_strength !== 'none'

export const dotR = (a: Answer) => 1.8 + Math.log10(1 + a.votes) * 0.95

export function stanceOf(a: Answer, pid: string | null): 'sup' | 'opp' | 'dim' | '' {
  if (!pid) return ''
  const s = a.stances[pid]
  return s === 1 ? 'sup' : s === -1 ? 'opp' : 'dim'
}

/** 同一阵营在某命题上的支持率；该阵营表态不足 3 个时为 null */
export function campRate(p: Proposition, camp: string, key: 'support' | 'oppose' = 'support'): number | null {
  const s = p.by_camp[camp]
  return s && s.stated >= 3 ? s[key] : null
}

// ---------------------------------------------------------------- 主图布局（RidgeMap 与分析中的过渡共用）

export const MAP_W = 1050
const X0 = 100, XW = 850
export const px = (x: number) => X0 + x * XW

// free：分了阵营的议题里，表态太少、没归入任何一方的回答。画成空心点，不参与画山，否则会被误读成第三座山
export interface MapPt { a: Answer; x: number; y: number; level: number; free: boolean }
export interface MapLayout {
  W: number; H: number; YC: number; LABEL_H: number
  pts: MapPt[]
  levels: { d: string; i: number; n: number }[]
}

/** 偶奇规则判断点是否落在多边形里（含洞） */
function inside(mp: ContourMultiPolygon, x: number, y: number): boolean {
  let c = false
  for (const poly of mp.coordinates) for (const ring of poly) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i], [xj, yj] = ring[j]
      if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c
    }
  }
  return c
}

export function mapLayout(t: Topic, consensusCount: number, split: boolean): MapLayout {
  const LABEL_H = split ? Math.max(1, consensusCount) * 26 + 56 : 20
  const YC = LABEL_H + 190
  const H = YC + 225
  const raw = t.answers.map(a => {
    const ax = a.x ?? 0.5 + gaussFrom(a.id + 'x') * 0.12
    return {
      a,
      x: px(Math.max(0, Math.min(1, ax))) + gaussFrom(a.id + 'j') * 5,
      y: YC + Math.max(-2.2, Math.min(2.2, gaussFrom(a.id))) * 68,
      level: 0,
      free: split && !a.camp,
    }
  })
  const cs = contourDensity<MapPt>().x(d => d.x).y(d => d.y).weight(d => (d.free ? 0 : 1 + Math.log10(1 + d.a.votes)))
    .size([MAP_W, H]).bandwidth(40).thresholds(12)(raw)
  // 每个回答点落在它所在的最高一层等高线上，立体时跟着那一层抬起来
  for (const p of raw) {
    let lv = 0
    for (let i = cs.length - 1; i >= 0; i--) if (inside(cs[i], p.x, p.y)) { lv = i; break }
    p.level = lv
  }
  const path = geoPath()
  return { W: MAP_W, H, YC, LABEL_H, pts: raw, levels: cs.map((c, i) => ({ d: path(c) ?? '', i, n: cs.length })) }
}
