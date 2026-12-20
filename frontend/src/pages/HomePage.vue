<script setup lang="ts">
// 首页（规格 05）：星空主视觉 + 输入框 + 3D 刘看山，怎么做的，今日热榜，星光到站（精选）。
// 每个动作都有动画（05 §7）：进场逐层浮现；鼠标移动时文字按远近错开（视差）；往下滚时主视觉慢慢退远；
// 聚焦输入框时星被吸过来、刘看山举起望远镜；打字迸火花；起航时全屏跃迁再换页。
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref } from 'vue'
import type { TopicItem } from '../api'
import type { Mood } from '../lib/kanshan'
import { api, ApiError } from '../api'
import { BRAND, SUBLINE, TAGLINE } from '../brand'
import HeroPlanet from '../components/HeroPlanet.vue'
import HowSteps from '../components/HowSteps.vue'
import TopicCard from '../components/TopicCard.vue'
import Wordmark from '../components/Wordmark.vue'
import { skyFocus, skyPulse, skyWarp } from '../lib/sky'
import { page } from '../lib/scroll'
import { loadTopic } from '../lib/miniStars'
import { go, href, linkClick } from '../router'
import { archive, catalog, demo, demoPath, findArchived, offline } from '../lib/demo'
import MiniMap from '../components/MiniMap.vue'
import { LENS, lensOf } from '../lib/lens'

const KanshanBuddy = defineAsyncComponent(() => import('../components/KanshanBuddy.vue'))

// 主视觉里的几颗"恒星"（规格 05 §3.1）：四芒星带细长星芒，各有远近，随鼠标错位、慢慢闪。
// 亮色下用饱和的绿紫粉橙蓝（参考 GitHub Universe 的色块），深色下是发光的星
const SUNS = [
  { x: 62, y: 16, s: 34, c: 'var(--sun-a)', z: 1.0, d: 0 },
  { x: 88, y: 9, s: 18, c: 'var(--sun-b)', z: 0.5, d: 1.2 },
  { x: 54, y: 62, s: 14, c: 'var(--sun-c)', z: 0.7, d: 2.1 },
  { x: 93, y: 58, s: 26, c: 'var(--sun-d)', z: 0.85, d: 0.6 },
  { x: 7, y: 8, s: 12, c: 'var(--sun-e)', z: 0.4, d: 1.7 },
]
// 矮屏（如笔记本 150% 缩放，视口高不到 760px）：刘看山画布小一号，脚下的星球和环才进得了首屏。
// 3D 画布按自身尺寸渲染，不能用 CSS 缩放，所以在挂载前按屏高定好尺寸
const short = innerHeight < 760
// 与迷你星图共用同一份议题缓存，预览只呈现阵营的实际代表命题。
const sampleViews = ref<{ label: string; text: string }[]>([])
async function previewViews() {
  const t = await loadTopic(demo.id)
  if (!t) return
  sampleViews.value = t.camps.slice(0, 2).flatMap(c => {
    const claim = t.propositions.find(p => p.id === c.signature[0])
    return claim ? [{ label: c.label, text: claim.text }] : []
  })
}
const EXAMPLES = ['程序员35岁危机是真的吗', '年轻人应该买房还是租房', '考公务员和进大厂哪个更值得']
// 存档里优先用收录了的常用示例，不够再用最新的几道补齐；离线版直接用收录的前几道
const examples = computed(() => {
  if (!offline) return EXAMPLES
  if (!archive) return catalog[mode.value].slice(0, 3)
  const picked = EXAMPLES.map(e => findArchived(mode.value, e)).filter((e): e is string => !!e)
  return [...new Set([...picked, ...catalog[mode.value]])].slice(0, 3)
})

