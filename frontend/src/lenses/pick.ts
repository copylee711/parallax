// 推荐透镜（规格 06 §4.4）：候选星团 + 软广雷达 + 条件过滤。
// 每个被推荐或劝退的选项是一颗星球：大小 = 推荐 + 劝退的回答数，颜色从红（劝退多）到绿（推荐多）。
// 推荐榜前三排在最前面一排，其余推荐在第二排，有争议的在中间，劝退的在最远处。
// 像带货的回答推荐的东西不计入大小，单独记"疑似带货"；推荐都来自两年前的标"可能已过时"。
// 演示：候选星团 → 多数人的首选（逐个）→ 有争议的 → 劝退榜 → 软广雷达 → 按条件看。
import { tc, bakesTheme } from '../lib/theme'
import type { Camp, Topic } from '../api'
import type { SceneConstellation } from '../lib/starScene'
import { rateColor } from './review'
import { pct } from './shared'
import type { Beat, LensPlugin, Slide } from './types'
bakesTheme()   // 本模块把主题色算成了常量，换主题要刷新（见 lib/theme.ts）

export interface PickOption {
  id: string; name: string; conditions: string[]; statement: string
  stated_by: number; support: number; oppose: number; rate: number | null; mention: number; polarized: boolean
  score: number; ad_support: number; recent_support: number; stale: boolean; median_year: number | null
  praise: string[]; criticism: string[]; role: 'top' | 'pick' | 'disputed' | 'discouraged' | 'minor'
}
export interface PickRadar { recommend_cells: number; ad_cells: number; recommenders: number; ad_recommenders: number; share: number }
export interface PickData {
  options: PickOption[]; ranking: string[]; disputed: string[]; discouraged: string[]
  conditions: { label: string; options: string[] }[]; ad_answers: string[]; radar: PickRadar; main_option: Record<string, string>
}

export const PICK_ROLE: Record<PickOption['role'], string> = { top: '首选', pick: '也被推荐', disputed: '有争议', discouraged: '劝退', minor: '其他' }

export const pickData = (t: Topic): PickData | null => (t.lens_data as { pick?: PickData } | undefined)?.pick ?? null

/** 推荐率（推荐 /（推荐 + 劝退））；表态太少时不给 */
export const optionColor = (o: PickOption) => rateColor(o.stated_by >= 2 ? o.support / o.stated_by : null)

/** 星团布局：推荐榜前三在前排，其余推荐第二排，有争议的居中偏后，劝退最远，其他散在两侧 */
function layout(d: PickData): Map<string, [number, number, number]> {
  const pos = new Map<string, [number, number, number]>()
  const row = (ids: string[], z: number, span: number, y = 0) => ids.forEach((id, i) => {
    if (pos.has(id)) return
    const x = ids.length === 1 ? 0 : -span / 2 + (span * i) / (ids.length - 1)
    pos.set(id, [x, y + Math.sin(i * 1.7) * 0.3, z + Math.cos(i * 1.3) * 0.4])
  })
  // 首选放中间，第二、第三放两侧
  const top = d.ranking.slice(0, 3)
  row(top.length === 3 ? [top[1], top[0], top[2]] : top, 3.2, 7.5, 0.2)
  row(d.ranking.slice(3, 9), 0.2, 12)
  // 第三排：有争议的居中，其余（排在后面的推荐、没归类的）分到两侧
  const rest = d.options.map(o => o.id).filter(id => !d.ranking.slice(0, 9).includes(id) && !d.disputed.includes(id) && !d.discouraged.includes(id))
  const mid = d.disputed.slice(0, 4)
  row([...rest.slice(0, Math.ceil(rest.length / 2)), ...mid, ...rest.slice(Math.ceil(rest.length / 2))], -2.9, 13, -0.2)
  row(d.discouraged.slice(0, 5), -5.8, 8, -0.5)
  row(d.options.map(o => o.id).filter(id => !pos.has(id)), -7.5, 12, 0.6)
  return pos
}

