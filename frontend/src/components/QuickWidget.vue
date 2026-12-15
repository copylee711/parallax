<script setup lang="ts">
// 快答里的可视化组件（规格 07 §3、01 §6.3）。模型只给骨架和来源 id，数字与引文都是后端从来源表里取的；
// 这里只负责画。每个组件底部列出它引用的来源，悬停高亮右侧来源栏里的那一条。
import { computed } from 'vue'
import type { QuickSource, QuickWidget } from '../api'

const props = defineProps<{ w: QuickWidget; sources: Record<string, QuickSource> }>()
const emit = defineEmits<{ hover: [id: string | null] }>()

const TITLE: Record<string, string> = {
  stance_bar: '表态分布', compare_cards: '两方对照', pros_cons: '利与弊', steps: '步骤', timeline: '时间线',
  ranking: '被推荐最多', table: '对比表', chart: '数据', flow: '机制示意', quote_wall: '原话', metric: '关键数字',
  evidence_table: '查证',
}
const num = (s: string) => s.replace(/^s/, '')
// 规格 07 §3 样式多样化：只有图、表、示意保留浅底面板，其他组件各有外形、不套方框
const PANEL = new Set(['chart', 'flow', 'table', 'evidence_table'])

/** 组件引用到的全部来源，按编号排 */
const cited = computed(() => {
  const w = props.w
  const ids = new Set<string>()
  const add = (x: any) => { for (const s of (Array.isArray(x) ? x : x ? [x] : [])) if (props.sources[s]) ids.add(s) }
  add(w.sources); add(w.source)
  for (const k of ['items', 'rows', 'pros', 'cons', 'points']) {
    if (!Array.isArray(w[k])) continue   // 立场条的 items 是 {support, oppose} 对象，下面单独处理
    for (const it of w[k]) { add(it.sources); add(it.source) }
  }
  if (w.left) add(w.left.sources)
  if (w.right) add(w.right.sources)
  if (w.kind === 'stance_bar' && w.items) { add(w.items.support); add(w.items.oppose) }
  return [...ids].sort((a, b) => +num(a) - +num(b))
})

// ---- 立场条
const stance = computed(() => {
  const c = props.w.counts
  if (!c) return null
  const total = c.support + c.oppose + c.none || 1
  return { ...c, total, sp: (c.support / total) * 100, op: (c.oppose / total) * 100 }
})

// ---- 排行与图表
const maxCount = computed(() => Math.max(1, ...(props.w.items ?? []).map((i: any) => i.count ?? 0)))
const chart = computed(() => {
  const pts = (props.w.points ?? []) as { label: string; value: number; source: string }[]
  const max = Math.max(...pts.map(p => p.value), 0) || 1
  const W = 560, H = 200, pad = 28
  const step = (W - pad * 2) / Math.max(1, pts.length)
  return {
    W, H, pts: pts.map((p, i) => {
      const h = (p.value / max) * (H - 60)
      return { ...p, x: pad + step * i + step / 2, h, y: H - 30 - h, bw: Math.min(56, step * 0.56) }
    }),
  }
})
const linePath = computed(() => chart.value.pts.map((p, i) => `${i ? 'L' : 'M'}${p.x},${p.y}`).join(' '))

