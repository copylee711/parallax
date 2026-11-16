// 口碑透镜（规格 06 §4.2）：中间一颗天体是被评价的对象，颜色是整体口碑；
// 每个被评价的方面是绕着它的一颗卫星，大小随提到它的回答的赞同数，颜色从红（槽点多）到绿（受夸）。
// 演示：口碑温度 → 几个主要方面 → 最受称赞 → 槽点最集中 → 两极的方面 → 口碑这些年怎么变的。
import { isLight, tc, bakesTheme } from '../lib/theme'
import type { Answer, Camp, ReviewAspect, ReviewData, Topic } from '../api'
import type { SceneHub } from '../lib/starScene'
import { pct, recentHeavy, year } from './shared'
import type { Beat, LensPlugin, Slide } from './types'
bakesTheme()   // 本模块把主题色算成了常量，换主题要刷新（见 lib/theme.ts）

// 亮色主题（星图集）用压暗的三色，保证在米白纸上看得清
const [RED, AMBER, GREEN] = isLight() ? [[207, 34, 46], [154, 106, 0], [26, 127, 55]] : [[248, 81, 73], [227, 179, 65], [63, 185, 80]]
/** 好评率 → 颜色：0 红、0.5 琥珀、1 绿；没有好评率时灰 */
export function rateColor(r: number | null | undefined): string {
  if (r == null) return tc('#8b949e')
  const [a, b, k] = r < 0.5 ? [RED, AMBER, r / 0.5] : [AMBER, GREEN, (r - 0.5) / 0.5]
  const c = a.map((v, i) => Math.round(v + (b[i] - v) * k))
  return '#' + c.map(v => v.toString(16).padStart(2, '0')).join('')
}

export const reviewData = (t: Topic): ReviewData | null => t.lens_data?.review ?? null
const pctOrDash = (r: number | null) => (r == null ? '—' : pct(r) + '%')

function topOf(t: Topic, ids: string[]): Answer | undefined {
  return ids.map(id => t.answers.find(a => a.id === id)).find(Boolean)
}

function aspectCard(a: ReviewAspect, i: number) {
  return {
    kind: 'camp' as const, kindLabel: 'aspect · 方面', tag: `aspect-0${i + 1} · 方面`, title: a.name, color: rateColor(a.rate),
    metrics: [['夸', String(a.support)], ['批评', String(a.oppose)], ['好评率', pctOrDash(a.rate)]] as [string, string][],
    lines: [a.statement],
  }
}

