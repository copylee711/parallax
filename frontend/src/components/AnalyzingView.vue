<script setup lang="ts">
// 分析中（规格 05 §6）：星图成形的过程，每一步只展示这一步的信息：
//   想怎么搜：一条光年轴从左到右亮起，分成六个时间片
//   检索：探针移到正在搜的时间片，读到的回答像星落在那一段上；同时只露一句高赞摘录
//   读观点：每颗星吐出细小的光点（主张），旧的星淡到三成
//   归纳命题：光点汇向十几个命题锚点，命题一条条写出来
//   判立场：星与锚点之间牵出细线，锚点在两色之间闪烁
//   划分阵营：线收起，星被引力拉成两团，等着在星图里成为两颗行星
// 收到 partial 后父组件切到结果页，由星图幻灯片接着播。
import { computed, defineAsyncComponent, onBeforeUnmount, ref, watch } from 'vue'
import { TYPE_LABEL } from '../api'
import { hash01, shape } from '../lib/geo'
import type { Live, StageState } from '../lib/live'

const KanshanBuddy = defineAsyncComponent(() => import('./KanshanBuddy.vue'))

const props = defineProps<{ question: string; live: Live; connected: boolean; failed: { message: string } | null }>()

const STAGES: { key: string; name: string }[] = [
  { key: 'rewrite', name: '想想怎么搜' },
  { key: 'retrieve', name: '去知乎检索' },
  { key: 'claims', name: '读每个回答的观点' },
  { key: 'propositions', name: '归纳成命题' },
  { key: 'stance', name: '两位判官判立场' },
  { key: 'camps', name: '划分阵营' },
  { key: 'compose', name: '起名、写论证' },
]
const BANDS = [
  { key: '2012-2015', label: '2012–15' }, { key: '2016-2018', label: '2016–18' }, { key: '2019-2020', label: '2019–20' },
  { key: '2021-2022', label: '2021–22' }, { key: '2023-2024', label: '2023–24' }, { key: 'recent', label: '近一年' },
]
const W = 1050, H = 500, BASE = 410, X0 = 60, X1 = 990
const colW = (X1 - X0) / BANDS.length
const colX = (i: number) => X0 + (i + 0.5) * colW

const st = (k: string) => props.live.stages[k]?.state ?? 'wait'
const ORDER = ['rewrite', 'retrieve', 'claims', 'props', 'stance', 'camps']
const phase = computed(() => {
  if (props.failed) return 'failed'
  if (st('camps') !== 'wait') return 'camps'
  if (st('stance') !== 'wait' && props.live.props.length) return 'stance'
  if (props.live.props.length) return 'props'
  if (props.live.claims.count > 0 && st('retrieve') === 'done') return 'claims'
  if (st('retrieve') !== 'wait') return 'retrieve'
  return 'rewrite'
})
const after = (p: string) => ORDER.indexOf(phase.value) >= ORDER.indexOf(p)

// 墨点：每个时间片按读到的回答数往上堆
interface Dot { id: string; b: number; x: number; y: number; cx: number; cy: number }
const dots = computed<Dot[]>(() => {
  const out: Dot[] = []
  BANDS.forEach((band, b) => {
    const n = props.live.bands[band.key] ?? 0
    for (let j = 0; j < n; j++) {
      const id = `${band.key}-${j}`
      const row = Math.floor(j / 7), col = j % 7
      out.push({
        id, b,
        x: colX(b) - 54 + col * 18 + (hash01(id, 7) - 0.5) * 8,
        y: BASE - 12 - row * 13 + (hash01(id, 8) - 0.5) * 5,
        // 阵营阶段被引力拉成左右两团（在星图里成为两颗行星）
        cx: W / 2 + (hash01(id, 12) < 0.5 ? -230 : 230) + gauss(id, 9) * 55,
        cy: 230 + gauss(id, 10) * 45,
      })
    }
  })
  return out
})

function gauss(id: string, salt: number) {
  return Math.sqrt(-2 * Math.log(hash01(id, salt) + 1e-6)) * Math.cos(2 * Math.PI * hash01(id, salt + 50))
}

// 命题节点：三列排开
const nodes = computed(() => props.live.props.map((p, i) => ({
  ...p, i, x: 70 + (i % 3) * 330, y: 60 + Math.floor(i / 3) * 44,
})))