const q = ref('')
// 两档（规格 07 §0）：快答默认，10–20 秒出带图的回答；深研是现有星图，一到两分钟。选择记在本机浏览器
type Mode = 'quick' | 'deep'
const MODE_KEY = 'parallax.mode'
function readMode(): Mode { try { return localStorage.getItem(MODE_KEY) === 'deep' ? 'deep' : 'quick' } catch { return 'quick' } }
const mode = ref<Mode>(readMode())
function setMode(m: Mode) {
  err.value = ''
  mode.value = m
  try { localStorage.setItem(MODE_KEY, m) } catch { /* 只在本页有效 */ }
  if (m === 'deep' && !accepting.value) buddy.value?.say('今天的深研额度用完了，先用快答问问看？', 'point', 4200)
  input.value?.focus()
}
const maxLen = computed(() => (mode.value === 'quick' ? 100 : 60))
const busy = ref(false)
const err = ref('')
// 输入不合规时不出红字，输入框红框闪一下并左右抖（规格 05 §7）；真正的错误（限流、额度）由刘看山说出来
const shake = ref(false)
let shakeTimer = 0
function nudge() {
  // 先摘掉再加上，连点几次也能每次都重播
  shake.value = false
  clearTimeout(shakeTimer)
  setTimeout(() => { shake.value = true; shakeTimer = window.setTimeout(() => { shake.value = false }, 950) }, 16)
}
function complain(msg: string) {
  err.value = msg
  nudge()
  buddy.value?.say(msg, 'point', 4200)
}
const accepting = ref(true)
const hot = ref<{ date: string | null; items: TopicItem[] } | null>(null)
const curated = ref<TopicItem[]>([])
const hero = ref<HTMLElement>()
const form = ref<HTMLFormElement>()
const input = ref<HTMLInputElement>()
const buddy = ref<{ say: (t: string, m?: Mood, ms?: number) => void; mood: (m: Mood) => void; typing: () => void; balance: (v: number) => void }>()
// 彩蛋游戏"接星星"（规格 05 §5.1）：连戳刘看山 5 下打开，按需加载
const StarCatch = defineAsyncComponent(() => import('../components/StarCatch.vue'))
const gameOn = ref(false)
// 新手教程（规格 05 §5.2）：由用户主动打开
const KanshanTour = defineAsyncComponent(() => import('../components/KanshanTour.vue'))
const KAN = ['.hero .kc', '.hero .title']   // 手机上刘看山不显示，退到大标题
const TOUR = [
  { sel: KAN, top: true, mood: 'wave' as Mood, text: '嗨，我是刘看山，这趟星际巡航的领航员。第一次来？我花半分钟带你认认路。' },
  { sel: ['.hero .modes'], top: true, mood: 'point' as Mood, text: '先选回答方式。快答：十几秒出一段带图的回答；深研：一两分钟，把知乎上的整场讨论画成一张星图。' },
  { sel: ['.hero .ask'], top: true, mood: 'look' as Mood, text: '在这儿输入问题，回车就出发。点答案里的来源编号，就能核对原文。' },
  { sel: ['.hero .examples'], top: true, mood: 'point' as Mood, text: '点示例问题试一试，或者点下方的「体验星图」，直接看已完成的分析。' },
  { sel: ['.how'], mood: 'scan' as Mood, text: '星图是这样画的：每个回答是一颗星，看法相近的聚成星球；双方都认的是光桥，真正吵的是断层。' },
  { sel: ['.list .list-head'], mood: 'lookaround' as Mood, text: archive ? '这是比赛期间画好的全部星图，点开就能看。' : '这是今日热榜：每天挑知乎上的热门题提前画好，点开就能看，不用等。' },
  { sel: ['.list .lens'], mood: 'point' as Mood, text: '卡片上这个彩色小标签是分类。我先判断问题是哪一类，再换画法：争鸣画成两颗对立的星球，口碑是绕着作品转的卫星，攻略是一条航线，推荐是一片候选星团。' },
  { sel: KAN, top: true, mood: 'cheer' as Mood, text: '认路就到这儿！可以把我拎起来满页拖，连戳我 5 下还有彩蛋。想再看一遍，点下面的「新手教程」。' },
]
const touring = ref(false)
function startTour() {
  if (gameOn.value) return
  input.value?.blur()
  buddy.value?.say('', 'idle', 0)   // 教程期间不出普通气泡，话写在教程卡片上
  touring.value = true
}
function endTour() {
  touring.value = false
  buddy.value?.mood('idle')
}
const launching = ref(false)
let greetedFocus = false
let measure: CanvasRenderingContext2D | null = null

function onPointer(e: PointerEvent) {
  const el = hero.value
  if (!el) return
  el.style.setProperty('--px', (e.clientX / innerWidth - 0.5).toFixed(3))
  el.style.setProperty('--py', (e.clientY / innerHeight - 0.5).toFixed(3))
}
let lastScroll = { y: scrollY, t: performance.now() }
let scrollFrame = 0, lastSc = ''
// 滚动回调按帧合并（规格 05 §8）
function onScroll() { if (!scrollFrame) scrollFrame = requestAnimationFrame(applyScroll) }
function applyScroll() {
  scrollFrame = 0
  const y = page.y   // 用缓存的滚动位置：写完 --sc 再读 scrollY 会强制回流
  const sc = Math.min(1, y / 700).toFixed(3)
  if (sc !== lastSc) { lastSc = sc; hero.value?.style.setProperty('--sc', sc) }
  // 滚得快时刘看山张开双臂保持平衡（速度单位 px/ms，约 3 px/ms 算很快）
  const now = performance.now()
  const v = (y - lastScroll.y) / Math.max(8, now - lastScroll.t)
  lastScroll = { y, t: now }
  if (y < 900) buddy.value?.balance(Math.max(-1, Math.min(1, v / 3)))
}
function onFocus() {
  skyFocus(form.value ?? null)
  buddy.value?.mood('look')
  if (!greetedFocus) { greetedFocus = true; buddy.value?.say('在找哪片星空？我举着望远镜等你。', 'look', 3600) }
}
function onBlur() {
  skyFocus(null)
  if (!launching.value) buddy.value?.mood('idle')
}
/** 打字时在光标处迸几颗火花 */
function onType() {
  buddy.value?.typing()
  const el = input.value
  if (!el) return
  measure ??= document.createElement('canvas').getContext('2d')
  if (!measure) return
  const cs = getComputedStyle(el)
  measure.font = `${cs.fontSize} ${cs.fontFamily}`
  const r = el.getBoundingClientRect()
  const w = measure.measureText(el.value.slice(0, el.selectionStart ?? el.value.length)).width
  skyPulse(r.left + parseFloat(cs.paddingLeft) + Math.min(w, r.width - 30), r.top + r.height / 2, 3)
}