function optionCard(o: PickOption, tag: string) {
  const lines = [o.statement]
  if (o.conditions.length) lines.push('适合：' + o.conditions.join('、'))
  if (o.ad_support) lines.push(`另有 ${o.ad_support} 个像带货的回答推荐它，没有计入`)
  if (o.stale) lines.push('推荐都来自两年前，可能已过时')
  return {
    kind: 'camp' as const, kindLabel: 'option · 选项', tag, title: o.name, color: optionColor(o),
    metrics: [['推荐', String(o.support)], ['劝退', String(o.oppose)], ['推荐率', o.stated_by >= 2 ? pct(o.support / o.stated_by) + '%' : '—']] as [string, string][],
    lines,
  }
}

export const pick: LensPlugin = {
  key: 'pick',
  tabs: [['ranking', '推荐榜'], ['disputed', '争议'], ['discouraged', '劝退'], ['conds', '按条件'], ['claims', '条目', true], ['more', '更多']],

  view(t) {
    const d = pickData(t)
    if (!d) return t
    const pos = layout(d)
    const opts = d.options.filter(o => pos.has(o.id))
    const camps: Camp[] = opts.map(o => ({
      id: o.id, label: o.name, size: o.stated_by, share: o.mention, signature: [o.id],
      top_answers: o.role === 'discouraged' ? [...o.criticism, ...o.praise] : [...o.praise, ...o.criticism], color: optionColor(o),
    }))
    const index = new Map(opts.map((o, i) => [o.id, i]))
    const constellation: SceneConstellation = { centers: opts.map(o => pos.get(o.id)!), links: [], radiusScale: 0.62 }
    const answers = t.answers.map(a => ({ ...a, camp: index.has(d.main_option[a.id]) ? d.main_option[a.id] : null }))
    return { ...t, camps, answers, constellation } as Topic
  },

  metrics(t) {
    const d = pickData(t)
    return [
      [String(t.summary.answer_count), 'answers'],
      [String(d?.options.length ?? 0), 'options'],
      [String(d?.ranking.length ?? 0), '被推荐'],
      [d ? pct(d.radar.share) + '%' : '—', '像带货'],
    ]
  },

  closing(t) {
    const d = pickData(t)
    if (!d) return ''
    const r = d.radar
    return `${d.options.length} 个候选${d.disputed.length ? `，${d.disputed.length} 个有争议` : ''}${r.ad_recommenders ? `；${r.recommenders} 条推荐里 ${r.ad_recommenders} 条像带货` : ''}。`
  },

  slides(t) {
    const d = pickData(t)
    if (!d) return []
    const vt = pick.view!(t)
    const idx = (id: string) => vt.camps.findIndex(c => c.id === id)
    const by = new Map(d.options.map(o => [o.id, o]))
    const out: Slide[] = []

    out.push({
      label: 'cluster', body: 'options', stage: { kind: 'planets' },
      title: `${d.options.length} 个候选，${d.ranking.length} 个推荐多于劝退`,
      beats: [
        { ms: 4200, say: '每颗星球是回答里被推荐或劝退的一个选项；越大，谈到它的回答越多。' },
        { ms: 3400, say: '越绿推荐的人越多，越红劝退的人越多。最前面一排是推荐榜前三。' },
      ],
    })
    if (d.ranking.length) out.push({
      label: 'top', body: 'ranking', stage: { kind: 'planets' },
      title: '多数人的首选：' + d.ranking.slice(0, 3).map(id => by.get(id)!.name).join('、'),
      beats: d.ranking.slice(0, 3).map((id, k): Beat => {
        const o = by.get(id)!
        return {
          ms: 4800, focus: { kind: 'camp', i: idx(id) }, voice: o.praise[0],
          say: k === 0 ? `推荐最多的是「${o.name}」：${o.support} 个回答推荐。` : `第 ${k + 1} 是「${o.name}」。`,
          card: optionCard(o, `rank-0${k + 1} · 推荐榜第 ${k + 1}`),
        }
      }),
    })
    const split = d.disputed[0] ? by.get(d.disputed[0])! : null
    if (split) out.push({
      label: 'split', body: 'quote', stage: { kind: 'crux', prop: split.id }, title: `有争议：${split.name}`,
      beats: [
        { ms: 4200, focus: { kind: 'camp', i: idx(split.id) }, say: `「${split.name}」推荐的和劝退的差不多一样多。绿的推荐，红的劝退。`,
          card: { kind: 'data', tag: 'split · 争议', title: `${split.support} 推荐 · ${split.oppose} 劝退`, color: tc('#f0883e'),
            meter: split.rate == null ? undefined : pct(split.rate), lines: [split.statement] } },
        { ms: 5000, focus: { kind: 'camp', i: idx(split.id) }, voice: split.praise[0],
          card: { kind: 'voice', tag: `${split.name} · 推荐`, title: '推荐', color: tc('#3fb950'), lines: [] } },
        { ms: 5000, focus: { kind: 'camp', i: idx(split.id) }, voice: split.criticism[0],
          card: { kind: 'voice', tag: `${split.name} · 劝退`, title: '劝退', color: tc('#f85149'), lines: [] } },
      ],
    })
    if (d.discouraged.length) out.push({
      label: 'discouraged', body: 'list', stage: { kind: 'planets' }, title: '劝退榜：' + d.discouraged.slice(0, 3).map(id => by.get(id)!.name).join('、'),
      beats: d.discouraged.slice(0, 2).map((id, k): Beat => {
        const o = by.get(id)!
        return { ms: 4600, focus: { kind: 'camp', i: idx(id) }, voice: o.criticism[0],
          say: k === 0 ? `最远处红色的是劝退的。「${o.name}」被 ${o.oppose} 个回答劝退。` : undefined, card: optionCard(o, 'discouraged · 劝退') }
      }),
    })
    const r = d.radar
    if (r.recommenders) out.push({
      label: 'radar', body: 'radar', stage: { kind: 'planets' },
      title: r.ad_recommenders ? `${r.recommenders} 条推荐里 ${r.ad_recommenders} 条像带货` : `${r.recommenders} 条推荐，没有发现像带货的`,
      beats: [
        { ms: 4800, say: r.ad_recommenders ? '两位判官逐个看了每个回答像不像带货、软文。像的那些，推荐我没算进星球大小。' : '两位判官逐个看了每个回答像不像带货，这道题没有发现。',
          card: { kind: 'data', tag: 'ad radar · 软广雷达', title: `${pct(r.share)}% 的推荐像带货`, color: r.share >= 0.3 ? tc('#f85149') : r.share >= 0.1 ? tc('#e3b341') : tc('#3fb950'),
            meter: pct(r.share), lines: [`${r.recommend_cells} 次推荐里 ${r.ad_cells} 次来自像带货的回答`, '只降权不删除，点开原文可以自己判断'] } },
      ],
    })
    if (d.conditions.length) out.push({
      label: 'conditions', body: 'conds', stage: { kind: 'planets' }, title: '按条件看：' + d.conditions.slice(0, 4).map(c => c.label).join(' / '),
      beats: d.conditions.slice(0, 3).map((c, k): Beat => {
        const o = by.get(c.options[0])!
        return { ms: 4000, focus: { kind: 'camp', i: idx(o.id) }, say: k === 0 ? `回答里常说的条件：「${c.label}」的，推荐最多的是「${o.name}」。` : `「${c.label}」：${c.options.map(id => by.get(id)!.name).slice(0, 3).join('、')}。`,
          card: optionCard(o, `condition · ${c.label}`) }
      }),
    })
    return out
  },
}