// 主张笔画：随抽主张进度出现，最多 150 道
const MAXD = 150
const dashes = computed(() => {
  const n = after('claims') ? Math.min(MAXD, props.live.claims.count) : 0
  const ds = dots.value
  return Array.from({ length: n }, (_, i) => {
    const src = ds.length ? ds[Math.floor(hash01('s' + i, 3) * ds.length)] : { x: W / 2, y: BASE }
    const node = nodes.value.length ? nodes.value[i % nodes.value.length] : null
    return {
      i, sx: src.x, sy: src.y,
      x: 90 + hash01('d' + i, 1) * 870, y: 70 + hash01('d' + i, 2) * 220,
      rot: (hash01('d' + i, 4) - 0.5) * 50,
      nx: node ? node.x : 0, ny: node ? node.y : 0,
    }
  })
})

// 立场连线：数量跟着判立场的进度增长
const links = computed(() => {
  if (!nodes.value.length || !dots.value.length) return []
  const p = props.live.stance.total ? props.live.stance.done / props.live.stance.total : 0
  const n = Math.round(p * 110)
  return Array.from({ length: n }, (_, i) => {
    const d = dots.value[Math.floor(hash01('l' + i, 5) * dots.value.length)]
    const nd = nodes.value[Math.floor(hash01('l' + i, 6) * nodes.value.length)]
    return { i, d: `M${d.x},${d.y}C${d.x},${(d.y + nd.y) / 2} ${nd.x},${(d.y + nd.y) / 2 + 40} ${nd.x},${nd.y + 6}` }
  })
})

// 笔尖：检索时停在正在搜的时间片
const tipX = computed(() => {
  const b = BANDS.findIndex(x => x.key === props.live.search?.band)
  return b >= 0 ? colX(b) : X0
})

// 引文：每 2.6 秒最多换一次
const quote = ref(props.live.quote)
let lastSwap = 0
let pending: number | null = null
watch(() => props.live.quote, q => {
  const wait = Math.max(0, lastSwap + 2600 - Date.now())
  if (pending) clearTimeout(pending)
  pending = window.setTimeout(() => { quote.value = q; lastSwap = Date.now(); pending = null }, wait)
})
onBeforeUnmount(() => { if (pending) clearTimeout(pending) })

// 字幕：每一步一句话，只说这一步在做什么
const caption = computed(() => {
  const l = props.live
  switch (phase.value) {
    case 'rewrite': return '先想想，这个问题大家会换哪些说法来问'
    case 'retrieve': {
      const b = BANDS.find(x => x.key === l.search?.band)
      return l.search && b ? `到 ${b.label} 的回答里搜「${l.search.query}」，新读到 ${l.search.fresh} 个` : '去知乎检索'
    }
    case 'claims': return `读了 ${l.claims.done} / ${l.claims.total} 个回答，记下 ${l.claims.count} 条观点`
    case 'props': return `把 ${l.claims.count} 条观点合并成 ${l.props.length} 条命题`
    case 'stance': return `两位判官逐个判断：每个回答支持还是反对每条命题（${l.stance.done} / ${l.stance.total}）`
    case 'camps': return '按立场把回答分成两拨，星图马上出来'
    default: return ''
  }
})
// 字幕切换只按阶段，检索中的计数就地更新，不每次重播入场动画
const capKey = computed(() => phase.value)

const secs = (s: StageState) => (s.started && s.ended && s.ended - s.started > 150 ? ((s.ended - s.started) / 1000).toFixed(1) + ' 秒' : '')
const KANSHAN: Record<string, string> = {
  rewrite: '先想想这个问题，大家会怎么问。',
  retrieve: '我去 2012 年翻翻，再去近一年看看。',
  claims: '一个个读，把每个人的意思记下来。',
  props: '好多说法其实是一个意思，合并一下。',
  stance: '两位判官各看一遍，看法不一致的就不算。',
  camps: '这两拨人看到的，不是同一面。',
}
const buddy = ref<{ say: (t: string, m?: 'idle' | 'wave' | 'point' | 'look' | 'sleep', ms?: number) => void } | null>(null)
watch([phase, buddy], ([p]) => { buddy.value?.say(KANSHAN[p] ?? '准备出发。', 'look', 0) }, { immediate: true })
const short = (s: string) => (s.length > 17 ? s.slice(0, 17) + '…' : s)
</script>