// ---- 机制示意：按最长路径分层，自上而下排
const flow = computed(() => {
  const nodes = (props.w.nodes ?? []) as { id: string; label: string }[]
  const edges = (props.w.edges ?? []) as { from: string; to: string; label: string }[]
  const level: Record<string, number> = Object.fromEntries(nodes.map(n => [n.id, 0]))
  for (let pass = 0; pass < nodes.length; pass++)
    for (const e of edges) if (level[e.to] <= level[e.from] && level[e.from] < nodes.length) level[e.to] = level[e.from] + 1
  const rows: string[][] = []
  for (const n of nodes) (rows[level[n.id]] ??= []).push(n.id)
  // 框宽跟着文字走（13px 字号：汉字约 13、拉丁约 7.2），同一行放不下就在标点处折成两行，框高随之统一加高
  const W = 560, PAD = 28, LH = 17
  const textW = (t: string) => [...t].reduce((w, c) => w + (/[\u2E80-\uFFEF]/.test(c) ? 13 : 7.2), 0)
  const split = (t: string) => {
    const cs = [...t], mid = cs.length / 2
    let best = -1
    cs.forEach((c, i) => { if ('：:，,、；;（( '.includes(c) && i > 1 && i < cs.length - 2 && (best < 0 || Math.abs(i + 1 - mid) < Math.abs(best - mid))) best = i + 1 })
    const at = best > 0 ? best : Math.ceil(mid)
    return [cs.slice(0, at).join('').trim(), cs.slice(at).join('').trim()]
  }
  const maxW: Record<string, number> = {}
  for (const ids of rows) for (const id of ids) maxW[id] = Math.min(W - 24, W / ids.length - 16)
  // 折两行还放不下（同一行挤了三四个节点时），就按宽度平均切成更多行，最多 4 行
  const chunk = (t: string, k: number) => {
    const cs = [...t], per = Math.ceil(cs.length / k)
    return Array.from({ length: Math.ceil(cs.length / per) }, (_, i) => cs.slice(i * per, (i + 1) * per).join(''))
  }
  const shaped = nodes.map(n => {
    const room = maxW[n.id] - PAD
    let lines = textW(n.label) <= room ? [n.label] : split(n.label)
    for (let k = Math.ceil(textW(n.label) / room); k <= 4 && lines.some(l => textW(l) > room); k++) lines = chunk(n.label, k)
    return { ...n, lines, w: Math.min(maxW[n.id], Math.max(120, ...lines.map(l => textW(l) + PAD))) }
  })
  const boxH = 22 + Math.max(...shaped.map(n => n.lines.length), 1) * LH + (shaped.every(n => n.lines.length === 1) ? 1 : 0)
  const rowH = boxH + 52
  const pos: Record<string, { x: number; y: number }> = {}
  rows.forEach((ids, r) => ids.forEach((id, i) => { pos[id] = { x: (W / (ids.length + 1)) * (i + 1), y: 28 + r * rowH } }))
  return {
    W, H: 28 + (rows.length - 1) * rowH + boxH + 14, boxH, LH,
    nodes: shaped.map(n => ({ ...n, ...pos[n.id] })),
    edges: edges.map(e => ({ ...e, a: pos[e.from], b: pos[e.to] })).filter(e => e.a && e.b),
  }
})

const VERDICT: Record<string, string> = { 属实: 'ok', 不实: 'bad', 存疑: 'meh', 部分属实: 'part' }
const year = (ts: number) => (ts ? new Date(ts * 1000).getFullYear() : '')
</script>