const today = new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10)
// 热榜分页与紧凑视图：卡片每页 6 张，紧凑列表每页 12 行；视图选择记在本机浏览器
type HotView = 'cards' | 'compact'
const VIEW_KEY = 'parallax.hotView'
function readView(): HotView { try { return localStorage.getItem(VIEW_KEY) === 'compact' ? 'compact' : 'cards' } catch { return 'cards' } }
const hotView = ref<HotView>(readView())
const hotPage = ref(0)
const perPage = computed(() => (hotView.value === 'compact' ? 12 : 6))
const hotPages = computed(() => Math.max(1, Math.ceil((hot.value?.items.length ?? 0) / perPage.value)))
// 页数多时（存档 80 页）只露首尾和当前页附近，中间用省略号
const pageList = computed<(number | null)[]>(() => {
  const n = hotPages.value, c = hotPage.value
  if (n <= 9) return Array.from({ length: n }, (_, i) => i)
  const keep = new Set([0, n - 1, c - 2, c - 1, c, c + 1, c + 2].filter(i => i >= 0 && i < n))
  const out: (number | null)[] = []
  let prev = -1
  for (const i of [...keep].sort((a, b) => a - b)) { if (i - prev > 1) out.push(null); out.push(i); prev = i }
  return out
})
const hotShown = computed(() => hot.value?.items.slice(hotPage.value * perPage.value, (hotPage.value + 1) * perPage.value) ?? [])
const hotSection = ref<HTMLElement>()
function setView(v: HotView) {
  // 切换视图时让原来页首那条议题仍落在当前页
  const first = hotPage.value * perPage.value
  hotView.value = v
  hotPage.value = Math.floor(first / perPage.value)
  try { localStorage.setItem(VIEW_KEY, v) } catch { /* 存不了就只在本页有效 */ }
}
function turn(p: number) {
  hotPage.value = Math.min(hotPages.value - 1, Math.max(0, p))
  if ((hotSection.value?.getBoundingClientRect().top ?? 0) < 0) hotSection.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
const appliedOf = (it: TopicItem) => LENS[it.route?.applied ?? 'debate'] ?? LENS.debate
const pendingOf = (it: TopicItem) => !!lensOf(it.route) && it.route!.lens !== (it.route!.applied ?? 'debate')
/** 紧凑行右侧那个数：争鸣是争议度，口碑是好评率，攻略是主航道站数 */
function rowMetric(it: TopicItem): string {
  const s = it.summary
  if (!s) return ''
  const a = it.route?.applied ?? 'debate'
  if (a === 'review') return s.temperature == null ? '好评 —' : `好评 ${Math.round(s.temperature * 100)}%`
  if (a === 'guide') return `航道 ${s.route_len ?? 0} 站`
  if (a === 'pick') return `带货 ${Math.round((s.ad_share ?? 0) * 100)}%`
  return `争议 ${Math.round(s.controversy * 100)}%`
}
function openRow(e: MouseEvent, id: string) {
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
  e.preventDefault()
  go(`/t/${id}`)
}
const hotDateNote = computed(() => (hot.value?.date && hot.value.date !== today ? `${hot.value.date} 的热榜` : ''))

onMounted(async () => {
  addEventListener('pointermove', onPointer, { passive: true })
  addEventListener('scroll', onScroll, { passive: true })
  document.title = `${BRAND} · 把知乎上的争论画成星图`
  api.status().then(s => { accepting.value = s.accepting }).catch(() => {})
  api.hot().then(h => { hot.value = h }).catch(() => { hot.value = { date: null, items: [] } })
  api.curated().then(c => { curated.value = c.items }).catch(() => {})
})
onBeforeUnmount(() => {
  removeEventListener('pointermove', onPointer)
  removeEventListener('scroll', onScroll)
  cancelAnimationFrame(scrollFrame)
  skyFocus(null)
})

async function submit(question = q.value) {
  let text = question.trim()
  err.value = ''
  if (offline) {
    const found = findArchived(mode.value, text)
    if (!found) {
      complain(archive ? '存档里没有这道题。比赛已结束，不能分析新问题；可以从下面的存档列表里挑，或切换回答方式。'
        : '离线版未收录这个问题，请选择下方示例或切换回答方式。')
      return
    }
    text = found
  }
  if (text.length < 2 || text.length > maxLen.value) { err.value = `问题写 2 到 ${maxLen.value} 个字。`; nudge(); input.value?.focus(); return }
  if (mode.value === 'quick') {
    buddy.value?.say('我去知乎翻翻，马上回来。', 'cheer', 1600)
    go(`/q?q=${encodeURIComponent(text)}`)
    return
  }
  busy.value = true
  launching.value = true
  skyWarp()
  buddy.value?.say('系好安全带，起航！', 'cheer', 2000)
  try {
    // 跃迁至少演 0.7 秒再换页；新页面接着在同一片星空里减速
    const [r] = await Promise.all([api.submit(text), new Promise(res => setTimeout(res, 700))])
    go(`/t/${r.topic_id}`)
  } catch (e) {
    complain(e instanceof ApiError ? e.message : '提交失败，请稍后再试。')
    launching.value = false
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section ref="hero" class="hero" :class="{ launching }">
    <div class="inner">
      <div class="copy">
        <h1 class="title" :aria-label="BRAND"><Wordmark /></h1>
        <p class="tag rise d2">{{ TAGLINE }}</p>
        <p class="sub rise d3">{{ SUBLINE }}</p>
        <div class="modes mono rise d4" role="radiogroup" aria-label="回答方式">
          <button type="button" role="radio" :aria-checked="mode === 'quick'" :class="{ on: mode === 'quick' }" @click="setMode('quick')">
            快答<small>约 15 秒 · 图文解答</small></button>
          <button type="button" role="radio" :aria-checked="mode === 'deep'" :class="{ on: mode === 'deep' }" @click="setMode('deep')">
            深研<small>1–2 分钟 · 生成星图</small></button>
        </div>
        <form ref="form" class="ask rise d4" :class="{ bad: shake }" @submit.prevent="submit()">
          <div class="field">
            <svg class="scope" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="5" /><path d="M11 11l3.5 3.5" /></svg>
            <input ref="input" v-model="q" :aria-invalid="!!err" aria-describedby="ask-err" :disabled="(mode === 'deep' && !accepting) || busy" :maxlength="maxLen" :placeholder="mode === 'quick' ? '问个问题，查看图解和出处' : '输入想深入了解的问题'"
                   aria-label="输入一个知乎上的问题" @focus="onFocus" @blur="onBlur" @input="onType(); err = ''" />
            <span class="scan" aria-hidden="true" />
          </div>
          <button class="btn go" :disabled="(mode === 'deep' && !accepting) || busy">
            <span>{{ busy ? '正在起航' : mode === 'quick' ? '提问' : '起航' }}</span>
            <svg class="ship" width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 13L13 3M6 3h7v7" /></svg>
          </button>
        </form>

        <p id="ask-err" class="ask-error" role="alert">{{ mode === 'deep' && !accepting ? '今天的深研额度用完了，可以先用快答。' : err }}</p>
        <div class="examples rise d5">
          <span class="label">{{ archive ? '存档示例' : offline ? '离线示例' : '试试' }}</span>
          <button v-for="e in examples" :key="e" class="chip" :disabled="busy" @click="submit(e)">{{ e }}</button>
        </div>
        <div class="shortcuts rise d5">
          <a v-if="!offline || catalog.deep.length" class="preview" :href="href(demoPath)" @click="linkClick($event, demoPath)" @mouseenter="previewViews" @focus="previewViews">
            <span class="sample"><MiniMap :topic-id="demo.id" /></span>
            <span>体验星图 <span class="demo-title">{{ demo.question }}</span> →</span>
            <span v-if="sampleViews.length" class="peek">
              <span v-for="v in sampleViews" :key="v.label"><b>{{ v.label }}</b>{{ v.text }}</span>
            </span>
          </a>
          <button type="button" class="tour-again mono" @click="startTour">
            <svg width="12" height="12" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.2" /><path d="M6.2 6.2a1.9 1.9 0 1 1 2.6 1.8c-.5.2-.8.6-.8 1.1v.4M8 11.6v.1" /></svg>新手教程
          </button>
        </div>
      </div>
      <div class="buddy rise d3" :class="{ short }">
        <!-- 星球挂在刘看山脚下：和他一起入场、随滚动移动，永远接住他的脚 -->
        <HeroPlanet />
        <KanshanBuddy ref="buddy" playful platforms=".hero .title .ch, .hero .tag, .hero .sub, .hero .modes, .hero .ask, .hero .examples .chip" :style="gameOn ? { visibility: 'hidden' } : undefined" :width="short ? 210 : 260" :height="short ? 258 : 320" greet="嗨，我是刘看山。给我一个问题，我把知乎上的回答画成星图。" @game="gameOn = true" />
        <StarCatch v-if="gameOn" @close="gameOn = false" />
      </div>
    </div>
    <div class="suns" aria-hidden="true">
      <svg v-for="(u, i) in SUNS" :key="i" class="sun" viewBox="-50 -50 100 100"
           :style="{ left: u.x + '%', top: u.y + '%', width: u.s * 3 + 'px', '--c': u.c, '--z': u.z, '--d': u.d + 's' }">
        <defs><radialGradient :id="'sun-g' + i"><stop offset="0" stop-color="currentColor" stop-opacity=".5" /><stop offset="1" stop-color="currentColor" stop-opacity="0" /></radialGradient></defs>
        <circle class="glow" r="30" :fill="`url(#sun-g${i})`" />
        <path class="spike" d="M0 -50 L1.2 -1.2 L50 0 L1.2 1.2 L0 50 L-1.2 1.2 L-50 0 L-1.2 -1.2 Z" />
        <path class="core" d="M0 -16 C2 -3 3 -2 16 0 C3 2 2 3 0 16 C-2 3 -3 2 -16 0 C-3 -2 -2 -3 0 -16 Z" />
      </svg>
    </div>
    <div class="cue" aria-hidden="true"><span class="label">scroll</span><i /></div>
  </section>

  <!-- 教程挂到 body：主视觉有 transform，fixed 定位会跟着它跑；手机上 .buddy 整块隐藏 -->
  <Teleport to="body"><KanshanTour v-if="touring" :steps="TOUR" @mood="m => buddy?.mood(m)" @close="endTour" /></Teleport>

  <HowSteps />

  <div class="wrap">
    <section v-if="hot === null || hot.items.length" ref="hotSection" class="list">
      <div class="list-head">
        <h2 v-if="archive" v-reveal class="section-title" data-label="archive">全部存档 <small>比赛期间画好的 {{ hot?.items.length ?? '' }} 张星图，新的在前。比赛已结束，这里只能看，不能分析新问题</small></h2>
        <h2 v-else v-reveal class="section-title" data-label="hot-today">今日热榜 <small>{{ hotDateNote || '每天从知乎热榜挑题，按分类提前画好：争论画成两颗星球，口碑画成绕着作品的卫星，攻略画成一条航线，推荐画成一片候选星团' }}</small></h2>
        <div v-if="hot && hot.items.length > 6" class="views mono" role="group" aria-label="热榜视图">
          <button :class="{ on: hotView === 'cards' }" :aria-pressed="hotView === 'cards'" @click="setView('cards')">卡片</button>
          <button :class="{ on: hotView === 'compact' }" :aria-pressed="hotView === 'compact'" @click="setView('compact')">紧凑</button>
        </div>
      </div>
      <div v-if="hot && hotView === 'cards'" class="grid">
        <TopicCard v-for="(it, i) in hotShown" :key="it.topic_id" v-reveal="(i % 3) * 90" :item="it" />
      </div>
      <ol v-else-if="hot" class="rows">
        <li v-for="(it, i) in hotShown" :key="it.topic_id">
          <a :href="`/t/${it.topic_id}`" @click="openRow($event, it.topic_id)">
            <span class="mono n">{{ String(hotPage * perPage + i + 1).padStart(2, '0') }}</span>
            <span class="mono lens" :style="{ '--lc': appliedOf(it).color }" :title="pendingOf(it) ? `分类是${lensOf(it.route)!.name}，当前按正反两方星图呈现` : '分类'"><i />{{ appliedOf(it).name }}</span>
            <span class="rq">{{ it.question }}</span>
            <span class="mono dim rm">{{ rowMetric(it) }}</span>
            <span class="mono dim rd">{{ it.summary ? it.summary.answer_count + ' 答' : '' }}</span>
          </a>
        </li>
      </ol>
      <nav v-if="hot && hotPages > 1" class="pager mono" aria-label="热榜翻页">
        <button :disabled="hotPage === 0" @click="turn(hotPage - 1)">← 上一页</button>
        <template v-for="(p, k) in pageList" :key="k">
          <span v-if="p === null" class="gap">…</span>
          <button v-else class="pg" :class="{ on: hotPage === p }" :aria-current="hotPage === p ? 'page' : undefined" @click="turn(p)">{{ p + 1 }}</button>
        </template>
        <button :disabled="hotPage >= hotPages - 1" @click="turn(hotPage + 1)">下一页 →</button>
        <span class="dim">共 {{ hot.items.length }} 题</span>
      </nav>
      <div v-if="!hot" class="grid"><div v-for="i in 6" :key="i" class="skel" /></div>   <!-- 只在热榜还没加载时占位（曾误写成 v-else，挂到了翻页的 v-if 上） -->
    </section>

    <section v-if="curated.length" class="list">
      <h2 v-reveal class="section-title" data-label="starlight-arrives">星光到站 <small>几年前发出的判断，今天才抵达：应验了吗</small></h2>
      <div class="grid">
        <TopicCard v-for="(it, i) in curated" :key="it.topic_id" v-reveal="(i % 3) * 90" :item="it" />
      </div>
    </section>
  </div>
</template>

<style scoped>
.hero { --px: 0; --py: 0; --sc: 0; position: relative; min-height: min(calc(100svh - 57px), 820px); }   /* 不裁切：星球要沉到下一栏后面（横向溢出由 html 的 overflow-x: clip 兜住） */
/* 往下滚：主视觉慢慢退远、变淡 */
.inner { transform: translateY(calc(var(--sc) * 120px)) scale(calc(1 - var(--sc) * .06)); opacity: calc(1 - var(--sc) * .9); transform-origin: 30% 60%;
  will-change: transform, opacity; }   /* 单独一层：滚动时只合成、不重绘里面的星球和文字 */
.inner { position: relative; z-index: 1; max-width: 1200px; margin: 0 auto;
  /* --pb 是下内边距；HeroPlanet 按它定位，保证刘看山正好踩在星球顶上 */
  --pb: 56px;
  padding: clamp(48px, 12vh, 132px) 24px var(--pb);
  display: grid; grid-template-columns: 1fr auto; align-items: end; gap: 24px; }
/* 大字是自绘 SVG（components/Wordmark.vue），视差在它的各层里 */
.title { margin: 14px 0 26px; line-height: 1; }
.tag { transform: translate(calc(var(--px) * -16px), calc(var(--py) * -10px)); }
.rise { animation: rise .9s cubic-bezier(.16, 1, .3, 1) both; transition: transform .5s cubic-bezier(.2, .7, .2, 1); }
.d1 { animation-delay: .05s; } .d2 { animation-delay: .55s; } .d3 { animation-delay: .7s; } .d4 { animation-delay: .85s; } .d5 { animation-delay: 1s; }
@keyframes rise { from { opacity: 0; translate: 0 18px; } }   /* 不用模糊滤镜：入场时多块同时模糊会掉帧 */
.tag { font-size: clamp(18px, 2vw, 24px); font-weight: 420; margin: 0 0 8px; }
.sub { color: var(--ink-2); margin: 0 0 30px; max-width: 34em; }
.ask { display: flex; gap: 10px; max-width: 580px; }
/* 恒星 */
.suns { position: absolute; inset: 0; pointer-events: none; z-index: 0; }   /* 颜色与光晕在 style.css 的 --sun-* 变量里，随主题换 */
.sun { position: absolute; translate: -50% -50%; aspect-ratio: 1; overflow: visible;
  transform: translate(calc(var(--px) * -60px * var(--z)), calc(var(--py) * -40px * var(--z) + var(--sc) * 160px * var(--z)));
  transition: transform .6s cubic-bezier(.2, .7, .2, 1); opacity: 0; animation: sun-in 1.4s calc(.6s + var(--d) * .3) cubic-bezier(.16, 1, .3, 1) forwards; }
.sun path { fill: var(--c); transform-origin: 0 0; }
.sun .spike { opacity: var(--sun-spike); animation: spike 5s var(--d) ease-in-out infinite; }
/* 光晕用静态径向渐变，不用 drop-shadow：带滤镜的元素循环动画会每帧重绘（规格 05 §8） */
.sun { color: var(--c); will-change: transform; }
.sun .glow { opacity: var(--sun-glow); }
.sun .core { animation: core 5s var(--d) ease-in-out infinite; }
@keyframes sun-in { from { opacity: 0; scale: .2; rotate: -40deg; } to { opacity: 1; scale: 1; rotate: 0deg; } }
@keyframes spike { 0%, 100% { transform: scale(1) rotate(0deg); } 50% { transform: scale(.72) rotate(12deg); } }
@keyframes core { 0%, 100% { transform: scale(1); } 50% { transform: scale(1.18); } }
@media (prefers-reduced-motion: reduce) { .sun, .sun path { animation: none; opacity: 1; } }
@media (max-width: 640px) { .sun:nth-child(n+4) { display: none; } }
/* 快答 / 深研切换：两枚并排的小标签，选中的亮起，副标题说明用时 */
.modes { display: inline-flex; gap: 2px; margin-bottom: 10px; padding: 3px; border: 1px solid var(--line); border-radius: 7px; background: rgba(var(--bg), .5); }
.modes button { all: unset; cursor: pointer; padding: 5px 12px; border-radius: 5px; font-size: 12.5px; color: var(--ink-3); transition: background .2s, color .2s; }
.modes button small { margin-left: 8px; font-size: 11px; opacity: .94; }
.modes button.on { background: rgba(var(--fg), .1); color: var(--ink); }
.modes button:focus-visible { outline: 2px solid var(--sup); outline-offset: 1px; }
.tag, .sub { text-wrap: balance; }
.ask-error { margin: 0; color: var(--opp-text); font-size: 14px; }
.ask-error:not(:empty) { margin-top: 8px; }
.shortcuts, .preview { display: flex; align-items: center; gap: 10px; }
.shortcuts { margin-top: 10px; flex-wrap: wrap; gap: 8px 24px; }
.shortcuts .tour-again { margin: 0; min-height: 40px; }
.peek { pointer-events: none; display: none; position: absolute; left: 0; bottom: 100%; width: max-content; max-width: 90vw; padding: 12px 16px; background: var(--card); border: 1px solid var(--line); border-radius: 6px; color: var(--ink); box-shadow: 0 6px 20px #0006; }
.peek b { color: var(--camp-a); margin-right: 12px; }
.peek span:nth-child(2) b { color: var(--camp-b); }
@media (hover: hover) { .preview:hover .peek { display: grid; gap: 6px; } }
.preview:focus-visible .peek { display: grid; gap: 6px; }
.preview { position: relative; color: var(--camp-a); font-size: 14px; text-decoration: none; min-height: 44px; }
.preview:hover, .preview:focus-visible { color: var(--ink); }
.sample { width: 74px; height: 42px; transition: transform .25s; }
.preview:is(:hover,:focus-visible) .sample { transform: scale(1.18); }
.demo-title { color: var(--ink-2); margin-left: 6px; }
@media (max-width: 640px) {
  .hero .inner { padding-top: 40px; }
  .modes { display: grid; grid-template-columns: 1fr 1fr; }
  .modes button { padding: 6px 2px; text-align: center; font-size: 14px; }
  .modes button small { display: block; margin: 2px 0 0; }
  .examples .chip { min-height: 36px; }
  .shortcuts { gap: 0 12px; }
  .sample { width: 54px; }
  .preview { font-size: 13px; gap: 4px; }
}
.field { position: relative; flex: 1; min-width: 0; display: flex; }
.ask input {
  flex: 1; min-width: 0; font: 16px var(--sans); padding: 12px 14px 12px 40px; border: 1px solid var(--line); border-radius: 4px;
  background: rgba(var(--bg), .82); color: var(--ink);
  transition: border-color .3s, box-shadow .4s, background .3s;
}
.ask input:focus { outline: none; border-color: rgba(var(--fg), .45); background: rgba(var(--bg), .85);
  box-shadow: 0 0 0 4px rgba(var(--fg), .05), 0 0 32px rgba(var(--camp-a-rgb), .12); }
.scope { position: absolute; left: 14px; top: 50%; translate: 0 -50%; fill: none; stroke: var(--ink-3); stroke-width: 1.3; transition: stroke .3s, transform .5s; pointer-events: none; }
.field:focus-within .scope { stroke: var(--ink); transform: rotate(-20deg) scale(1.08); }
/* 聚焦时底边有一道扫描光来回走 */
.scan { position: absolute; left: 1px; right: 1px; bottom: 0; height: 1px; overflow: hidden; pointer-events: none; opacity: 0; transition: opacity .3s; }
.scan::after { content: ""; position: absolute; top: 0; width: 30%; height: 1px; background: linear-gradient(90deg, transparent, var(--camp-a), transparent);
  animation: scan 2.2s ease-in-out infinite; }
.field:focus-within .scan { opacity: 1; }
@keyframes scan { from { left: -30%; } to { left: 100%; } }
.go { position: relative; overflow: hidden; }
.go .ship { fill: none; stroke: currentColor; stroke-width: 1.6; transition: transform .35s cubic-bezier(.2, .7, .2, 1); }
.go:hover:not(:disabled) .ship { transform: translate(3px, -3px); }
.go::after { content: ""; position: absolute; inset: 0; background: linear-gradient(100deg, transparent 30%, rgba(255, 255, 255, .55) 50%, transparent 70%);
  transform: translateX(-120%); transition: transform .6s; }
.go:hover:not(:disabled)::after { transform: translateX(120%); }
.launching .go .ship { animation: launch .7s cubic-bezier(.5, 0, .9, .4) forwards; }
.launching .go { opacity: 1; }
@keyframes launch { 40% { transform: translate(-2px, 2px); } to { transform: translate(60px, -60px) scale(.4); opacity: 0; } }
.launching .copy > :not(.ask) { transition: opacity .5s, filter .5s; opacity: .25; filter: blur(2px); }
.examples .chip { transition: border-color .2s, color .2s, box-shadow .3s, transform .2s; }
.examples .chip:hover:not(:disabled) { box-shadow: 0 0 18px rgba(var(--fg), .12); transform: translateY(-1px); }
.cue { position: absolute; left: 50%; bottom: 18px; translate: -50% 0; display: flex; flex-direction: column; align-items: center; gap: 6px;
  opacity: calc(.8 - var(--sc) * 4); animation: rise 1s 1.6s both; }
.cue i { width: 1px; height: 34px; background: linear-gradient(var(--ink-3), transparent); position: relative; overflow: hidden; }
.cue i::after { content: ""; position: absolute; left: -1px; width: 3px; height: 8px; border-radius: 2px; background: var(--ink); animation: drip 1.8s ease-in-out infinite; }
@keyframes drip { from { top: -8px; } to { top: 34px; } }
/* 矮屏时示例问题那一行就在主视觉底部中间，"scroll" 提示会压在上面，干脆不显示 */
@media (max-height: 760px) { .cue { display: none; } }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
/* 输入不合规：红框闪两下、左右抖一下 */
.ask.bad .field { animation: ask-shake .42s cubic-bezier(.36, .07, .19, .97); }
.ask.bad input { animation: ask-flash .9s ease-out; }
@keyframes ask-shake { 15%, 55% { transform: translateX(-7px); } 35%, 75% { transform: translateX(6px); } 90% { transform: translateX(-2px); } }
@keyframes ask-flash { 0%, 40% { border-color: var(--opp); box-shadow: 0 0 0 3px rgba(var(--opp-rgb), .18); }
  20%, 60% { border-color: rgba(var(--opp-rgb), .45); box-shadow: 0 0 0 1px rgba(var(--opp-rgb), .1); } 100% { box-shadow: 0 0 0 0 transparent; } }
.examples { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 18px; font-size: 13px; }
.examples .label { margin-right: 4px; }
.tour-again { all: unset; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; margin-top: 14px; font-size: 12px; color: var(--ink-3); transition: color .2s; }
.tour-again:hover { color: var(--ink); }
.tour-again:focus-visible { outline: 1px solid var(--ink-2); outline-offset: 3px; }
.tour-again svg { fill: none; stroke: currentColor; stroke-width: 1.3; }
.buddy { align-self: start; position: relative; margin-top: clamp(24px, 7vh, 96px); }   /* 站在标题旁边的高度，脚下留给星球和环 */
.buddy.short { margin-top: 8px; --feet: 44px; }


.list { margin-top: 88px; }
.list:last-child { margin-bottom: 100px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); margin-top: 22px;
  border-top: 1px solid var(--line); border-left: 1px solid var(--line); }
.list-head { display: flex; align-items: end; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.views { display: inline-flex; border: 1px solid var(--line); border-radius: 4px; overflow: hidden; flex: none; }
.views button, .pager button { all: unset; cursor: pointer; font-size: 12px; padding: 6px 12px; color: var(--ink-3); transition: color .2s, background .2s; }
.views button + button { border-left: 1px solid var(--line); }
.views button:hover, .pager button:hover:not(:disabled) { color: var(--ink); }
.views button.on { color: var(--ink); background: rgba(var(--fg), .08); }
.views button:focus-visible, .pager button:focus-visible { outline: 1px solid var(--ink-2); }
.rows { list-style: none; margin: 22px 0 0; padding: 0; border-top: 1px solid var(--line); }
.rows a { display: grid; grid-template-columns: 2.4em 4.6em 1fr auto 4.2em; gap: 14px; align-items: center; padding: 11px 14px; text-decoration: none; color: var(--ink);
  border-bottom: 1px solid var(--line); background: rgba(var(--bg), .5); transition: background .2s; }
.rows a:hover { background: rgba(var(--fg), .05); }
.rows a:hover .rq { color: #fff; }
.rows .n { color: var(--ink-3); font-size: 12px; }
.rows .lens { display: inline-flex; align-items: center; gap: 6px; font-size: 11px; color: var(--lc); white-space: nowrap; }
.rows .lens i { width: 5px; height: 5px; border-radius: 50%; background: var(--lc); box-shadow: 0 0 6px var(--lc); }
.rows .rq { font-size: 15px; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; transition: color .2s; }
.rows .rm, .rows .rd { font-size: 12px; white-space: nowrap; text-align: right; color: var(--ink-3); }
.pager { display: flex; align-items: center; justify-content: center; gap: 4px; margin-top: 18px; flex-wrap: wrap; }
.pager button:disabled { opacity: .35; cursor: default; }
.pager .pg { min-width: 1.2em; text-align: center; padding: 6px 9px; border-radius: 3px; }
.pager .pg.on { color: var(--ink); background: rgba(var(--fg), .08); }
.pager .gap { color: var(--ink-3); font-size: 12px; padding: 0 2px; }
.pager .dim { margin-left: 10px; font-size: 12px; color: var(--ink-3); }
.skel { height: 170px; border-right: 1px solid var(--line); border-bottom: 1px solid var(--line); animation: shimmer 1.4s ease-in-out infinite; }
@keyframes shimmer { 50% { opacity: .4; } }
@media (max-width: 760px) {
  .inner { grid-template-columns: minmax(0, 1fr); --pb: 48px; }   /* 手机不显示刘看山，星球只在右下露一角 */
  .buddy { display: none; }
  .title { white-space: normal; }
  .ask { gap: 0; padding: 4px; border: 1px solid var(--line); border-radius: 9px; background: rgba(var(--bg), .82);
    transition: border-color .3s, box-shadow .4s; }
  .ask:focus-within { border-color: rgba(var(--fg), .45); box-shadow: 0 0 0 4px rgba(var(--fg), .05), 0 0 32px rgba(var(--camp-a-rgb), .12); }
  .ask input, .ask input:focus { padding: 0 8px 0 32px; background: transparent; border: 0; box-shadow: none; }
  .ask input::placeholder { font-size: 14px; color: var(--ink-3); }
  .scope { left: 8px; }
  .scan { bottom: -4px; }
  .ask .go { flex: none; justify-content: center; min-height: 44px; padding: 0 13px; gap: 5px; border-radius: 6px; white-space: nowrap; }
  .ask.bad { border-color: var(--opp); box-shadow: 0 0 0 3px rgba(var(--opp-rgb), .18); }
  .ask.bad input { animation: none; }
  .rows a { grid-template-columns: 4.2em 1fr auto; gap: 10px; padding: 11px 12px; }
  .rows .n, .rows .rd { display: none; }
}
@media (max-width: 360px) {
  .scope { display: none; }
  .ask input, .ask input:focus { padding-left: 8px; }
  .ask .go { padding: 0 10px; }
}
</style>