<template>
  <div class="ana">
    <p v-if="!connected && !failed" class="lost sans">连接断了，正在接上……</p>

    <aside class="rail" aria-label="分析进度">
      <ol>
        <li v-for="s in STAGES" :key="s.key" :class="live.stages[s.key]?.state ?? 'wait'">
          <span class="dot" aria-hidden="true" />
          <span class="nm">{{ s.name }}</span>
          <span class="tm sans">{{ live.stages[s.key] ? secs(live.stages[s.key]) : '' }}</span>
        </li>
      </ol>
      <p class="hint sans">关掉页面分析也不会停。稍后回到这个链接就能看到结果。</p>
    </aside>

    <section class="stage">
      <h1>{{ question }}</h1>

      <div v-if="failed" class="fail">
        <p>{{ failed.message }}</p>
        <p class="muted sans small">可以换个问法再试，或者先看看已经画好的议题。</p>
        <a class="btn ghost" href="/">回首页</a>
      </div>

      <template v-else>
        <div class="count sans">
          <b>{{ live.total }}</b> 个回答
          <template v-if="live.claims.count"> · <b>{{ live.claims.count }}</b> 条观点</template>
          <template v-if="live.props.length"> · <b>{{ live.props.length }}</b> 条命题</template>
        </div>

        <svg class="paint" :class="'ph-' + phase" :viewBox="`0 0 ${W} ${H}`" role="img" aria-label="分析过程示意">
          <defs>
            <radialGradient id="starglow">
              <stop offset="0" stop-color="#e6edf3" stop-opacity=".9" />
              <stop offset=".25" stop-color="#e6edf3" stop-opacity=".35" />
              <stop offset="1" stop-color="#e6edf3" stop-opacity="0" />
            </radialGradient>
            <radialGradient id="tipglow">
              <stop offset="0" style="stop-color: var(--sup); stop-opacity: .55" />
              <stop offset="1" style="stop-color: var(--sup); stop-opacity: 0" />
            </radialGradient>
          </defs>

          <!-- 时间带：一笔描出 -->
          <g class="timeline">
            <path :d="`M${X0},${BASE}L${X1},${BASE}`" class="base" pathLength="1" />
            <g v-for="(b, i) in BANDS" :key="b.key" class="band" :class="{ lit: live.bands[b.key] }">
              <line :x1="X0 + i * colW" :x2="X0 + i * colW" :y1="BASE - 5" :y2="BASE + 5" class="tick" />
              <text :x="colX(i)" :y="BASE + 26" class="bl sans">{{ b.label }}</text>
              <text :x="colX(i)" :y="BASE + 44" class="bn sans">{{ live.bands[b.key] ? live.bands[b.key] + ' 个' : '' }}</text>
            </g>
            <circle class="tip" :cx="tipX" :cy="BASE" r="22" fill="url(#tipglow)" />
            <circle class="tipdot" :cx="tipX" :cy="BASE" r="3.5" />
          </g>

          <!-- 立场连线 -->
          <g class="links">
            <path v-for="l in links" :key="l.i" :d="l.d" pathLength="1" />
          </g>

          <!-- 回答墨点 -->
          <g class="dots">
            <circle v-for="d in dots" :key="d.id" :cx="d.x" :cy="d.y" r="7" fill="url(#starglow)"
                    :style="phase === 'camps' ? { transform: `translate(${d.cx - d.x}px, ${d.cy - d.y}px)`, transitionDelay: (hash01(d.id, 11) * 400) + 'ms' } : undefined" />
          </g>

          <!-- 主张笔画 -->
          <g class="dashes">
            <g v-for="d in dashes" :key="d.i" class="dash"
               :style="{ '--sx': `${d.sx - d.x}px`, '--sy': `${d.sy - d.y}px`,
                         transform: after('props') && d.nx ? `translate(${d.nx - d.x}px, ${d.ny - d.y}px) scale(.2)` : undefined,
                         transitionDelay: (d.i * 6) + 'ms' }">
              <line :x1="d.x - 7" :x2="d.x + 7" :y1="d.y" :y2="d.y" :transform="`rotate(${d.rot} ${d.x} ${d.y})`" />
            </g>
          </g>

          <!-- 命题 -->
          <g class="nodes">
            <g v-for="n in nodes" :key="n.id" class="node" :style="{ animationDelay: 500 + n.i * 110 + 'ms' }">
              <path :d="shape(n.type, n.x, n.y, 6)" :style="{ animationDelay: (n.i % 5) * 0.3 + 's' }" />
              <text :x="n.x + 14" :y="n.y + 5" class="nt" :style="{ animationDelay: 650 + n.i * 110 + 'ms' }">{{ short(n.text) }}</text>
            </g>
          </g>
        </svg>

        <div class="capline" aria-live="polite">
          <Transition name="cap" mode="out-in">
            <p :key="capKey" class="caption">{{ caption }}</p>
          </Transition>
        </div>

        <Transition name="quote" mode="out-in">
          <blockquote v-if="quote && phase === 'retrieve'" :key="quote.id" class="quote">
            <p>「{{ quote.excerpt }}」</p>
            <cite class="sans">{{ quote.author || '匿名用户' }} · {{ quote.year }} · 赞同 {{ quote.votes }}</cite>
          </blockquote>
          <ul v-else-if="phase === 'props' || phase === 'stance'" class="legend sans">
            <li v-for="t in (['fact', 'value', 'definition', 'prediction'] as const)" :key="t">
              <svg width="12" height="12" aria-hidden="true"><path :d="shape(t, 6, 6, 4)" /></svg>{{ TYPE_LABEL[t] }}
            </li>
          </ul>
        </Transition>
      </template>

      <div v-if="!failed" class="kanshan">
        <KanshanBuddy ref="buddy" :width="130" :height="160" side="right" />
      </div>
    </section>
  </div>