<template>
  <figure class="qw" :class="['k-' + w.kind, { panel: PANEL.has(w.kind) }]">
    <figcaption class="head mono">
      <span>{{ TITLE[w.kind] ?? w.kind }}</span>
      <span v-if="w.kind === 'stance_bar'" class="dim">{{ w.pending ? '统计中…' : `${w.judged_by === 'judges' ? '双判官合议' : '大模型初判'} · ${stance?.total ?? 0} 条回答` }}</span>
      <span v-if="w.schematic" class="dim">示意，不含数据</span>
    </figcaption>

    <!-- 表态分布 -->
    <template v-if="w.kind === 'stance_bar'">
      <p class="claim">“{{ w.claim }}”</p>
      <div v-if="stance" class="spct">
        <span class="s"><b>{{ Math.round(stance.sp) }}</b>% 赞同</span><span class="o">反对 <b>{{ Math.round(stance.op) }}</b>%</span>
      </div>
      <div class="sbar" :class="{ pending: w.pending }">
        <template v-if="stance">
          <i class="sp" :style="{ width: stance.sp + '%' }" /><i class="op" :style="{ width: stance.op + '%' }" />
        </template>
      </div>
      <div v-if="stance" class="slegend mono">
        <span class="s">赞同 {{ stance.support }}</span><span class="o">反对 {{ stance.oppose }}</span>
        <span class="dim">没表态 {{ stance.none }}</span>
        <span v-if="w.sparse" class="dim note">表态的人太少，仅供参考</span>
      </div>
    </template>

    <!-- 两方对照 -->
    <div v-else-if="w.kind === 'compare_cards'" class="cmp duel">
      <div class="side left"><b>{{ w.left.title }}</b><ul><li v-for="(p, i) in w.left.points" :key="i">{{ p }}</li></ul></div>
      <span class="vs mono" aria-hidden="true">vs</span>
      <div class="side right"><b>{{ w.right.title }}</b><ul><li v-for="(p, i) in w.right.points" :key="i">{{ p }}</li></ul></div>
    </div>

    <!-- 利与弊 -->
    <div v-else-if="w.kind === 'pros_cons'" class="cmp pc">
      <div class="side pro"><b>＋ 利</b><ul><li v-for="(p, i) in w.pros" :key="i">{{ p.text }}</li></ul></div>
      <div class="side con"><b>－ 弊</b><ul><li v-for="(p, i) in w.cons" :key="i">{{ p.text }}</li></ul></div>
    </div>

    <!-- 步骤：画成一条航线 -->
    <ol v-else-if="w.kind === 'steps'" class="steps">
      <li v-for="(s, i) in w.items" :key="i" :style="{ '--d': i * 90 + 'ms' }">
        <span class="mono n">{{ String(i + 1).padStart(2, '0') }}</span>
        <div><b>{{ s.title }}</b><p>{{ s.text }}</p></div>
      </li>
    </ol>

    <!-- 时间线 -->
    <ol v-else-if="w.kind === 'timeline'" class="tl">
      <li v-for="(s, i) in w.items" :key="i" :style="{ '--d': i * 90 + 'ms' }"><span class="mono t">{{ s.label }}</span><p>{{ s.text }}</p></li>
    </ol>

    <!-- 被推荐最多 -->
    <ol v-else-if="w.kind === 'ranking'" class="rank">
      <li v-for="(it, i) in w.items" :key="it.name" :class="{ top: i === 0 }" :style="{ '--d': i * 80 + 'ms' }">
        <span class="mono n">{{ i + 1 }}</span><span class="nm">{{ it.name }}</span>
        <span class="track"><i :style="{ width: (it.count / maxCount) * 100 + '%' }" /></span>
        <span class="mono c">{{ it.count }} 条回答提到</span>
      </li>
    </ol>

    <!-- 对比表 -->
    <div v-else-if="w.kind === 'table'" class="tbl">
      <table>
        <thead><tr><th /><th v-for="c in w.columns" :key="c">{{ c }}</th></tr></thead>
        <tbody><tr v-for="r in w.rows" :key="r.label"><th>{{ r.label }}</th><td v-for="(c, i) in r.cells" :key="i">{{ c }}</td></tr></tbody>
      </table>
    </div>

    <!-- 数据图 -->
    <template v-else-if="w.kind === 'chart'">
      <p v-if="w.title" class="claim">{{ w.title }}<span v-if="w.unit" class="dim">（{{ w.unit }}）</span></p>
      <svg class="chart" :viewBox="`0 0 ${chart.W} ${chart.H}`" role="img" :aria-label="w.title">
        <line :x1="20" :x2="chart.W - 20" :y1="chart.H - 30" :y2="chart.H - 30" class="axis" />
        <template v-if="w.type === 'line'">
          <path :d="linePath" class="ln" />
          <circle v-for="p in chart.pts" :key="p.label" :cx="p.x" :cy="p.y" r="4" class="dot"
                  @mouseenter="emit('hover', p.source)" @mouseleave="emit('hover', null)" />
        </template>
        <rect v-for="(p, i) in chart.pts" v-else :key="p.label" :x="p.x - p.bw / 2" :y="p.y" :width="p.bw" :height="p.h"
              class="bar" :style="{ '--d': i * 80 + 'ms' }" @mouseenter="emit('hover', p.source)" @mouseleave="emit('hover', null)" />
        <text v-for="p in chart.pts" :key="'v' + p.label" :x="p.x" :y="p.y - 8" class="val">{{ p.value }}</text>
        <text v-for="p in chart.pts" :key="'l' + p.label" :x="p.x" :y="chart.H - 10" class="lab">{{ p.label }}</text>
      </svg>
    </template>

    <!-- 机制示意 -->
    <svg v-else-if="w.kind === 'flow'" class="flow" :viewBox="`0 0 ${flow.W} ${flow.H}`" role="img" aria-label="机制示意">
      <defs><marker id="arr" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L8,4L0,8z" /></marker></defs>
      <g v-for="(e, i) in flow.edges" :key="'e' + i">
        <path :d="`M${e.a.x},${e.a.y + flow.boxH}C${e.a.x},${e.a.y + flow.boxH + 30} ${e.b.x},${e.b.y - 30} ${e.b.x},${e.b.y}`" class="edge" marker-end="url(#arr)" />
        <text v-if="e.label" :x="(e.a.x + e.b.x) / 2 + 6" :y="(e.a.y + flow.boxH + e.b.y) / 2 + 4" class="elab">{{ e.label }}</text>
      </g>
      <g v-for="n in flow.nodes" :key="n.id" class="node">
        <rect :x="n.x - n.w / 2" :y="n.y" :width="n.w" :height="flow.boxH" rx="6" />
        <text :x="n.x" :y="n.y + flow.boxH / 2 + 5 - (n.lines.length - 1) * flow.LH / 2">
          <tspan v-for="(l, j) in n.lines" :key="j" :x="n.x" :dy="j ? flow.LH : 0">{{ l }}</tspan>
        </text>
      </g>
    </svg>

    <!-- 原话 -->
    <div v-else-if="w.kind === 'quote_wall'" class="quotes">
      <a v-for="q in w.items" :key="q.source" :href="q.url" target="_blank" rel="noopener" class="quote"
         @mouseenter="emit('hover', q.source)" @mouseleave="emit('hover', null)">
        <span class="qm" aria-hidden="true">“</span>
        <span v-if="q.note" class="mono tag">{{ q.note }}</span>
        <p>{{ q.quote }}…</p>
        <span class="mono dim">{{ q.author || '匿名' }} · {{ q.votes }} 赞</span>
      </a>
    </div>

    <!-- 关键数字 -->
    <div v-else-if="w.kind === 'metric'" class="metric"><b>{{ w.value }}</b><span>{{ w.label }}</span><i class="halo" aria-hidden="true" /></div>

    <!-- 查证 -->
    <ul v-else-if="w.kind === 'evidence_table'" class="ev">
      <li v-for="(r, i) in w.rows" :key="i"><span class="mono vd" :class="VERDICT[r.verdict]">{{ r.verdict }}</span><span>{{ r.claim }}</span></li>
    </ul>

    <footer v-if="cited.length" class="cites mono">
      <span class="dim">来源</span>
      <a v-for="s in cited" :key="s" :href="sources[s].url" target="_blank" rel="noopener" class="cite"
         :title="sources[s].title" @mouseenter="emit('hover', s)" @mouseleave="emit('hover', null)">{{ num(s) }}</a>
      <span v-if="w.kind === 'quote_wall' || w.kind === 'stance_bar'" class="dim yr">{{ cited.map(s => year(sources[s].created_at)).filter(Boolean).sort()[0] ?? '' }}{{ cited.length > 1 ? ' 起' : '' }}</span>
    </footer>
  </figure>
