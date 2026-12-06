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
  const W = 560, rowH = 92, boxW = 150, boxH = 40
  const pos: Record<string, { x: number; y: number }> = {}
  rows.forEach((ids, r) => ids.forEach((id, i) => { pos[id] = { x: (W / (ids.length + 1)) * (i + 1), y: 28 + r * rowH } }))
  return {
    W, H: 28 + (rows.length - 1) * rowH + boxH + 14, boxW, boxH,
    nodes: nodes.map(n => ({ ...n, ...pos[n.id] })),
    edges: edges.map(e => ({ ...e, a: pos[e.from], b: pos[e.to] })).filter(e => e.a && e.b),
  }
})

const VERDICT: Record<string, string> = { 属实: 'ok', 不实: 'bad', 存疑: 'meh', 部分属实: 'part' }
const year = (ts: number) => (ts ? new Date(ts * 1000).getFullYear() : '')
</script>

<template>
  <figure class="qw" :class="'k-' + w.kind">
    <figcaption class="head mono">
      <span>{{ TITLE[w.kind] ?? w.kind }}</span>
      <span v-if="w.kind === 'stance_bar'" class="dim">{{ w.pending ? '统计中…' : `${w.judged_by === 'judges' ? '双判官合议' : '大模型初判'} · ${stance?.total ?? 0} 条回答` }}</span>
      <span v-if="w.schematic" class="dim">示意，不含数据</span>
    </figcaption>

    <!-- 表态分布 -->
    <template v-if="w.kind === 'stance_bar'">
      <p class="claim">“{{ w.claim }}”</p>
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
    <div v-else-if="w.kind === 'compare_cards'" class="cmp">
      <div v-for="side in ['left', 'right']" :key="side" class="side" :class="side">
        <b>{{ w[side].title }}</b>
        <ul><li v-for="(p, i) in w[side].points" :key="i">{{ p }}</li></ul>
      </div>
    </div>

    <!-- 利与弊 -->
    <div v-else-if="w.kind === 'pros_cons'" class="cmp pc">
      <div class="side pro"><b>利</b><ul><li v-for="(p, i) in w.pros" :key="i">{{ p.text }}</li></ul></div>
      <div class="side con"><b>弊</b><ul><li v-for="(p, i) in w.cons" :key="i">{{ p.text }}</li></ul></div>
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
      <li v-for="(s, i) in w.items" :key="i"><span class="mono t">{{ s.label }}</span><p>{{ s.text }}</p></li>
    </ol>

    <!-- 被推荐最多 -->
    <ol v-else-if="w.kind === 'ranking'" class="rank">
      <li v-for="(it, i) in w.items" :key="it.name">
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
        <rect :x="n.x - flow.boxW / 2" :y="n.y" :width="flow.boxW" :height="flow.boxH" rx="6" />
        <text :x="n.x" :y="n.y + flow.boxH / 2 + 5">{{ n.label }}</text>
      </g>
    </svg>

    <!-- 原话 -->
    <div v-else-if="w.kind === 'quote_wall'" class="quotes">
      <a v-for="q in w.items" :key="q.source" :href="q.url" target="_blank" rel="noopener" class="quote"
         @mouseenter="emit('hover', q.source)" @mouseleave="emit('hover', null)">
        <span v-if="q.note" class="mono tag">{{ q.note }}</span>
        <p>{{ q.quote }}…</p>
        <span class="mono dim">{{ q.author || '匿名' }} · {{ q.votes }} 赞</span>
      </a>
    </div>

    <!-- 关键数字 -->
    <div v-else-if="w.kind === 'metric'" class="metric"><b>{{ w.value }}</b><span>{{ w.label }}</span></div>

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
.qw { margin: 22px 0; padding: 18px 20px 14px; border: 1px solid var(--line); border-radius: 10px;
  background: linear-gradient(180deg, rgba(var(--hi), .035), rgba(var(--hi), .01)); animation: qw-in .6s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes qw-in { from { opacity: 0; transform: translateY(10px); filter: blur(4px); } }
.head { display: flex; justify-content: space-between; gap: 12px; color: var(--ink-3); margin-bottom: 12px; text-transform: lowercase; }
.dim { color: var(--ink-3); }
.claim { margin: 0 0 12px; font-size: 15px; color: var(--ink); }
/* 表态分布 */
.sbar { display: flex; height: 10px; border-radius: 5px; overflow: hidden; background: rgba(var(--hi), .07); }
.sbar i { height: 100%; transition: width 1s cubic-bezier(.16, 1, .3, 1); }
.sbar .sp { background: var(--sup); } .sbar .op { background: var(--opp); }
.sbar.pending { background: linear-gradient(90deg, rgba(var(--hi), .05), rgba(var(--hi), .16), rgba(var(--hi), .05)); background-size: 200% 100%; animation: shimmer 1.4s linear infinite; }
@keyframes shimmer { to { background-position: -200% 0; } }
.slegend { display: flex; flex-wrap: wrap; gap: 14px; margin-top: 8px; }
.slegend .s { color: var(--sup); } .slegend .o { color: var(--opp); } .slegend .note { margin-left: auto; }
/* 两方 / 利弊 */
.cmp { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.side { padding: 12px 14px; border-radius: 8px; border: 1px solid var(--line); border-top: 2px solid var(--c); }
.side.left { --c: var(--camp-a); } .side.right { --c: var(--camp-b); } .side.pro { --c: var(--sup); } .side.con { --c: var(--opp); }
.side b { color: var(--c); font-weight: 500; }
.side ul { margin: 8px 0 0; padding-left: 18px; font-size: 14px; color: var(--ink-2); }
.side li + li { margin-top: 4px; }
/* 步骤：竖向航线 */
.steps { list-style: none; margin: 0; padding: 0; position: relative; }
.steps::before { content: ''; position: absolute; left: 13px; top: 8px; bottom: 8px; width: 1px; background: linear-gradient(var(--sup), rgba(var(--sup-rgb), .1)); }
.steps li { display: flex; gap: 14px; padding: 6px 0; animation: qw-in .5s var(--d) both; }
.steps .n { flex: none; width: 27px; height: 27px; display: grid; place-items: center; border-radius: 50%; background: var(--paper); border: 1px solid var(--sup); color: var(--sup); position: relative; }
.steps b { font-weight: 500; } .steps p { margin: 2px 0 0; font-size: 14px; color: var(--ink-2); }
/* 时间线 */
.tl { list-style: none; margin: 0; padding: 0; border-left: 1px solid var(--line); }
.tl li { position: relative; padding: 4px 0 10px 18px; }
.tl li::before { content: ''; position: absolute; left: -4px; top: 11px; width: 7px; height: 7px; border-radius: 50%; background: var(--ink-2); }
.tl .t { color: var(--ink); } .tl p { margin: 2px 0 0; font-size: 14px; color: var(--ink-2); }
/* 排行 */
.rank { list-style: none; margin: 0; padding: 0; }
.rank li { display: grid; grid-template-columns: 22px minmax(90px, 160px) 1fr auto; align-items: center; gap: 12px; padding: 5px 0; }
.rank .n { color: var(--ink-3); } .rank .nm { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.track { height: 6px; border-radius: 3px; background: rgba(var(--hi), .07); overflow: hidden; }
.track i { display: block; height: 100%; background: var(--pick); animation: grow .9s cubic-bezier(.16, 1, .3, 1) both; transform-origin: left; }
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
/* 原话 */
.quotes { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
.quote { display: block; text-decoration: none; padding: 12px 14px; border: 1px solid var(--line); border-radius: 8px; transition: border-color .2s, transform .2s; }
.quote:hover { border-color: var(--ink-3); transform: translateY(-1px); }
.quote p { margin: 6px 0; font-size: 14px; color: var(--ink-2); line-height: 1.65; }
.quote .tag { color: var(--camp-a); }
/* 关键数字 */
.metric { display: flex; align-items: baseline; gap: 14px; flex-wrap: wrap; }
.metric b { font: 300 44px/1 var(--sans); font-stretch: 115%; letter-spacing: -.01em; }
.metric span { color: var(--ink-2); }
/* 查证 */
.ev { list-style: none; margin: 0; padding: 0; }
.ev li { display: flex; gap: 12px; align-items: baseline; padding: 6px 0; border-bottom: 1px solid var(--line); }
.ev li:last-child { border-bottom: 0; }
.vd { flex: none; padding: 1px 8px; border-radius: 4px; border: 1px solid currentColor; font-size: 11px; }
.vd.ok { color: var(--sup); } .vd.bad { color: var(--opp); } .vd.meh { color: var(--ink-3); } .vd.part { color: var(--amber); }
/* 来源 */
.cites { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 14px; padding-top: 10px; border-top: 1px dashed var(--line); }
.cite { text-decoration: none; min-width: 20px; height: 20px; padding: 0 5px; display: inline-grid; place-items: center; border-radius: 10px;
  border: 1px solid var(--line); color: var(--ink-2); font-size: 11px; transition: border-color .2s, color .2s; }
.cite:hover { border-color: var(--camp-a); color: var(--ink); }
.yr { margin-left: auto; }
@media (max-width: 640px) { .cmp { grid-template-columns: 1fr; } .qw { padding: 14px 14px 12px; } .rank li { grid-template-columns: 18px 1fr auto; } .rank .track { grid-column: 2 / 4; } }
</style>