</template>

<style scoped>
.ana { display: grid; grid-template-columns: 200px 1fr; gap: 40px; padding: 36px 0 80px; min-height: 80vh; }
@media (max-width: 820px) { .ana { grid-template-columns: 1fr; gap: 16px; } }
.lost { position: fixed; top: 0; left: 0; right: 0; text-align: center; padding: 6px; background: var(--opp); color: #fff; font-size: 13px; z-index: 60; }
.rail ol { list-style: none; margin: 0; padding: 0; }
.rail ol { border-top: 1px solid var(--line); }
.rail li { display: grid; grid-template-columns: 18px 1fr auto; gap: 10px; align-items: center; padding: 10px 0; color: var(--ink-3); font-size: 14px; transition: color .5s; border-bottom: 1px solid var(--line); }
.rail li.run { color: var(--ink); font-weight: 500; }
.rail li.done { color: var(--ink-2); }
.dot { width: 8px; height: 8px; border-radius: 50%; border: 1.5px solid currentColor; justify-self: center; transition: background .5s; }
.run .dot { background: var(--ink); border-color: var(--ink); box-shadow: 0 0 10px var(--ink); animation: pulse 1.2s ease-in-out infinite; }
.done .dot { background: var(--ink-2); border-color: var(--ink-2); }
@keyframes pulse { 50% { transform: scale(1.5); opacity: .5; } }
.tm { font: 11px var(--mono); color: var(--ink-3); }
.hint { font-size: 12px; color: var(--ink-3); margin-top: 18px; line-height: 1.6; }
@media (max-width: 820px) {
  .rail ol { display: flex; overflow-x: auto; gap: 14px; }
  .rail li { grid-template-columns: 12px auto; white-space: nowrap; font-size: 13px; }
  .tm, .hint { display: none; }
}
h1 { font-size: clamp(22px, 3vw, 32px); margin: 0 0 6px; }
.count { font-size: 13px; color: var(--ink-2); }
.count b { font: 560 24px var(--sans); color: var(--ink); font-variant-numeric: tabular-nums; }

.paint { width: 100%; height: auto; display: block; overflow: visible; margin-top: 8px; }
/* 时间带：起笔描出，笔尖发光 */
.base { stroke: var(--ink-3); stroke-width: 1; stroke-linecap: round; stroke-dasharray: 1; stroke-dashoffset: 1;
  animation: draw 1.8s cubic-bezier(.65, 0, .35, 1) .2s forwards; }
@keyframes draw { to { stroke-dashoffset: 0; } }
.tick { stroke: var(--ink-3); }
.bl { font: 12px var(--mono); text-anchor: middle; fill: var(--ink-3); transition: fill .6s; }
.bn { font: 11px var(--mono); text-anchor: middle; fill: var(--ink-2); }
.band.lit .bl { fill: var(--ink); }
.tip, .tipdot { transition: cx 1s cubic-bezier(.65, 0, .35, 1), opacity .6s; }
.tip { animation: breathe 1.6s ease-in-out infinite; }
.tipdot { fill: var(--ink); }
@keyframes breathe { 50% { opacity: .45; } }
.paint:not(.ph-retrieve):not(.ph-rewrite) .tip, .paint:not(.ph-retrieve):not(.ph-rewrite) .tipdot { opacity: 0; animation: none; }

/* 墨点：落下；之后的阶段淡到三成（旧笔画让位给新信息） */
.dots circle { fill-opacity: 1; animation: drop .7s cubic-bezier(.16, 1, .3, 1) both;
  transition: transform 1.4s cubic-bezier(.65, 0, .35, 1), fill-opacity .8s; }
@keyframes drop { from { transform: translateY(-46px); opacity: 0; } }
.ph-claims .dots circle, .ph-props .dots circle, .ph-stance .dots circle { opacity: .35; }
.ph-camps .dots circle { opacity: 1; }

/* 主张笔画：从墨点升起；归纳时汇向命题并消失 */
.dash { animation: rise 1.1s cubic-bezier(.16, 1, .3, 1) both; transition: transform 1.3s cubic-bezier(.65, 0, .35, 1), opacity 1.3s; }
.dash line { stroke: var(--ink); stroke-opacity: .6; stroke-width: 1.2; stroke-linecap: round; }
@keyframes rise { from { transform: translate(var(--sx), var(--sy)); opacity: 0; } }
.ph-props .dash, .ph-stance .dash, .ph-camps .dash { opacity: 0; }

/* 命题：图形先落，再写字 */
.node { animation: pop .6s cubic-bezier(.16, 1, .3, 1) both; transition: opacity .8s; }
@keyframes pop { from { opacity: 0; transform: translateY(6px); } }
.node path { fill: var(--paper); stroke: var(--ink); stroke-width: 1.1; }
.nt { font-size: 14px; fill: var(--ink-2); animation: write .9s ease-out both; }
@keyframes write { from { clip-path: inset(0 100% 0 0); } to { clip-path: inset(0 0 0 0); } }
.ph-stance .node path { animation: judge 1.6s ease-in-out infinite; }
@keyframes judge { 0%, 100% { fill: var(--paper); } 30% { fill: var(--sup); } 65% { fill: var(--opp); } }
.ph-camps .node { opacity: 0; }

/* 立场连线：一根根描出 */
.links path { fill: none; stroke: var(--ink); stroke-opacity: .12; stroke-width: .8; stroke-dasharray: 1; stroke-dashoffset: 1;
  animation: draw 1.2s cubic-bezier(.65, 0, .35, 1) forwards; transition: opacity .8s; }
.ph-camps .links path { opacity: 0; }

.capline { position: relative; min-height: 34px; margin-top: 4px; }
.caption { margin: 0; text-align: center; font-size: 18px; font-weight: 420; color: var(--ink); }
.cap-enter-active, .quote-enter-active { transition: opacity .6s ease-out, transform .6s cubic-bezier(.16, 1, .3, 1); }
.cap-leave-active, .quote-leave-active { transition: opacity .3s; }
.cap-enter-from, .quote-enter-from { opacity: 0; transform: translateY(8px); }
.cap-leave-to, .quote-leave-to { opacity: 0; }
.quote { max-width: 40em; margin: 16px auto 0; text-align: center; }
.quote p { margin: 0; font-size: 15px; color: var(--ink-2); line-height: 1.8; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.quote cite { font-style: normal; font-size: 12px; color: var(--ink-3); }
.legend { display: flex; gap: 16px; justify-content: center; list-style: none; padding: 0; margin: 14px 0 0; font-size: 12px; color: var(--ink-3); }
.legend li { display: inline-flex; gap: 5px; align-items: center; }
.legend path { fill: none; stroke: var(--ink-2); stroke-width: 1.2; }
.kanshan { display: flex; justify-content: flex-end; margin-top: 8px; }
@media (max-width: 760px) { .kanshan { display: none; } }
.fail { padding: 30px 0; }
.small { font-size: 13px; }
</style>