</template>

<style scoped>
/* 通用：不套方框，左上一行小标签；图、表、示意（.panel）才有浅底面板 */
.qw { --k: var(--camp-a); margin: 30px 0; position: relative; animation: qw-in .6s cubic-bezier(.16, 1, .3, 1) both; }
.qw.panel { padding: 18px 20px 14px; border: 1px solid var(--line); border-radius: 10px; background: linear-gradient(180deg, rgba(var(--hi), .035), rgba(var(--hi), .01)); }
@keyframes qw-in { from { opacity: 0; transform: translateY(10px); } }
.head { display: flex; justify-content: space-between; gap: 12px; color: var(--ink-3); margin-bottom: 12px; text-transform: lowercase; font-size: 11px; }
.head > span:first-child { display: inline-flex; align-items: center; gap: 7px; color: var(--k); }
.head > span:first-child::before { content: ''; width: 5px; height: 5px; border-radius: 50%; background: var(--k); box-shadow: 0 0 8px var(--k); }
.k-stance_bar, .k-pros_cons, .k-steps { --k: var(--sup); }
.k-ranking { --k: var(--pick); } .k-timeline { --k: var(--ink-2); } .k-evidence_table { --k: var(--amber); }
.k-flow { --k: rgb(var(--blue-rgb)); } .k-quote_wall { --k: var(--camp-b); }
.dim { color: var(--ink-3); }
.claim { margin: 0 0 12px; font-size: 15px; color: var(--ink); }

