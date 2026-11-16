// 攻略透镜（规格 06 §4.3）：星座 + 航线。
// 回答里反复出现的步骤、资源、坑是星；回答里说出的"先 A 后 B""A 需要 B"是线（粗细 = 说出它的回答数，只有一两个回答说过的画虚线）。
// 多数人认可的步骤按先后排成主航道，横贯星图中央；支线在上方，补给站（资源）在下方，暗礁（坑）在最远处。
// 演示：星座全貌 → 沿主航道一站站飞 → 补给站 → 暗礁 → 有分歧的做法。
import { tc, bakesTheme } from '../lib/theme'
import type { Camp, Topic } from '../api'
import type { SceneConstellation } from '../lib/starScene'
import { pct } from './shared'
import type { Beat, LensPlugin, Slide } from './types'
bakesTheme()   // 本模块把主题色算成了常量，换主题要刷新（见 lib/theme.ts）

export interface GuideNode {
  id: string; name: string; kind: 'step' | 'resource' | 'pitfall'; statement: string
  stated_by: number; support: number; oppose: number; rate: number | null; mention: number; polarized: boolean
  ad_support: number; praise: string[]; criticism: string[]; role: 'route' | 'branch' | 'reef' | 'supply' | 'minor'
}
export interface GuideEdge { from: string; to: string; type: string; count: number; dashed: boolean; answers: string[]; route: boolean }
export interface GuideData {
  nodes: GuideNode[]; edges: GuideEdge[]; route: string[]; branches: string[]; reefs: string[]; supplies: string[]
  ad_answers: string[]; main_node: Record<string, string>
}

export const ROLE_COLOR: Record<GuideNode['role'], string> = {
  route: tc('#56d4dd'), branch: tc('#3f8f96'), supply: tc('#e3b341'), reef: tc('#f85149'), minor: tc('#8b949e'),
}
export const ROLE_NAME: Record<GuideNode['role'], string> = { route: '主航道', branch: '支线', supply: '补给站', reef: '暗礁', minor: '其他' }

export const guideData = (t: Topic): GuideData | null => (t.lens_data as { guide?: GuideData } | undefined)?.guide ?? null

/** 星座布局：主航道横贯中央，支线在上，补给在下，暗礁最远，其余散在外圈 */
function layout(d: GuideData): Map<string, [number, number, number]> {
  const pos = new Map<string, [number, number, number]>()
  const row = (ids: string[], z: number, span: number, y = 0) => ids.forEach((id, i) => {
    const x = ids.length === 1 ? 0 : -span / 2 + (span * i) / (ids.length - 1)
    pos.set(id, [x, y + Math.sin(i * 1.3) * 0.25, z])
  })
  row(d.route, 0, Math.min(11, 2.2 * Math.max(1, d.route.length - 1)))
  row(d.branches.slice(0, 6), -2.7, 8, 0.4)
  row(d.supplies.slice(0, 6), 2.9, 8, -0.3)
  row(d.reefs.slice(0, 5), -5, 7, -0.6)
  const rest = d.nodes.map(n => n.id).filter(id => !pos.has(id))
  row(rest, 5.4, 9, -0.8)
  return pos
}

function nodeCard(n: GuideNode, tag: string) {
  return {
    kind: 'camp' as const, kindLabel: 'star · ' + ROLE_NAME[n.role], tag, title: n.name, color: ROLE_COLOR[n.role],
    metrics: [['推荐', String(n.support)], ['反对', String(n.oppose)], ['提及', pct(n.mention) + '%']] as [string, string][],
    lines: [n.statement],
  }
}

