<script setup lang="ts">
// 快答页（规格 07 §5）：/q?q=问题 现场生成（流式），/q/{id} 读已存结果。
// 正文按段落渲染，[s3] 变成可点的来源标号；组件插在它前面那段之后；右侧来源栏与正文、组件互相高亮。
// 结尾在值得时给出"展开星图深研"：已有星图直接打开，否则提交深研并复用同一个问题。
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import type { QuickDeep, QuickSource, QuickWidget as QW } from '../api'
import { api, ApiError, quickApi, quickStream } from '../api'
import { archive, offline, demoPath, demo } from '../lib/demo'
import { BRAND } from '../brand'
import MiniMap from '../components/MiniMap.vue'
import QuickAsk from '../components/QuickAsk.vue'
import QuickWidget from '../components/QuickWidget.vue'
import ZhidaCompare from '../components/ZhidaCompare.vue'
import { LENS } from '../lib/lens'
import { skyWarp } from '../lib/sky'
import { go, replacePath } from '../router'

const props = defineProps<{ id: string | null; q: string | null }>()

type Phase = 'search' | 'write' | 'done' | 'error'
const st = reactive({
  qid: props.id as string | null,
  question: props.q ?? '',
  phase: 'search' as Phase,
  cached: false,
  route: null as null | { lens: keyof typeof LENS; name: string; low: boolean },
  sources: [] as QuickSource[],
  body: '',
  widgets: [] as QW[],
  deep: null as QuickDeep | null,
  error: '',
})
const hovered = ref<string | null>(null)
const copied = ref(false)
const deepBusy = ref(false)
const sourcesEl = ref<HTMLElement>()
const deepErr = ref('')
const t0 = performance.now()
const elapsed = ref<number | null>(null)
let abort: AbortController | null = null

const byId = computed(() => Object.fromEntries(st.sources.map(s => [s.id, s])))
const zhihuCount = computed(() => st.sources.filter(s => s.kind === 'zhihu').length)
const webCount = computed(() => st.sources.length - zhihuCount.value)

/** 正文切成段落；最后一段在生成中时可能还没写完 */
const paras = computed(() => st.body.split('\n').map(p => p.trim()).filter(Boolean))
/** 第 i 段（从 1 数）之后要插的组件；after=0 的放在最前面 */
function widgetsAfter(i: number) { return st.widgets.filter(w => w.after === i) }
const tailWidgets = computed(() => st.widgets.filter(w => w.after > paras.value.length))