/* 表态分布：一条发光的分割光带，两端写大百分比 */
.k-stance_bar .claim { font-size: 18px; font-weight: 420; line-height: 1.55; }
.spct { display: flex; justify-content: space-between; font-size: 13px; margin-bottom: 6px; }
.spct b { font: 300 30px/1 var(--sans); font-stretch: 112%; margin: 0 2px; }
.spct .s { color: var(--sup); } .spct .o { color: var(--opp); }
.sbar { display: flex; height: 6px; border-radius: 3px; background: rgba(var(--hi), .07); gap: 3px; }
.sbar i { height: 100%; border-radius: 3px; transition: width 1s cubic-bezier(.16, 1, .3, 1); }
.sbar .sp { background: var(--sup); box-shadow: 0 0 14px var(--sup); } .sbar .op { background: var(--opp); box-shadow: 0 0 14px var(--opp); margin-left: auto; }
.sbar.pending { background: linear-gradient(90deg, rgba(var(--hi), .05), rgba(var(--hi), .16), rgba(var(--hi), .05)); background-size: 200% 100%; animation: shimmer 1.4s linear infinite; }
@keyframes shimmer { to { background-position: -200% 0; } }
.slegend { display: flex; flex-wrap: wrap; gap: 14px; margin-top: 8px; font-size: 11.5px; }
.slegend .s { color: var(--sup); } .slegend .o { color: var(--opp); } .slegend .note { margin-left: auto; }

