// 迷你星图（首页议题卡、快答结尾的深研卡、你站哪边的分享卡共用）：
// 每颗星是一个真实回答，按阵营上色；摆法和结果页星图同一套（阵营左右两团，没归队的散在中间一圈）。
import type { Topic } from '../api'
import { api, isFull } from '../api'
import { gauss, planetRadii, rand } from './rng'

export const CAMP_RGB = ['86,212,221', '240,136,62', '163,113,247', '227,179,65']
export interface MiniStar { id: string; x: number; y: number; z: number; c: string; r: number }

// 同一页面里取过的议题不再取第二次
const cache = (globalThis as unknown as { __pxCache?: Map<string, Promise<Topic | null>> }).__pxCache ??= new Map()
export function loadTopic(id: string): Promise<Topic | null> {
  if (!cache.has(id)) cache.set(id, api.topic(id).then(t => (isFull(t) ? t : null)).catch(() => null))
  return cache.get(id)!
}

export function layoutStars(t: Topic): MiniStar[] {
  const k = t.camps.length
  const idx = new Map(t.camps.map((c, i) => [c.id, i]))
  const centers = t.camps.map((_, i) => (k <= 2 ? [k === 1 ? 0 : i === 0 ? -2.8 : 2.8, 0, 0] : [Math.cos((i / k) * Math.PI * 2) * 3.6, 0, Math.sin((i / k) * Math.PI * 2) * 3.6]))
  const radius = planetRadii(t.camps, t.answers)
  return t.answers.map(a => {
    const r = rand(a.id)
    const ci = a.camp != null ? idx.get(a.camp) : undefined
    if (ci !== undefined) {
      const [cx, cy, cz] = centers[ci], R = radius[ci] * 0.4
      return { id: a.id, x: cx + gauss(r) * R, y: cy + gauss(r) * R * 0.8, z: cz + gauss(r) * R, c: CAMP_RGB[ci % 4], r: 1.1 + Math.log10(1 + a.votes) * 0.35 }
    }
    const ang = r() * Math.PI * 2, rad = 1.5 + r() * 5
    return { id: a.id, x: Math.cos(ang) * rad, y: gauss(r) * 0.5, z: Math.sin(ang) * rad * 0.6, c: '139,148,158', r: 0.9 }
  })
}

/** 把星画到 2D 画布上（不清屏）。cx、cy 是中心，unit 是一个场景单位的像素数，angle 是绕竖轴转的角度。
 *  you：你的位置（场景坐标），画成一颗带光晕的白星。 */
export function drawStars(g: CanvasRenderingContext2D, stars: MiniStar[], o: { cx: number; cy: number; unit: number; angle: number; scale?: number; you?: { x: number; y: number; z: number } | null }) {
  const cos = Math.cos(o.angle), sin = Math.sin(o.angle), k = o.scale ?? 1
  const proj = (s: { x: number; y: number; z: number }) => {
    const x = s.x * cos + s.z * sin, z = -s.x * sin + s.z * cos
    const p = 1 / (1 + z * 0.06)
    return { x: o.cx + x * o.unit * p, y: o.cy + (s.y - z * 0.25) * o.unit * p, p }
  }
  for (const s of stars) {
    const q = proj(s)
    g.fillStyle = `rgba(${s.c},${0.55 + 0.35 * q.p})`
    g.beginPath(); g.arc(q.x, q.y, s.r * q.p * 1.7 * k, 0, Math.PI * 2); g.fill()
  }
  if (o.you) {
    const q = proj(o.you)
    const glow = g.createRadialGradient(q.x, q.y, 0, q.x, q.y, 26 * k)
    glow.addColorStop(0, 'rgba(255,255,255,.9)'); glow.addColorStop(.25, 'rgba(255,255,255,.35)'); glow.addColorStop(1, 'rgba(255,255,255,0)')
    g.fillStyle = glow; g.beginPath(); g.arc(q.x, q.y, 26 * k, 0, Math.PI * 2); g.fill()
    g.fillStyle = '#fff'; g.beginPath(); g.arc(q.x, q.y, 4 * k, 0, Math.PI * 2); g.fill()
  }
}