export const guide: LensPlugin = {
  key: 'guide',
  tabs: [['route', '航线'], ['supplies', '补给'], ['reefs', '暗礁'], ['nodes', '全部星'], ['claims', '条目', true], ['more', '更多']],

  view(t) {
    const d = guideData(t)
    if (!d) return t
    const pos = layout(d)
    const nodes = d.nodes.filter(n => pos.has(n.id))
    const camps: Camp[] = nodes.map(n => ({
      id: n.id, label: n.name, size: n.support, share: n.mention, signature: [n.id],
      top_answers: [...n.praise, ...n.criticism], color: ROLE_COLOR[n.role],
    }))
    const index = new Map(nodes.map((n, i) => [n.id, i]))
    const constellation: SceneConstellation = {
      centers: nodes.map(n => pos.get(n.id)!),
      links: d.edges.filter(e => index.has(e.from) && index.has(e.to))
        .map(e => ({ a: index.get(e.from)!, b: index.get(e.to)!, w: e.count, dashed: e.dashed, route: e.route })),
      radiusScale: 0.5,
    }
    const answers = t.answers.map(a => ({ ...a, camp: index.has(d.main_node[a.id]) ? d.main_node[a.id] : null }))
    return { ...t, camps, answers, constellation } as Topic
  },

  metrics(t) {
    const d = guideData(t)
    return [
      [String(t.summary.answer_count), 'answers'],
      [String(d?.nodes.length ?? 0), 'stars'],
      [String(d?.route.length ?? 0), '主航道站'],
      [String(d?.edges.filter(e => !e.route || e.answers.length).length ?? 0), 'links'],
    ]
  },

  closing(t) {
    const d = guideData(t)
    if (!d) return ''
    return `${d.nodes.length} 颗星，主航道 ${d.route.length} 站${d.reefs.length ? `，${d.reefs.length} 处暗礁` : ''}。`
  },

  slides(t) {
    const d = guideData(t)
    if (!d) return []
    const vt = guide.view!(t)
    const idx = (id: string) => vt.camps.findIndex(c => c.id === id)
    const byId = new Map(d.nodes.map(n => [n.id, n]))
    const out: Slide[] = []

    out.push({
      label: 'constellation', body: 'kinds', stage: { kind: 'planets' },
      title: `${d.nodes.length} 颗星，${d.edges.filter(e => e.answers.length).length} 条回答里说出的连线`,
      beats: [
        { ms: 4200, say: '每颗星是回答里反复出现的一步、一个资源或一个坑；连线是回答里说出的先后和依赖。' },
        { ms: 3000, say: '中间那条亮线是主航道：多数人认可的步骤，按先后排好。' },
      ],
    })
    if (d.route.length) out.push({
      label: 'route', body: 'route', stage: { kind: 'planets' },
      title: '主航道：' + d.route.map(id => byId.get(id)!.name).join(' → '),
      beats: d.route.map((id, k): Beat => {
        const n = byId.get(id)!
        return {
          ms: 4400, focus: { kind: 'camp', i: idx(id) }, voice: n.praise[0],
          say: k === 0 ? `从这里出发：「${n.name}」。` : k === d.route.length - 1 ? `最后一站：「${n.name}」。` : `第 ${k + 1} 站：「${n.name}」。`,
          card: nodeCard(n, `station-0${k + 1} · 第 ${k + 1} 站`),
        }
      }),
    })
    if (d.supplies.length) out.push({
      label: 'supplies', body: 'list', stage: { kind: 'planets' }, title: '补给站：被推荐最多的资源',
      beats: [
        { ms: 2600, say: d.ad_answers.length ? `${d.ad_answers.length} 个回答像带货，它们推荐的东西我没算进去。` : '下面这排金色的是补给站。' },
        ...d.supplies.slice(0, 3).map((id): Beat => ({ ms: 4400, focus: { kind: 'camp', i: idx(id) }, voice: byId.get(id)!.praise[0],
          card: nodeCard(byId.get(id)!, 'supply · 补给站') })),
      ],
    })
    if (d.reefs.length) out.push({
      label: 'reefs', body: 'list', stage: { kind: 'planets' }, title: '暗礁：最多人提醒别这样做',
      beats: d.reefs.slice(0, 3).map((id, k): Beat => ({ ms: 4400, focus: { kind: 'camp', i: idx(id) }, voice: byId.get(id)!.praise[0],
        say: k === 0 ? '红色的是暗礁：很多人提醒的坑。' : undefined, card: nodeCard(byId.get(id)!, 'reef · 暗礁') })),
    })
    const split = d.nodes.find(n => n.polarized)
    if (split) out.push({
      label: 'split', body: 'quote', stage: { kind: 'crux', prop: split.id }, title: `有分歧的做法：${split.name}`,
      beats: [
        { ms: 4200, focus: { kind: 'camp', i: idx(split.id) }, say: `「${split.name}」上，推荐和反对的都不少。绿的推荐，红的反对。`,
          card: { kind: 'data', tag: 'split · 分歧', title: `${split.support} 推荐 · ${split.oppose} 反对`, color: tc('#f0883e'),
            meter: split.rate == null ? undefined : pct(split.rate), lines: [split.statement] } },
        { ms: 5000, focus: { kind: 'camp', i: idx(split.id) }, voice: split.praise[0],
          card: { kind: 'voice', tag: `${split.name} · 推荐`, title: '推荐', color: tc('#3fb950'), lines: [] } },
        { ms: 5000, focus: { kind: 'camp', i: idx(split.id) }, voice: split.criticism[0],
          card: { kind: 'voice', tag: `${split.name} · 反对`, title: '反对', color: tc('#f85149'), lines: [] } },
      ],
    })
    return out
  },
}