/* 两方对照：两侧阵营色光晕对峙，中间 vs */
.cmp { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.cmp.duel { grid-template-columns: 1fr auto 1fr; align-items: stretch; }
.duel .side { padding: 14px 16px; border-radius: 12px; }
.duel .left { --c: var(--camp-a); background: radial-gradient(120% 100% at 0% 0%, rgba(var(--camp-a-rgb), .16), transparent 70%); text-align: left; }
.duel .right { --c: var(--camp-b); background: radial-gradient(120% 100% at 100% 0%, rgba(var(--camp-b-rgb), .16), transparent 70%); text-align: right; }
.duel .right ul { list-style: none; padding: 0; }
.duel .left ul { list-style: none; padding: 0; }
.duel li { position: relative; }
.duel .vs { align-self: center; font-size: 11px; letter-spacing: .2em; color: var(--ink-3); padding: 6px 2px; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }
.side b { color: var(--c); font-weight: 500; font-size: 15px; }
.side ul { margin: 8px 0 0; padding-left: 18px; font-size: 14px; color: var(--ink-2); }
.side li + li { margin-top: 6px; }
/* 利弊：无框两栏，中间一条细线 */
.cmp.pc { gap: 0; }
.pc .side { padding: 0 18px; }
.pc .side + .side { border-left: 1px solid var(--line); }
.pc .side.pro { --c: var(--sup); padding-left: 0; } .pc .side.con { --c: var(--opp); }
.pc ul { list-style: none; padding: 0; }
.pc li { padding-left: 14px; position: relative; }
.pc li::before { content: ''; position: absolute; left: 0; top: .72em; width: 6px; height: 6px; border-radius: 50%; background: var(--c); opacity: .8; }

/* 步骤：竖向航线 */
.steps { list-style: none; margin: 0; padding: 0; position: relative; }
.steps::before { content: ''; position: absolute; left: 13px; top: 8px; bottom: 8px; width: 1px; background: linear-gradient(var(--sup), rgba(var(--sup-rgb), .1)); }
.steps li { display: flex; gap: 14px; padding: 6px 0; animation: qw-in .5s var(--d) both; }
.steps .n { flex: none; width: 27px; height: 27px; display: grid; place-items: center; border-radius: 50%; background: var(--paper); border: 1px solid var(--sup); color: var(--sup); position: relative; font-size: 11px; }
.steps b { font-weight: 500; } .steps p { margin: 2px 0 0; font-size: 14px; color: var(--ink-2); }

/* 时间线：左边年份、右边事件，中间一串发光的点 */
.tl { list-style: none; margin: 0; padding: 0; }
.tl li { display: grid; grid-template-columns: 84px 1fr; gap: 0 22px; position: relative; padding: 2px 0 14px; animation: qw-in .5s var(--d) both; }
.tl li::before { content: ''; position: absolute; left: 95px; top: 10px; width: 7px; height: 7px; border-radius: 50%; background: var(--ink); box-shadow: 0 0 10px rgba(var(--fg), .6); }
.tl li::after { content: ''; position: absolute; left: 98px; top: 20px; bottom: -2px; width: 1px; background: var(--line); }
.tl li:last-child::after { display: none; }
.tl .t { color: var(--ink); text-align: right; font-size: 13px; padding-top: 2px; }
.tl p { margin: 0 0 0 14px; font-size: 14px; color: var(--ink-2); }

/* 排行：渐隐长条，第一名放大 */
.rank { list-style: none; margin: 0; padding: 0; }
.rank li { display: grid; grid-template-columns: 22px minmax(90px, 180px) 1fr auto; align-items: center; gap: 12px; padding: 6px 0; animation: qw-in .5s var(--d) both; }
.rank li.top .nm { font-size: 17px; color: var(--ink); }
.rank li.top .track { height: 10px; }
.rank .n { color: var(--ink-3); } .rank .nm { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--ink-2); }
.track { height: 5px; border-radius: 5px; overflow: hidden; }
.track i { display: block; height: 100%; border-radius: 5px; background: linear-gradient(90deg, var(--pick), color-mix(in srgb, var(--pick) 15%, transparent));
  animation: grow .9s cubic-bezier(.16, 1, .3, 1) both; transform-origin: left; }
@keyframes grow { from { transform: scaleX(0); } }
.rank .c { color: var(--ink-3); font-size: 11px; }