/** 段落里的 [s3] 换成来源标号；其余文本转义。不认识的编号直接去掉（01 §6.2）。 */
type Seg = { t: 'text'; v: string } | { t: 'cite'; id: string } | { t: 'b'; v: string }
function segs(p: string): Seg[] {
  const out: Seg[] = []
  const re = /\[(s\d+)\]|\*\*(.+?)\*\*/g
  let last = 0
  let m: RegExpExecArray | null
  while ((m = re.exec(p))) {
    if (m.index > last) out.push({ t: 'text', v: p.slice(last, m.index) })
    if (m[1]) { if (byId.value[m[1]]) out.push({ t: 'cite', id: m[1] }) }
    else out.push({ t: 'b', v: m[2] })
    last = re.lastIndex
  }
  if (last < p.length) out.push({ t: 'text', v: p.slice(last).replace(/\[s\d*$/, '') })
  return out
}
const citedSet = computed(() => new Set([...st.body.matchAll(/\[(s\d+)\]/g)].map(m => m[1])))

function onEvent(type: string, d: any) {
  if (type === 'meta') {
    st.qid = d.id; st.cached = d.cached
    // 地址换成 /q/{id}：可分享，刷新后从库里读；不触发换页
    replacePath(`/q/${d.id}`)
  } else if (type === 'route') st.route = d
  else if (type === 'sources') { st.sources = d.items; st.phase = 'write' }
  else if (type === 'delta') st.body += d.text
  else if (type === 'widget') st.widgets.push(d)
  else if (type === 'widget_update') {
    const w = st.widgets.find(x => x.id === d.id)
    if (w) Object.assign(w, d)
  } else if (type === 'deep') st.deep = d
  else if (type === 'done') { st.phase = 'done'; elapsed.value = (performance.now() - t0) / 1000 }
  else if (type === 'error') { st.phase = 'error'; st.error = d.message }
}

async function start() {
  if (props.id) {
    try {
      const s = await quickApi.get(props.id)
      Object.assign(st, { question: s.question, route: s.route, sources: s.sources, body: s.body, widgets: s.widgets,
                          deep: s.deep, phase: 'done', cached: true })
    } catch (e) {
      st.phase = 'error'
      st.error = e instanceof ApiError ? e.message : '读取失败。'
    }
    return
  }
  if (!props.q) { go('/'); return }
  abort = new AbortController()
  try {
    await quickStream(props.q, onEvent, abort.signal)
    if (st.phase !== 'done' && st.phase !== 'error' && !abort.signal.aborted) {
      st.phase = 'error'; st.error = '连接中断了，刷新再试一次。'
    }
  } catch (e) {
    st.phase = 'error'
    st.error = e instanceof ApiError ? e.message : '出了点问题，请稍后再试。'
  }
}

async function goDeep() {
  if (!st.deep) return
  deepErr.value = ''
  if (st.deep.topic_id) { go(`/t/${st.deep.topic_id}`); return }
  if (st.question.length > 60) { deepErr.value = '深研的问题最长 60 个字，回首页改短一点再试。'; return }
  deepBusy.value = true
  skyWarp()
  try {
    const [r] = await Promise.all([api.submit(st.question), new Promise(res => setTimeout(res, 700))])
    go(`/t/${r.topic_id}`)
  } catch (e) {
    deepErr.value = e instanceof ApiError ? e.message : '提交失败，请稍后再试。'
  } finally {
    deepBusy.value = false
  }
}

const year = (ts: number) => (ts ? new Date(ts * 1000).getFullYear() : '')
const lens = computed(() => (st.route ? LENS[st.route.lens] : null))
const DEEP_LABEL: Record<string, string> = { debate: '两派星球', review: '口碑卫星', pick: '候选星团', guide: '攻略航线' }

async function share() {
  try {
    await navigator.clipboard.writeText(location.href)
    copied.value = true
    setTimeout(() => (copied.value = false), 1800)
  } catch { /* 剪贴板不可用时忽略 */ }
}

function scrollToSource(id: string) {
  const aside = sourcesEl.value
  const el = document.getElementById('src-' + id)
  // 仅在桌面侧栏内部可滚时滚动来源栏，移动端不把整页拉到底部
  if (!aside || !el || aside.scrollHeight <= aside.clientHeight) return
  const ar = aside.getBoundingClientRect(), er = el.getBoundingClientRect()
  if (er.top < ar.top || er.bottom > ar.bottom) {
    aside.scrollTo({ top: el.offsetTop - aside.offsetTop - 24, behavior: 'smooth' })
  }
}

onMounted(() => {
  document.title = `${st.question || '快答'} · ${BRAND}`
  start().then(() => { if (st.question) document.title = `${st.question} · ${BRAND}` })
})
onBeforeUnmount(() => abort?.abort())
</script>

<template>
  <div class="wrap quick">
    <header class="qhead">
      <div class="label meta">
        <span>quick answer</span>
        <span v-if="lens" class="lens" :style="{ '--lc': lens.color }"><i />{{ lens.name }}</span>
        <span v-if="st.sources.length">知乎 {{ zhihuCount }} 条<template v-if="webCount"> · 网页 {{ webCount }} 条</template></span>
        <span v-if="elapsed && !st.cached">{{ elapsed.toFixed(1) }} 秒</span>
        <span v-if="st.cached && st.phase === 'done'">已存的回答</span>
        <button v-if="(!offline || archive) && st.qid && st.phase === 'done'" type="button" class="qshare mono" @click="share">{{ copied ? '已复制 ✓' : '分享链接' }}</button>
      </div>
      <h1>{{ st.question }}</h1>
    </header>

    <div class="cols">
      <article class="answer" :class="{ writing: st.phase === 'write' }">
        <div v-if="st.phase === 'search'" class="probe">
          <span class="radar" aria-hidden="true" /><span class="mono">正在知乎和全网检索…</span>
        </div>

        <QuickWidget v-for="w in widgetsAfter(0)" :key="w.id" :w="w" :sources="byId" @hover="hovered = $event" />
        <template v-for="(p, i) in paras" :key="i">
          <p :class="{ lead: i === 0 }">
            <template v-for="(s, j) in segs(p)" :key="j">
              <a v-if="s.t === 'cite'" class="cite mono" :class="{ on: hovered === s.id }" :href="byId[s.id].url" target="_blank" rel="noopener"
                 :title="byId[s.id].title" :aria-label="'来源 ' + s.id.slice(1) + ' ' + byId[s.id].title" @focus="hovered = s.id; scrollToSource(s.id)" @blur="hovered = null" @mouseenter="hovered = s.id; scrollToSource(s.id)" @mouseleave="hovered = null">{{ s.id.slice(1) }}</a>
              <b v-else-if="s.t === 'b'">{{ s.v }}</b>
              <template v-else>{{ s.v }}</template>
            </template>
          </p>
          <QuickWidget v-for="w in widgetsAfter(i + 1)" :key="w.id" :w="w" :sources="byId" @hover="hovered = $event" />
        </template>
        <QuickWidget v-for="w in tailWidgets" :key="w.id" :w="w" :sources="byId" @hover="hovered = $event" />

        <p v-if="st.phase === 'error'" class="err" role="alert">{{ st.error }}</p>

        <section v-if="(!offline || (archive && st.deep?.topic_id)) && st.phase === 'done' && st.deep?.suggest" class="deep" :class="{ has: st.deep.topic_id }" :style="{ '--lc': lens?.color ?? 'var(--camp-a)' }"
                 @click="st.deep.topic_id && goDeep()">
          <div v-if="st.deep.topic_id" class="cst"><MiniMap :topic-id="st.deep.topic_id" /></div>
          <div class="dtxt">
            <span class="label">deep research · 深研</span>
            <b>{{ st.deep.topic_id ? '这道题已经画好了星图' : `画成${DEEP_LABEL[st.deep.lens] ?? '星图'}` }}</b>
            <p>{{ st.deep.topic_id ? '直接去看每条回答站在哪、两边都认什么、真正吵的是什么。' : st.deep.reason + '。约一到两分钟。' }}</p>
            <p v-if="deepErr" class="err">{{ deepErr }}</p>
          </div>
          <button class="btn go" :disabled="deepBusy" @click.stop="goDeep">
            {{ deepBusy ? '正在起航' : (st.deep.topic_id ? '打开星图' : '展开星图深研') }}
            <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 13L13 3M6 3h7v7" /></svg>
          </button>
        </section>
        <p v-if="st.phase === 'done'" class="note mono">内容由 AI 整理，可能有误。点击来源编号可核对原文。</p>
        <ZhidaCompare v-if="!archive && st.phase === 'done' && st.qid" :qid="st.qid" />
        <button v-if="offline && !archive && st.phase === 'done'" class="btn" @click="go(demoPath)">离线星图示例 · {{ demo.question }} →</button>
        <QuickAsk v-if="!offline && st.phase === 'done' && st.qid" :qid="st.qid" :lens="st.route?.lens" :sources="byId" :hovered="hovered" @hover="hovered = $event" />
      </article>

      <aside ref="sourcesEl" class="sources" aria-label="来源">
        <div class="label">sources · 来源</div>
        <div v-if="!st.sources.length" class="skel-list"><i v-for="n in 5" :key="n" /></div>
        <a v-for="s in st.sources" :id="'src-' + s.id" :key="s.id" :href="s.url" target="_blank" rel="noopener" class="src"
           :class="{ on: hovered === s.id, cited: citedSet.has(s.id), web: s.kind === 'web' }"
           @mouseenter="hovered = s.id" @mouseleave="hovered = null">
          <span class="mono n">{{ s.id.slice(1) }}</span>
          <span class="body">
            <span class="mono who">{{ s.kind === 'zhihu' ? (s.author || '匿名') + ' · ' + s.votes + ' 赞' : s.site }}<template v-if="year(s.created_at)"> · {{ year(s.created_at) }}</template></span>
            <span class="t">{{ s.title }}</span>
            <span class="x">{{ s.text }}</span>
          </span>
        </a>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.quick { background: linear-gradient(90deg, transparent, rgba(var(--bg), .78) 6%, rgba(var(--bg), .78) 94%, transparent); padding-top: 40px; padding-bottom: 80px; }
.qhead { margin-bottom: 26px; }
.meta { display: flex; flex-wrap: wrap; gap: 14px; align-items: center; }
.qshare { all: unset; cursor: pointer; margin-left: auto; padding: 2px 9px; border-radius: 4px; border: 1px solid var(--line); color: var(--ink-2); font-size: 11px; transition: border-color .2s, color .2s; }
.qshare:hover { border-color: var(--ink-2); color: var(--ink); }
.lens { display: inline-flex; align-items: center; gap: 6px; color: var(--lc); }
.lens i { width: 6px; height: 6px; border-radius: 50%; background: var(--lc); box-shadow: 0 0 8px var(--lc); }
h1 { font-size: clamp(26px, 3.4vw, 38px); margin: 10px 0 0; font-weight: 420; }
.cols { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 40px; align-items: start; }
.answer { font-size: 16px; line-height: 1.85; min-height: 40vh; }
.answer p { margin: 0 0 14px; color: var(--ink-2); }
.answer p.lead { padding: 8px 14px; border-left: 2px solid var(--camp-a); background: linear-gradient(90deg, rgba(var(--camp-a-rgb), .07), transparent); color: var(--ink); font-size: 18px; }
.answer b { color: var(--ink); font-weight: 500; }
/* 生成中：最后一段末尾一颗闪烁的星作光标 */
.answer.writing > p:last-of-type::after { content: ''; display: inline-block; width: 7px; height: 7px; margin-left: 4px; border-radius: 50%;
  background: var(--ink); box-shadow: 0 0 10px 2px rgba(var(--fg), .55); animation: blink 1s steps(2) infinite; vertical-align: middle; }
@keyframes blink { 50% { opacity: .15; } }
.cite { display: inline-grid; place-items: center; min-width: 23px; height: 23px; padding: 0 4px; margin: 0 2px; border-radius: 9px;
  border: 1px solid var(--line); font-size: 12px; color: var(--camp-a); text-decoration: none; vertical-align: 2px; line-height: 1;
  transition: border-color .2s, color .2s, background .2s; }
.cite:hover, .cite.on { border-color: var(--camp-a); color: var(--ink); background: rgba(var(--camp-a-rgb), .12); }
.probe { display: flex; align-items: center; gap: 12px; color: var(--ink-3); padding: 12px 0 24px; }
.radar { position: relative; width: 18px; height: 18px; border-radius: 50%; border: 1px solid var(--ink-3); }
.radar::after { content: ''; position: absolute; inset: -1px; border-radius: 50%; border: 1px solid var(--camp-a); animation: ping 1.4s ease-out infinite; }
@keyframes ping { to { transform: scale(2.4); opacity: 0; } }
.err { color: var(--opp) !important; }
.deep { display: flex; gap: 20px; align-items: center; justify-content: space-between; margin: 30px 0 14px; padding: 20px 22px;
  border: 1px solid var(--line); border-left: 2px solid var(--lc); border-radius: 10px;
  background: radial-gradient(120% 140% at 0% 0%, color-mix(in srgb, var(--lc) 12%, transparent), transparent 60%); animation: deep-in .7s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes deep-in { from { opacity: 0; transform: translateY(12px); } }
.deep.has { cursor: pointer; transition: border-color .25s, transform .25s; }
.deep.has:hover { transform: translateY(-2px); }
.deep .cst { flex: none; width: 170px; height: 104px; margin: -8px 0 -8px -8px; border-radius: 8px;
  background: radial-gradient(closest-side, rgba(var(--hi), .05), transparent); }
.deep .dtxt { flex: 1; min-width: 0; }
.deep b { display: block; font-size: 18px; font-weight: 450; margin: 4px 0 2px; color: var(--ink); }
.deep p { margin: 0; font-size: 14px; }
.deep .btn { flex: none; }
.deep .btn svg { fill: none; stroke: currentColor; stroke-width: 1.6; }
.note { color: var(--ink-3); margin-top: 22px; font-size: 11.5px; }
/* 来源栏 */
.sources { position: sticky; top: calc(var(--top-h) + 20px); max-height: calc(100vh - var(--top-h) - 40px); overflow-y: auto; padding-right: 4px; }
.sources .label { margin-bottom: 10px; }
.src { display: flex; gap: 10px; padding: 10px 10px; margin: 0 -10px; border-radius: 8px; text-decoration: none; opacity: .62;
  transition: background .2s, opacity .2s; animation: src-in .5s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes src-in { from { opacity: 0; transform: translateX(8px); } }
.src.cited { opacity: 1; }
.src:hover, .src.on { box-shadow: inset 2px 0 var(--camp-a); background: rgba(var(--camp-a-rgb), .1); opacity: 1; }
.src.on { box-shadow: inset 2px 0 0 var(--camp-a); }
.src .n { flex: none; width: 20px; height: 20px; display: grid; place-items: center; border-radius: 10px; border: 1px solid var(--line); font-size: 10.5px; color: var(--ink-3); }
.src.web .n { border-style: dashed; }
.src .body { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.src .who { font-size: 11px; color: var(--ink-3); }
.src .t { font-size: 13.5px; color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.src .x { font-size: 12.5px; color: var(--ink-3); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; line-height: 1.55; }
.skel-list i { display: block; height: 54px; margin-bottom: 10px; border-radius: 8px;
  background: linear-gradient(90deg, rgba(var(--hi), .03), rgba(var(--hi), .08), rgba(var(--hi), .03)); background-size: 200% 100%; animation: shimmer 1.4s linear infinite; }
@keyframes shimmer { to { background-position: -200% 0; } }
@media (max-width: 900px) {
  .cols { grid-template-columns: minmax(0, 1fr); }
  .sources { position: static; max-height: none; overflow: visible; border-top: 1px solid var(--line); padding-top: 18px; }
  .deep { flex-direction: column; align-items: flex-start; }
}
</style>