export const review: LensPlugin = {
  key: 'review',
  tabs: [['aspects', '方面'], ['praise', '好评'], ['criticism', '差评'], ['time', '时间'], ['claims', '条目', true], ['more', '更多']],

  /** 星图看到的议题：方面当作行星（卫星），回答落在它评价得最明确的那个方面上，中间加一颗天体 */
  view(t) {
    const d = reviewData(t)
    if (!d) return t
    const aspects = d.aspects.slice(0, 8)
    const camps: Camp[] = aspects.map(a => ({
      id: a.id, label: a.name, size: a.stated_by, share: a.mention, signature: [a.id],
      top_answers: a.rate != null && a.rate < 0.5 ? [...a.criticism, ...a.praise] : [...a.praise, ...a.criticism],
      color: rateColor(a.rate),
    }))
    const keep = new Set(camps.map(c => c.id))
    const answers = t.answers.map(a => ({ ...a, camp: keep.has(d.main_aspect[a.id]) ? d.main_aspect[a.id] : null }))
    const hub: SceneHub = { color: rateColor(d.temperature), r: 1.15, laneProp: d.overall }
    return { ...t, camps, answers, hub } as Topic
  },

  metrics(t) {
    const d = reviewData(t)
    return [
      [String(t.summary.answer_count), 'answers'],
      [String(d?.aspects.length ?? 0), 'aspects'],
      [d?.temperature != null ? pct(d.temperature) + '%' : '—', '好评'],
      [String(d?.aspects.filter(a => a.polarized).length ?? 0), '两极'],
    ]
  },

  closing(t) {
    const d = reviewData(t)
    if (!d) return ''
    const n = d.aspects.filter(a => a.polarized).length
    return `${d.aspects.length} 个方面${n ? `，其中 ${n} 个吵得两极` : ''}。`
  },

  slides(t) {
    const d = reviewData(t)
    if (!d) return []
    const out: Slide[] = []
    const aspects = d.aspects.slice(0, 8)
    const idx = (id: string) => aspects.findIndex(a => a.id === id)
    const o = d.overall_stats
    const temp = d.temperature

    out.push({
      label: 'temperature', body: 'aspects', stage: { kind: 'planets' },
      title: temp == null ? `${d.subject}：评价太分散，没有整体结论` : `${d.subject}：整体好评 ${pct(temp)}%`,
      beats: [
        { ms: 4200, focus: { kind: 'hub' }, say: `中间这颗是${d.subject}，颜色是整体口碑；越绿越受夸，越红槽点越多。`,
          card: { kind: 'data', tag: 'temperature · 口碑温度', title: temp == null ? '—' : `${pct(temp)}% 好评`, color: rateColor(temp),
            meter: temp == null ? undefined : pct(temp), lines: [`${o.stated_by} 个回答表明了整体态度：${o.support} 个肯定，${o.oppose} 个否定`] },
          voice: (temp ?? 1) >= 0.5 ? o.praise[0] : o.criticism[0] },
        { ms: 2600, say: '绕着它的每颗卫星，是大家评价到的一个方面。' },
        ...aspects.slice(0, 3).map((a, i): Beat => ({
          ms: 4600, focus: { kind: 'camp', i }, say: `「${a.name}」：${a.stated_by} 个回答谈到。`, card: aspectCard(a, i),
          voice: (a.rate ?? 1) >= 0.5 ? a.praise[0] : a.criticism[0],
        })),
      ],
    })

    const rated = aspects.filter(a => a.rate != null)
    const best = [...rated].sort((a, b) => b.rate! - a.rate! || b.stated_by - a.stated_by)[0]
    const worst = [...rated].filter(a => a.id !== best?.id).sort((a, b) => a.rate! - b.rate! || b.stated_by - a.stated_by)[0]
    if (best && best.rate! >= 0.6) out.push({
      label: 'praised', body: 'quote', stage: { kind: 'crux', prop: best.id }, title: `最受称赞：${best.name}`,
      beats: [
        { ms: 4200, focus: { kind: 'camp', i: idx(best.id) }, say: `最受称赞的是「${best.name}」。绿的是夸的，红的是批评的。`, card: aspectCard(best, idx(best.id)) },
        ...best.praise.slice(0, 2).map((id): Beat => ({ ms: 5200, focus: { kind: 'camp', i: idx(best.id) }, voice: id,
          card: { kind: 'voice', tag: `${best.name} · 夸`, title: '夸', color: tc('#3fb950'), lines: [best.statement] } })),
      ],
    })
    if (worst && worst.rate! <= 0.5) out.push({
      label: 'criticized', body: 'quote', stage: { kind: 'crux', prop: worst.id }, title: `槽点最集中：${worst.name}`,
      beats: [
        { ms: 4200, focus: { kind: 'camp', i: idx(worst.id) }, say: `槽点最集中的是「${worst.name}」。`, card: aspectCard(worst, idx(worst.id)) },
        ...worst.criticism.slice(0, 2).map((id): Beat => ({ ms: 5200, focus: { kind: 'camp', i: idx(worst.id) }, voice: id,
          card: { kind: 'voice', tag: `${worst.name} · 批评`, title: '批评', color: tc('#f85149'), lines: [`不认同"${worst.statement}"`] } })),
      ],
    })
    const split = aspects.find(a => a.polarized && a.id !== best?.id && a.id !== worst?.id)
    if (split) out.push({
      label: 'split', body: 'quote', stage: { kind: 'crux', prop: split.id }, title: `吵得最凶：${split.name}`,
      beats: [
        { ms: 4200, focus: { kind: 'camp', i: idx(split.id) }, say: `「${split.name}」上，夸的和骂的差不多一样多。`,
          card: { kind: 'data', tag: 'split · 两极', title: `${split.support} 夸 · ${split.oppose} 批评`, color: rateColor(split.rate),
            meter: split.rate == null ? undefined : pct(split.rate), lines: [split.statement] } },
        { ms: 5000, focus: { kind: 'camp', i: idx(split.id) }, voice: split.praise[0],
          card: { kind: 'voice', tag: `${split.name} · 夸`, title: '夸', color: tc('#3fb950'), lines: [] } },
        { ms: 5000, focus: { kind: 'camp', i: idx(split.id) }, voice: split.criticism[0],
          card: { kind: 'voice', tag: `${split.name} · 批评`, title: '批评', color: tc('#f85149'), lines: [] } },
      ],
    })

    const bands = d.temperature_by_band
    if (bands.length >= 2 && !recentHeavy(t)) {
      const first = bands[0], last = bands[bands.length - 1]
      const years = t.answers.map(a => year(a.created_at))
      const y0 = Math.min(...years), y1 = Math.max(...years)
      const xOf = (ts: number) => (y1 === y0 ? 0 : -5 + ((new Date(ts * 1000).getFullYear() - y0) / (y1 - y0)) * 10)
      const xFirst = Math.max(-4, Math.min(4, xOf(first.from + 3600 * 24 * 180)))
      const xLast = Math.max(-4, Math.min(4, xOf(Math.min(last.to, Date.now() / 1000) - 3600 * 24 * 180)))
      out.push({
        label: 'light-years', body: 'time', stage: { kind: 'time' },
        title: `${first.label} 好评 ${pct(first.rate)}%，${last.label} ${pct(last.rate)}%`,
        beats: [
          { ms: 3200, say: '把星按年份排开：上面一行是肯定的，下面一行是否定的。' },
          { ms: 4000, focus: { kind: 'years', x: xFirst },
            card: { kind: 'data', tag: 'early light', title: first.label, color: rateColor(first.rate), meter: pct(first.rate), lines: [`${first.stated} 个回答表态，${pct(first.rate)}% 肯定`] } },
          { ms: 4000, focus: { kind: 'years', x: xLast },
            card: { kind: 'data', tag: 'recent light', title: last.label, color: rateColor(last.rate), meter: pct(last.rate), lines: [`${last.stated} 个回答表态，${pct(last.rate)}% 肯定`] } },
        ],
      })
    }
    return out
  },
}

/** 侧栏与阅读视图要用的：按好评率排好的方面、最受夸、槽点最多 */
export function reviewLists(t: Topic) {
  const d = reviewData(t)
  if (!d) return null
  const rated = d.aspects.filter(a => a.rate != null)
  return {
    d,
    praised: [...rated].sort((a, b) => b.rate! - a.rate!).filter(a => a.rate! >= 0.5),
    criticized: [...rated].sort((a, b) => a.rate! - b.rate!).filter(a => a.rate! < 0.5 || a.oppose >= 3),
    topOf: (ids: string[]) => topOf(t, ids),
  }
}