/* 表格 */
.tbl { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th, td { text-align: left; padding: 7px 10px; border-bottom: 1px solid var(--line); }
thead th { font: 12px var(--mono); color: var(--ink-3); font-weight: 400; }
tbody th { font-weight: 500; white-space: nowrap; }
td { color: var(--ink-2); }
/* 图 */
svg.chart, svg.flow { width: 100%; height: auto; display: block; }
.axis { stroke: var(--line); }
.bar { fill: var(--camp-a); opacity: .85; transform-box: fill-box; transform-origin: bottom; animation: rise-bar .9s var(--d) cubic-bezier(.16, 1, .3, 1) both; cursor: pointer; }
.bar:hover { opacity: 1; }
@keyframes rise-bar { from { transform: scaleY(0); } }
.ln { fill: none; stroke: var(--camp-a); stroke-width: 2; }
.dot { fill: var(--paper); stroke: var(--camp-a); stroke-width: 2; cursor: pointer; }
.val { fill: var(--ink); font: 12px var(--mono); text-anchor: middle; }
.lab { fill: var(--ink-3); font: 12px var(--sans); text-anchor: middle; }
.edge { fill: none; stroke: rgba(var(--blue-rgb), .55); stroke-width: 1.3; }
marker path { fill: rgba(var(--blue-rgb), .8); }
.elab { fill: var(--ink-3); font: 11px var(--sans); }
.node rect { fill: rgba(var(--blue-rgb), .08); stroke: rgba(var(--blue-rgb), .6); }
.node text { fill: var(--ink); font: 13px var(--sans); text-anchor: middle; }

/* 原话：错落的便签，大引号垫底 */
.quotes { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 14px; }
.quote { position: relative; display: block; text-decoration: none; padding: 14px 16px 12px 18px; border-radius: 4px 14px 14px 4px;
  border-left: 2px solid var(--camp-b); background: linear-gradient(100deg, rgba(var(--hi), .05), transparent 80%); transition: transform .25s, background .25s; overflow: hidden; }
.quote:nth-child(even) { margin-top: 18px; }
.quote:hover { transform: translateY(-2px); background: linear-gradient(100deg, rgba(var(--hi), .09), transparent 80%); }
.quote .qm { position: absolute; right: 10px; top: -14px; font: 300 76px/1 Georgia, serif; color: rgba(var(--hi), .08); pointer-events: none; }
.quote p { margin: 6px 0; font-size: 14px; color: var(--ink-2); line-height: 1.7; }
.quote .tag { color: var(--camp-b); font-size: 11px; }

/* 关键数字：无框，大字加光晕 */
.k-metric { padding: 6px 0 2px; }
.metric { position: relative; display: flex; align-items: baseline; gap: 16px; flex-wrap: wrap; }
.metric b { font: 200 clamp(48px, 7vw, 72px)/1 var(--sans); font-stretch: 118%; letter-spacing: -.02em; color: var(--ink);
  text-shadow: 0 0 28px rgba(var(--camp-a-rgb), .45); }
.metric span { color: var(--ink-2); font-size: 15px; max-width: 26em; }
.metric .halo { position: absolute; left: -30px; top: 50%; width: 220px; height: 120px; transform: translateY(-50%); z-index: -1; pointer-events: none;
  background: radial-gradient(closest-side, rgba(var(--camp-a-rgb), .16), transparent); }

/* 查证 */
.ev { list-style: none; margin: 0; padding: 0; }
.ev li { display: flex; gap: 12px; align-items: baseline; padding: 6px 0; border-bottom: 1px solid var(--line); }
.ev li:last-child { border-bottom: 0; }
.vd { flex: none; padding: 1px 8px; border-radius: 4px; border: 1px solid currentColor; font-size: 11px; }
.vd.ok { color: var(--sup); } .vd.bad { color: var(--opp); } .vd.meh { color: var(--ink-3); } .vd.part { color: var(--amber); }

/* 来源 */
.cites { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 12px; font-size: 11px; }
.panel .cites { padding-top: 10px; border-top: 1px dashed var(--line); }
.cite { text-decoration: none; min-width: 20px; height: 20px; padding: 0 5px; display: inline-grid; place-items: center; border-radius: 10px;
  border: 1px solid var(--line); color: var(--ink-2); font-size: 11px; transition: border-color .2s, color .2s; }
.cite:hover { border-color: var(--camp-a); color: var(--ink); }
.yr { margin-left: auto; }
@media (max-width: 640px) {
  .cmp, .cmp.duel { grid-template-columns: 1fr; } .duel .vs { justify-self: center; } .duel .right { text-align: left; }
  .pc .side { padding: 0; } .pc .side + .side { border-left: 0; padding-top: 12px; }
  .qw.panel { padding: 14px 14px 12px; } .rank li { grid-template-columns: 18px 1fr auto; } .rank .track { grid-column: 2 / 4; }
  .tl li { grid-template-columns: 64px 1fr; } .tl li::before { left: 75px; } .tl li::after { left: 78px; }
  .quote:nth-child(even) { margin-top: 0; }
}
@media (prefers-reduced-motion: reduce) { .qw, .steps li, .tl li, .rank li, .track i, .bar { animation: none; } }
</style>
