// 争鸣透镜：两颗（或几颗）星球、它们都认的光桥、真正的断层、按年份排开的星光（规格 05 §4）。
import type { Topic } from '../api'
import { CAMP_COLORS, KIND_NAME, KIND_NOTE, campIndex, campVotes, pct, propOf, topConsensus, year } from './shared'
import type { LensPlugin, Slide } from './types'

function timeHelpers(t: Topic) {
  const years = t.answers.map(a => year(a.created_at))
  const y0 = Math.min(...years), y1 = Math.max(...years)
  const title = (() => {
    if (!t.camps.length) return '这些年，讨论一直在变'
    const share = (pick: (y: number) => boolean) => {
      const xs = t.answers.filter((a, i) => a.camp && pick(years[i]))
      return xs.length ? pct(xs.filter(a => a.camp === t.camps[0].id).length / xs.length) : 0
    }
    return `「${t.camps[0].label}」早年占 ${share(y => y <= y1 - 4)}%，近两年占 ${share(y => y >= y1 - 1)}%`
  })()
  /** 时间幕里某一段（镜头 x 附近）的回答 */
  const span = (x: number) => {
    const xOf = (y: number) => (y1 === y0 ? 0 : -5 + ((y - y0) / (y1 - y0)) * 10)
    const xs = t.answers.filter((_, i) => Math.abs(xOf(years[i]) - x) < 3)
    const ys = xs.map(a => year(a.created_at))
    const inCamp = xs.filter(a => a.camp)
    const c0 = t.camps[0]
    return {
      title: ys.length ? `${Math.min(...ys)}–${Math.max(...ys)}` : '—',
      lines: [`${xs.length} 个回答`, ...(c0 && inCamp.length ? [`「${c0.label}」占 ${pct(inCamp.filter(a => a.camp === c0.id).length / inCamp.length)}%`] : [])],
    }
  }
  return { title, span }
}

export const debate: LensPlugin = {
  key: 'debate',
  tabs: [['planets', '星球'], ['common', '共识'], ['fault', '分歧'], ['time', '时间'], ['claims', '命题', true], ['more', '更多']],
  slides(t) {
    const s = t.summary, cs = t.camps.slice(0, 4)
    const out: Slide[] = []
    if (t.camps.length) out.push({
      label: 'planets', body: 'planets', stage: { kind: 'planets' }, title: `${s.answer_count} 个回答，聚成 ${t.camps.length} 颗星球`,
      beats: [
        { ms: 3200, say: '同一种看法的回答被引力拉到一起；星球越大，拿到的赞同越多。' },
        ...cs.map((c, i) => ({
          ms: 5600, focus: { kind: 'camp' as const, i }, say: `这颗是「${c.label}」。`, voice: c.top_answers[0],
          card: { kind: 'camp' as const, tag: `planet-0${i + 1}`, title: c.label, color: CAMP_COLORS[i % 4],
            metrics: [['answers', String(c.size)], ['share', pct(c.share) + '%'], ['赞同', campVotes(t, c.id)]] as [string, string][],
            lines: c.signature.slice(0, 2).map(id => propOf(t, id)?.text ?? id) },
        })),
        { ms: 2400, say: '两颗星球之间隔着的，就是分歧。' },
      ],
    })
    const cp = topConsensus(t)
    if (cp && t.camps.length) {
      const rate = (campId: string) => pct(cp.by_camp[campId]?.support ?? 0)
      out.push({
        label: 'common-ground', body: 'consensus', stage: { kind: 'consensus', prop: cp.id }, title: cp.text,
        beats: [
          { ms: 5200, focus: { kind: 'bridge' }, say: '这一条，两颗星球都认。', voice: t.answers.filter(a => a.stances[cp.id] === 1).sort((a, b) => b.votes - a.votes)[0]?.id,
            card: { kind: 'data' as const, tag: 'common ground', title: '两颗星球都认', lines: [`${cp.stated_by} 个回答表了态，亮着的是认同的`] } },
          ...cs.map((c, i) => ({
            ms: 3000, focus: { kind: 'camp' as const, i },
            card: { kind: 'data' as const, tag: `planet-0${i + 1} · 认同率`, title: c.label, color: CAMP_COLORS[i % 4], meter: rate(c.id),
              lines: [`${rate(c.id)}% 认同 · ${cp.by_camp[c.id]?.stated ?? 0} 人表态`] },
          })),
        ],
      })
    }
    const cx = t.cruxes[0]
    if (cx) out.push({
      label: 'fault-line', body: 'crux', stage: { kind: 'crux', prop: cx.proposition }, title: cx.question,
      beats: [
        { ms: 3600, focus: { kind: 'fault' }, say: '真正吵的在这里。绿的认同，红的不认同。',
          card: { kind: 'data' as const, tag: 'fault line · 分歧类型', title: KIND_NAME[cx.kind] ?? '分歧', lines: [KIND_NOTE[cx.kind] ?? ''] } },
        ...cx.sides.map(sd => {
          const i = campIndex(t, sd.camp)
          return {
            ms: 6200, focus: i >= 0 ? { kind: 'camp' as const, i } : { kind: 'fault' as const }, voice: sd.answers[0],
            card: { kind: 'voice' as const, tag: `「${t.camps[i]?.label ?? ''}」的论证`, title: sd.stance === 'support' ? '认同' : '不认同',
              color: sd.stance === 'support' ? '#3fb950' : '#f85149', lines: sd.argument ? [sd.argument] : [] },
          }
        }),
      ],
    })
    const tm = timeHelpers(t)
    out.push({
      label: 'light-years', body: 'time', stage: { kind: 'time' }, title: tm.title,
      beats: [
        { ms: 3000, say: '把星按年份排开：越靠左，光出发得越早。' },
        { ms: 3800, focus: { kind: 'years', x: -3.4 }, card: { kind: 'data', tag: 'early light', ...tm.span(-3.4) } },
        { ms: 3800, focus: { kind: 'years', x: 3.4 }, card: { kind: 'data', tag: 'recent light', ...tm.span(3.4) } },
      ],
    })
    return out
  },
}
