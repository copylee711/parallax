<script setup lang="ts">
// 结果页的星图（规格 05 §4）：先放一段演示，再进入探索。整屏铺满，页面本身不滚动。
// 演示：一页讲一件事，页内分拍。左栏只放这一页的大字，翻页时才变；每一拍的细节放进星图里，
// 跟着 HUD 准星出现在镜头推近的那个东西旁边（镜头先到，卡片后到），眼睛始终只追一处。
// 探索：滚轮朝鼠标所指处缩放，拖动旋转；靠近一颗行星自动弹出行星卡，再近到一颗星自动弹出星卡，不用悬停；
// 点星飞过去，再点一下打开原文。原来星图下方的详情收进可收起的侧栏（ExploreSidebar）。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Answer, Topic } from '../api'
import type { Hover, Stage, StarScene } from '../lib/starScene'
import ExploreSidebar from './ExploreSidebar.vue'
import KanshanBuddy from './KanshanBuddy.vue'
import OneLiner from './OneLiner.vue'
import TypeText from './TypeText.vue'
import { deckSlides, KIND_LABEL, lensMetrics, lensPlugin, type Slide } from '../lenses'
import { reviewData } from '../lenses/review'
import { guideData, ROLE_COLOR, ROLE_NAME } from '../lenses/guide'
import { optionColor, pickData, PICK_ROLE } from '../lenses/pick'
import { CAMP_COLORS, KIND_NAME, campBasis, campIndex, campVotes as sharedCampVotes, pct as sharedPct, propOf, year as sharedYear } from '../lenses/shared'
import { query } from '../router'
import { splitVerdict } from '../lib/verdict'

const props = defineProps<{ topic: Topic; arrive?: boolean; reading?: boolean }>()
const emit = defineEmits<{ answer: [id: string]; prop: [id: string]; read: [] }>()

const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const narrow = () => innerWidth <= 760

const canvas = ref<HTMLCanvasElement>()
const buddy = ref<InstanceType<typeof KanshanBuddy>>()
let scene: StarScene | null = null
const hover = ref<Hover | null>(null)
const labels = ref<{ x: number; y: number; text: string; sub: string; color: string }[]>([])
const ticks = ref<{ x: number; y: number; year: number }[]>([])
const reticle = ref<{ x: number; y: number; r: number; kind: string; i: number } | null>(null)
const mode = ref<'deck' | 'explore'>('deck')
const idx = ref(0)
const beat = ref(0)
const playing = ref(!reduced && !query().has('manual'))
const chapters: Record<string, string> = {
  verdict: '核心结论', answer: '核心回答', planets: '观点阵营', 'common-ground': '共识光桥',
  'fault-line': '分歧断层', 'light-years': '观点变迁', temperature: '口碑概况',
  praised: '好评', criticized: '差评', split: '争议', constellation: '攻略概览',
  route: '路线', supplies: '补给', reefs: '避坑', cluster: '候选', top: '推荐榜',
  discouraged: '劝退榜', radar: '对比', conditions: '条件',
}
// 只在文字区和导航响应横滑，画布保留拖动旋转。
let swipe: { x: number; y: number } | null = null
function startSwipe(e: TouchEvent) {
  const t = e.touches[0]
  swipe = e.touches.length === 1 ? { x: t.clientX, y: t.clientY } : null
}
function endSwipe(e: TouchEvent) {
  if (!swipe) return
  const t = e.changedTouches[0]
  const dx = t.clientX - swipe.x, dy = t.clientY - swipe.y
  swipe = null
  if (Math.abs(dx) < 55 || Math.abs(dx) < Math.abs(dy) * 1.6) return
  const dest = idx.value + (dx < 0 ? 1 : -1)
  if (dest >= 0 && dest < slides.value.length) goTo(dest)
}
const starHint = ref(true)
try { starHint.value = !localStorage.getItem('parallax.picked') } catch { /* 仅本页 */ }
const failed3d = ref(false)
const line = ref('')
// 刚从分析中切过来：先让星按阵营重新聚团，结论文字晚一点再浮上来
const holdCopy = ref(!!props.arrive)
if (props.arrive) setTimeout(() => { holdCopy.value = false }, 2400)
const collapsed = ref(narrow() && !props.reading)   // 窄屏上侧栏是底部抽屉，星图模式下默认收起
const lens = ref('')
const zoom = ref(0)
const near = ref<{ camp: { i: number; x: number; y: number; r: number } | null; star: { i: number; x: number; y: number } | null }>({ camp: null, star: null })
let raf = 0
let beatTimer = 0
let lineTimer = 0

// 星图看到的是透镜给的视图（口碑：方面当卫星）；侧栏与阅读视图拿原议题
const t = computed(() => lensPlugin(props.topic).view?.(props.topic) ?? props.topic)
const isReview = computed(() => props.topic.lens === 'review' && !!reviewData(props.topic))
const colorOf = (i: number) => t.value.camps[i]?.color ?? CAMP_COLORS[i % 4]
const metas = computed(() => lensMetrics(props.topic))
/** 口碑透镜里行星卡的三格读数换成夸 / 批评 / 好评率 */
function aspectOf(id: string) { return reviewData(props.topic)?.aspects.find(a => a.id === id) }
// 攻略透镜（星座）：节点与角色
const gd = computed(() => (props.topic.lens === 'guide' ? guideData(props.topic) : null))
const nodeOf = (id: string) => gd.value?.nodes.find(n => n.id === id)
// 推荐透镜（候选星团）
const pd = computed(() => (props.topic.lens === 'pick' ? pickData(props.topic) : null))
const optionOf = (id: string) => pd.value?.options.find(o => o.id === id)
/** 图例顺序：推荐榜、有争议、劝退、其他 */
const pickOrder = computed(() => { const d = pd.value; if (!d) return []; const ids = [...d.ranking, ...d.disputed, ...d.discouraged]; return [...ids, ...d.options.map(o => o.id).filter(id => !ids.includes(id))].map(id => optionOf(id)!).filter(Boolean) })
const optRate = (id: string) => { const o = optionOf(id); return o && o.stated_by >= 2 ? pct(o.support / o.stated_by) + '%' : '—' }
const roleCounts = computed(() => (['route', 'branch', 'supply', 'reef'] as const).map(r => [r, gd.value?.nodes.filter(n => n.role === r).length ?? 0] as const).filter(([, n]) => n))
const pct = sharedPct
const year = sharedYear
const prop = (id: string) => propOf(t.value, id)
const campIdx = (id: string) => campIndex(t.value, id)
const crux = computed(() => t.value.cruxes[0])
const camps = computed(() => t.value.camps.slice(0, 4))
const campVotes = (id: string) => sharedCampVotes(t.value, id)
const verdictParts = computed(() => splitVerdict(t.value.summary.one_liner))

// 演示的分页与分拍由透镜插件给出（规格 06 §6）；第一页是共用的答案卡
const slides = computed<Slide[]>(() => deckSlides(t.value, { arrive: !!props.arrive }))
// 答案卡里一句话对应的来源回答与统计
const answerLines = computed(() => t.value.answer_card ?? [])
const answerById = (id: string) => t.value.answers.find(a => a.id === id)
const KIND_TAG: Record<string, string> = { consensus: '共识', majority: '多数', crux: '分歧', split: '两半', overall: '整体', praise: '好评', criticism: '差评' }
const slide = computed(() => slides.value[idx.value])
const lastBeat = computed(() => (slide.value?.beats.length ?? 1) - 1)
const card = computed(() => (mode.value === 'deck' ? slide.value?.beats[beat.value]?.card ?? null : null))

function say(text: string, hold = 0) {
  line.value = text
  clearTimeout(lineTimer)
  if (hold) lineTimer = window.setTimeout(() => { line.value = '' }, hold)
}

// ---- 演示 ----
function runBeat() {
  clearTimeout(beatTimer)
  const s = slide.value
  if (!s || mode.value !== 'deck' || (!scene && !failed3d.value)) return
  const b = s.beats[beat.value]
  scene?.focus(b.focus ?? null)
  if (b.say) { say(b.say); buddy.value?.mood(b.focus ? 'point' : idx.value === 0 && beat.value === 0 ? 'wave' : 'idle') }
  if (held.value) remaining = b.ms
  else armBeat(b.ms)
}
function armBeat(ms: number) {
  clearTimeout(beatTimer)
  beatEnd = performance.now() + ms
  beatTimer = window.setTimeout(advance, ms)
}
function advance() {
  if (beat.value < lastBeat.value) { beat.value++; runBeat() }
  else if (playing.value) { if (idx.value < slides.value.length - 1) goTo(idx.value + 1, false); else explore() }
}

// ---- 悬停阅读：鼠标移进任何 HUD 卡片（卡片、原话、标题）就停住；移开并静止一会儿后接着播。
// 只认"移动进来"：卡片弹到一动不动的光标下面时不算（pointermove 只在鼠标真的动了才触发）。
// 接着播时用这一拍剩下的时间，太短就至少留 1.5 秒。
// 演示中点星球：直接进入探索并飞过去；记下刚才演到哪，探索里可一键回到演示（误触的代价只是多点一下）
// 点星图空白处：收起当前的星卡/行星卡，直到镜头再动（缩放、拖动）才重新弹出
const dismissed = ref<{ star: number; camp: number; zoom: number } | null>(null)
function dismissCards() {
  menuOpen.value = false
  if (!near.value.star && !near.value.camp) return
  dismissed.value = { star: near.value.star?.i ?? -1, camp: near.value.camp?.i ?? -1, zoom: zoom.value }
  scene?.unpin()
}

// 点刘看山：弹出控制台卡片（缩放、回全景、重播/回到演示、阅读视图、翻页），代替原来底部的工具条
const menuOpen = ref(false)
function toggleMenu() { menuOpen.value = !menuOpen.value }
function onDocDown(e: PointerEvent) {
  if (!menuOpen.value) return
  const el = e.target as HTMLElement
  if (!el.closest('.menu, .buddy-slot')) menuOpen.value = false
}

const campHint = ref<{ i: number; x: number; y: number } | null>(null)
const resumeAt = ref<{ idx: number; beat: number } | null>(null)
function pickCamp(i: number) {
  if (mode.value !== 'deck') return
  resumeAt.value = { idx: idx.value, beat: beat.value }
  explore()
  seenCamp.add(i)   // 别让"这是某某派"的提示盖掉回到演示的说明
  scene?.flyTo({ camp: i })
  say(`进入探索：「${t.value.camps[i]?.label ?? ''}」。想接着看演示，点下面的「回到演示」。`, 7000)
}
function backToTour() {
  const r = resumeAt.value
  if (!r) return
  resumeAt.value = null
  goTo(r.idx, false)
  playing.value = !query().has('manual') && !reduced
  if (r.beat > 0 && r.beat <= lastBeat.value) { beat.value = r.beat; runBeat() }
}
const held = ref(false)
const heldOn = ref('')   // 正在读哪一块：card / voice / title
let beatEnd = 0, remaining = 0, intentTimer = 0, travel = 0
function hold() {
  if (held.value || mode.value !== 'deck') return
  held.value = true
  remaining = Math.max(0, beatEnd - performance.now())
  clearTimeout(beatTimer)
  buddy.value?.mood('look')
}
function release() {
  if (!held.value) return
  held.value = false
  if (mode.value === 'deck') armBeat(Math.max(remaining, 1200))
}
function unhold() { held.value = false; clearTimeout(intentTimer); intentTimer = 0; travel = 0 }
// 停下来读才暂停（规格 05 悬停阅读）：在卡片里停留 0.6 秒（标题区 1.1 秒），且这段时间指针累计移动不超过 140 像素；
// 只是划过去、或在上面来回晃，都不算
const INTENT_MS: Record<string, number> = { card: 600, voice: 600, title: 1100 }
function onCardMove(e: PointerEvent, where = '') {
  // 卡片自己移到光标下时，浏览器可能补发一次没有位移的 pointermove，不算用户移动进来
  if (!e.movementX && !e.movementY) return
  if (held.value) { heldOn.value = where; return }
  travel += Math.hypot(e.movementX, e.movementY)
  if (intentTimer && travel > 140) { clearTimeout(intentTimer); intentTimer = 0 }
  if (!intentTimer) {
    travel = 0
    intentTimer = window.setTimeout(() => { intentTimer = 0; heldOn.value = where; hold() }, INTENT_MS[where] ?? 600)
  }
}
function onCardLeave(e: PointerEvent) {
  // 从一张卡片直接移到（或被盖上）另一张卡片，仍算在读
  if ((e.relatedTarget as HTMLElement | null)?.closest?.('.hud, .read')) return
  clearTimeout(intentTimer); intentTimer = 0; travel = 0
  release()   // 移出就接着播，不等鼠标静止
}

function goTo(i: number, manual = true) {
  unhold()
  if (manual) playing.value = false
  if (mode.value === 'explore') leaveExplore()
  idx.value = Math.max(0, Math.min(slides.value.length - 1, i))
  beat.value = 0
  scene?.setStage(slides.value[idx.value].stage)
  syncInset()
  runBeat()
}
function next() {
  unhold()
  if (mode.value === 'explore') return
  if (beat.value < lastBeat.value) { playing.value = false; beat.value++; runBeat() }
  else if (idx.value < slides.value.length - 1) goTo(idx.value + 1)
  else explore()
}
function prev() {
  unhold()
  if (mode.value === 'explore') return goTo(slides.value.length - 1)
  if (beat.value > 0) { playing.value = false; beat.value--; runBeat() }
  else goTo(idx.value - 1)
}
function togglePlay() {
  if (playing.value && held.value) { unhold(); playing.value = false; return }
  unhold()
  if (playing.value) { playing.value = false; clearTimeout(beatTimer); return }
  playing.value = true
  if (mode.value === 'explore') return goTo(0, false)
  if (beat.value < lastBeat.value) { beat.value++; runBeat() }
  else if (idx.value < slides.value.length - 1) goTo(idx.value + 1, false)
  else explore()
}

// ---- 探索 ----
const seenCamp = new Set<number>()
let seenStar = false
function explore() {
  pendingStage = null
  campHint.value = null
  clearTimeout(beatTimer)
  playing.value = false
  mode.value = 'explore'
  lens.value = ''
  scene?.setStage({ kind: 'explore' })
  scene?.setExplore(true)
  syncInset()
  buddy.value?.mood('wave')
  say('滚轮放大，靠近一颗星球看看。想要控制台，就点我。', 7000)
}
function leaveExplore() {
  resumeAt.value = null
  mode.value = 'deck'
  scene?.setExplore(false)
  syncInset()
}
let pendingStage: Stage | null = null
function setLens(s: Stage | null, key: string) {
  pendingStage = s
  lens.value = key
  scene?.setStage(s ?? { kind: 'explore' }, false)
}
function onPick(a: Answer, i: number) {
  starHint.value = false
  try { localStorage.setItem('parallax.picked', '1') } catch { /* 仅本页 */ }
  if (mode.value === 'deck') {
    unhold()
    playing.value = false
    clearTimeout(beatTimer)
    emit('answer', a.id)
    return
  }
  if (near.value.star?.i === i) emit('answer', a.id)
  else scene?.flyTo({ star: i })
}
function reset() { scene?.flyTo('overview') }

/** 左侧留给文字栏/侧栏的宽度，星图的视觉中心让到右边剩下的区域 */
function syncInset() {
  if (!scene) return
  if (narrow()) return scene.setInset(0, mode.value === 'deck' ? 0.16 : 0)
  if (mode.value === 'deck' || props.reading) scene.setInset(0)
  else scene.setInset(collapsed.value ? 40 : 340)
}
function toggleSide() { collapsed.value = !collapsed.value; syncInset() }

// ---- 输入 ----
let lastWheel = 0
function deckWheel(dy: number) {
  const now = performance.now()
  if (Math.abs(dy) < 6 || now - lastWheel < 650) return
  lastWheel = now
  if (dy > 0) next(); else prev()
}
function onKey(e: KeyboardEvent) {
  if (e.key === ' ' && (e.target as HTMLElement)?.closest('button, [role=button]')) return
  if ((e.target as HTMLElement)?.closest('input, textarea, [contenteditable]')) return
  if (document.querySelector('.quiz, .ask, .drawer')) return
  if (mode.value === 'explore') {
    if (e.key === '+' || e.key === '=') scene?.zoomBy(0.8)
    else if (e.key === '-') scene?.zoomBy(1.25)
    else if (e.key === 'Escape') { if (menuOpen.value) menuOpen.value = false; else reset() }
    else if (e.key === 'ArrowLeft') prev()
    return
  }
  if (e.key === 'ArrowRight' || e.key === ' ') { e.preventDefault(); next() }
  if (e.key === 'ArrowLeft') { e.preventDefault(); prev() }
}

// ---- 每帧：标签、准星、卡片位置 ----
const W = ref(1), H = ref(1)
function frame() {
  raf = requestAnimationFrame(frame)
  if (!scene) return
  W.value = canvas.value?.clientWidth ?? 1
  H.value = canvas.value?.clientHeight ?? 1
  const k = mode.value === 'explore' ? (lens.value === 'time' ? 'time' : 'explore') : slide.value?.stage.kind
  reticle.value = mode.value === 'deck' ? scene.focusScreen() : null
  voicePos.value = voice.value ? scene.starScreen(voice.value.i) : null
  if (mode.value === 'explore') {
    const p = scene.peek()
    near.value = { camp: p.camp, star: p.star }
    zoom.value = p.zoom
    if (p.camp && !seenCamp.has(p.camp.i) && !p.star) {
      seenCamp.add(p.camp.i)
      say(seenCamp.size === 1 ? `这是「${t.value.camps[p.camp.i]?.label}」。再靠近，能看清每颗星。` : `「${t.value.camps[p.camp.i]?.label}」。`, 5000)
    }
    if (dismissed.value && Math.abs(p.zoom - dismissed.value.zoom) > 0.04) dismissed.value = null
    if (p.star && !seenStar) { seenStar = true; say('每颗星是一个回答。点它飞过去，再点一下读原文。', 6000) }
  }
  const showLabels = k && k !== 'time' && k !== 'verdict' && !reticle.value && !(mode.value === 'explore' && near.value.camp)
  // 双阵营总览两侧对齐。桌面讲解文字在左上，手机讲解文字在下方。
  const paired = t.value.camps.length === 2 && !isReview.value && !gd.value && !pd.value
  const below = paired && mode.value === 'deck' && !narrow()
  const compact = narrow() || (paired && W.value - insetPx.value < 850)
  labels.value = showLabels
    ? t.value.camps.map((c, i) => {
      const p = scene!.campLabel(i, below)
      const r = isReview.value ? aspectOf(c.id)?.rate : undefined
      const gn = gd.value ? nodeOf(c.id) : undefined
      const po = pd.value ? optionOf(c.id) : undefined
      const sub = gn ? '' : po ? (po.stale ? '可能过时' : '') : isReview.value ? (compact ? `${c.size} 提及 · ${r == null ? '—' : pct(r) + '% 好评'}` : `aspect-0${i + 1} · ${c.size} 提及 · ${r == null ? '—' : pct(r) + '% 好评'}`) : (compact ? `${c.size} 答 · ${campVotes(c.id)} 赞` : `planet-0${i + 1} · ${c.size} answers · ${campVotes(c.id)} 赞同`)
      const margin = compact ? 76 : 140
      const left = paired ? insetPx.value : 0
      const inView = !p.behind && p.x > left && p.x < W.value && p.y > 0 && p.y < H.value
      const x = (compact || paired) && inView && W.value - left > margin * 2
        ? Math.max(left + margin, Math.min(W.value - margin, p.x)) : p.x
      // 标签以底边为锚点，给两行文字、顶部导航和底部解说留空。
      const y = below ? Math.min(H.value - 64, p.y + 68) : paired && inView ? Math.max(140, p.y) : p.y
      return { x, y, text: c.label, sub, color: colorOf(i) }
    })
    : []
  // 演示时标签不压左上角的标题区（星座节点多，最容易压上去）
  const tr = mode.value === 'deck' ? readEl.value?.getBoundingClientRect() : null
  const cr = canvas.value?.getBoundingClientRect()
  if (!paired && tr && cr && tr.width) {
    labels.value = labels.value.filter(l => !(l.x > tr.left - cr.left - 60 && l.x < tr.right - cr.left + 60 && l.y > tr.top - cr.top - 30 && l.y < tr.bottom - cr.top + 30))
  }
  if (k === 'time') {
    const [y0, y1] = scene.yearRange
    const step = y1 - y0 > 8 ? 2 : 1
    const out = []
    for (let y = y0; y <= y1; y += step) { const p = scene.project(scene.yearAnchor(y)); out.push({ x: p.x, y: p.y, year: y }) }
    ticks.value = out
  } else ticks.value = []
}

/** 卡片挨着目标放：右边放得下就放右边，否则放左边；上下不出画面 */
const insetPx = computed(() => (W.value <= 760 || mode.value === 'deck' ? 0 : collapsed.value ? 40 : 340))
const readEl = ref<HTMLElement>()
function place(x: number, y: number, r: number, w = 300, h = 210) {
  const right = x + r + 28 + w < W.value - 150
  let left = right ? x + r + 28 : Math.max(insetPx.value + 12, x - r - 28 - w)
  let top = Math.max(64, Math.min(H.value - h - 92, y - r * 0.6 - 20))
  // 演示时左上角是标题 HUD：卡片压上去就挪到标题下面，下面放不下就挪到标题右边
  const tr = mode.value === 'deck' ? readEl.value?.getBoundingClientRect() : null
  const sr = canvas.value?.getBoundingClientRect()
  if (tr && sr && tr.width) {
    const tb = tr.bottom - sr.top + 14, trr = tr.right - sr.left + 14
    if (left < trr && top < tb) {
      if (tb + h < H.value - 70) top = tb
      else left = Math.min(W.value - w - 150, trr)
    }
  }
  return { left: left + 'px', top: top + 'px' }
}
let frozenCard: Record<string, string> = {}
const cardStyle = computed(() => {
  if (held.value && frozenCard.left) return frozenCard
  const st = reticle.value ? place(reticle.value.x, reticle.value.y, reticle.value.r) : {}
  frozenCard = st as Record<string, string>
  return st
})

/** 关键节点上点名一颗代表性的星：它的原话以小卡片弹出，细线连到那颗星（放在主卡片的另一侧） */
const voicePos = ref<{ x: number; y: number } | null>(null)
const voice = computed(() => {
  const id = mode.value === 'deck' ? slide.value?.beats[beat.value]?.voice : undefined
  const i = id ? t.value.answers.findIndex(a => a.id === id) : -1
  return i >= 0 ? { i, a: t.value.answers[i] } : null
})
let frozenVoice: ReturnType<typeof voiceRaw> = null
const voiceStyle = computed(() => {
  if (held.value && frozenVoice) return frozenVoice
  frozenVoice = voiceRaw()
  return frozenVoice
})
function voiceRaw() {
  const v = voicePos.value, r = reticle.value
  if (!v || !r) return null
  const mainRight = r.x + r.r + 28 + 300 < W.value - 150
  const w = 270
  let left = mainRight ? v.x - w - 40 : v.x + 40
  left = Math.max(insetPx.value + 12, Math.min(W.value - w - 150, left))
  const top = Math.max(64, Math.min(H.value - 200, v.y + 30))
  return { left: left + 'px', top: top + 'px', lx: v.x, ly: v.y, cx: mainRight ? left + w : left, cy: top + 16 }
}

const planetCard = computed(() => {
  const c = near.value.camp
  if (!c || (near.value.star && near.value.star.i !== dismissed.value?.star)) return null
  if (dismissed.value && dismissed.value.camp === c.i) return null
  const camp = t.value.camps[c.i]
  if (!camp) return null
  const top = camp.top_answers.map(id => t.value.answers.find(a => a.id === id)).filter(Boolean)[0]
  return { c, camp, top, style: place(c.x, c.y, c.r * 1.1, 320, 260) }
})
const starCard = computed(() => {
  const s = near.value.star
  if (!s || dismissed.value?.star === s.i) return null
  const a = t.value.answers[s.i]
  const ci = a.camp ? campIdx(a.camp) : -1
  const lensProp = lens.value.length > 1 && (lens.value[0] === 'c' || lens.value[0] === 'x') ? lens.value.slice(1) : ''
  const st = lensProp ? a.stances[lensProp] : undefined
  const sup = Object.values(a.stances).filter(v => v === 1).length
  const opp = Object.values(a.stances).filter(v => v === -1).length
  // 观点：有视角时就是它对这条命题的态度；否则取它认同的、表态人数最多的那条命题
  let claim: { stance: 1 | -1; text: string } | null = null
  if (lensProp && (st === 1 || st === -1)) claim = { stance: st, text: prop(lensProp)?.text ?? '' }
  else {
    const best = Object.entries(a.stances).filter(([, v]) => v === 1).map(([id]) => prop(id)).filter(Boolean)
      .sort((x, y) => y!.stated_by - x!.stated_by)[0]
    if (best) claim = { stance: 1, text: best.text }
  }
  return { s, a, ci, st, sup, opp, claim, style: place(s.x, s.y, 14, 340, 320) }
})

// 阅读视图：停掉演示，进入探索，侧栏铺满整屏
watch(() => props.reading, r => {
  menuOpen.value = false
  if (r && mode.value === 'deck') explore()
  if (r) collapsed.value = false
  syncInset()
})

onMounted(async () => {
  window.addEventListener('keydown', onKey)
  window.addEventListener('resize', syncInset)
  window.addEventListener('pointerdown', onDocDown, { passive: true })
  try {
    const { StarScene } = await import('../lib/starScene')
    await nextTick()
    if (!canvas.value) return
    scene = new StarScene(canvas.value, t.value, props.arrive)
    scene.onShipArrive = () => say('到了。再点一下这颗星，读它的原话。', 5000)
    scene.onHover = h => { hover.value = h }
    scene.onPick = onPick
    scene.onWheelIdle = deckWheel
    scene.onCampHover = (i, x, y) => { campHint.value = i >= 0 && mode.value === 'deck' ? { i, x, y } : null }
    scene.onCampPick = pickCamp
    scene.onEmptyClick = dismissCards
    syncInset()
  } catch {
    failed3d.value = true
  }
  frame()
  // 场景模块可能晚于导航加载。只同步镜头，不重置用户已选的章节和拍数。
  if (mode.value === 'explore') {
    scene?.setStage(pendingStage ?? { kind: 'explore' })
    scene?.setExplore(true)
  } else if (props.reading) {
    explore()
  } else {
    scene?.setStage(slides.value[idx.value].stage)
    runBeat()
  }
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('resize', syncInset)
  window.removeEventListener('pointerdown', onDocDown)
  clearTimeout(intentTimer)
  cancelAnimationFrame(raf)
  clearTimeout(beatTimer)
  clearTimeout(lineTimer)
  scene?.dispose()
})
</script>

<template>
  <section class="stage" :class="[mode, { held }]" aria-label="星图">
    <canvas v-show="!failed3d" ref="canvas" class="scene" />

    <div v-for="l in labels" :key="l.text" class="plabel" :style="{ left: l.x + 'px', top: l.y + 'px' }">
      <span class="pname" :style="{ color: l.color }">{{ l.text }}</span>
      <span class="mono dim">{{ l.sub }}</span>
    </div>
    <div v-for="tk in ticks" :key="tk.year" class="tick mono" :style="{ left: tk.x + 'px', top: tk.y + 'px' }">{{ tk.year }}</div>

    <!-- 演示：准星框住焦点，卡片在旁边稍后出现 -->
    <div v-if="reticle" :key="reticle.kind + reticle.i" class="reticle"
         :style="{ left: reticle.x + 'px', top: reticle.y + 'px', width: reticle.r * 2 + 'px', height: reticle.r * 2 + 'px', '--c': card?.color ?? 'var(--ink)' }">
      <i class="c tl" /><i class="c tr" /><i class="c bl" /><i class="c br" />
      <span class="rxy mono">x{{ Math.round(reticle.x) }} y{{ Math.round(reticle.y) }}</span>
    </div>
    <div v-if="card && reticle" :key="`${idx}-${beat}`" class="hud deck" :class="['k-' + (card.kind ?? 'data'), { reading: held && heldOn === 'card' }]" :style="{ ...cardStyle, '--c': card.color ?? 'var(--ink)' }" @pointermove="onCardMove($event, 'card')" @pointerleave="onCardLeave">
      <div class="kind mono"><i />{{ card.kindLabel ?? KIND_LABEL[card.kind ?? 'data'] }}</div>
      <div class="tag mono">{{ card.tag }}</div>
      <div class="ht"><TypeText :text="card.title" :delay="700" :cps="22" /></div>
      <div v-if="card.metrics" class="metrics"><span v-for="[k, v] in card.metrics" :key="k"><b class="mono">{{ v }}</b><i class="mono">{{ k }}</i></span></div>
      <div v-if="card.meter != null" class="meter"><span :style="{ width: card.meter + '%' }" /></div>
      <p v-for="(l, k) in card.lines" :key="k"><TypeText :text="l" :delay="950 + k * 250" :cps="60" :max-ms="2000" /></p>
    </div>

    <!-- 代表性的原话：一颗星 + 一张小卡，细线相连 -->
    <template v-if="voice && voiceStyle">
      <svg :key="'vl' + idx + '-' + beat" class="vline" :width="W" :height="H"><line :x1="voiceStyle.lx" :y1="voiceStyle.ly" :x2="voiceStyle.cx" :y2="voiceStyle.cy" /></svg>
      <i :key="'vr' + idx + '-' + beat" class="vring" :style="{ left: voiceStyle.lx + 'px', top: voiceStyle.ly + 'px' }" />
      <div :key="'vc' + idx + '-' + beat" class="hud voice k-voice" role="button" tabindex="0" aria-label="查看代表回答" @click="onPick(voice.a, voice.i)" @keydown.enter.prevent="onPick(voice.a, voice.i)" @keydown.space.prevent="onPick(voice.a, voice.i)" :class="{ reading: held && heldOn === 'voice' }" :style="{ left: voiceStyle.left, top: voiceStyle.top }" @pointermove="onCardMove($event, 'voice')" @pointerleave="onCardLeave">
        <div class="kind mono"><i />voice · 代表性的原话</div>
        <p><TypeText :text="'「' + voice.a.excerpt.slice(0, 78) + (voice.a.excerpt.length > 78 ? '…」' : '」')" :delay="1900" :cps="70" :max-ms="1400" /></p>
        <div class="by mono">{{ voice.a.author || '匿名用户' }} · {{ year(voice.a.created_at) }} · {{ voice.a.votes }} 赞同</div>
      </div>
    </template>

    <div v-if="campHint && mode === 'deck'" class="pickhint mono" :style="{ left: campHint.x + 16 + 'px', top: campHint.y + 14 + 'px', '--c': colorOf(campHint.i) }">
      <i />{{ t.camps[campHint.i]?.label }} · 点击星点看回答，点击行星探索
    </div>

    <!-- 探索：靠近就出卡片 -->
    <div v-if="planetCard" :key="'p' + planetCard.c.i" class="hud auto k-camp" :style="{ ...planetCard.style, '--c': colorOf(planetCard.c.i) }">
      <div class="kind mono"><i />{{ pd ? 'option · ' + PICK_ROLE[optionOf(planetCard.camp.id)?.role ?? 'minor'] : gd ? 'star · ' + (ROLE_NAME[nodeOf(planetCard.camp.id)?.role ?? 'minor']) : isReview ? 'aspect · 方面' : KIND_LABEL.camp }}</div>
      <div class="tag mono">{{ pd ? 'option' : gd ? 'star' : isReview ? 'aspect' : 'planet' }}-{{ String(planetCard.c.i + 1).padStart(2, '0') }}</div>
      <div class="ht"><TypeText :text="planetCard.camp.label" :cps="22" /></div>
      <div class="metrics">
        <template v-if="pd && optionOf(planetCard.camp.id)">
          <span><b class="mono">{{ optionOf(planetCard.camp.id)!.support }}</b><i class="mono">推荐</i></span>
          <span><b class="mono">{{ optionOf(planetCard.camp.id)!.oppose }}</b><i class="mono">劝退</i></span>
          <span><b class="mono">{{ optRate(planetCard.camp.id) }}</b><i class="mono">推荐率</i></span>
        </template>
        <template v-else-if="gd && nodeOf(planetCard.camp.id)">
          <span><b class="mono">{{ nodeOf(planetCard.camp.id)!.support }}</b><i class="mono">推荐</i></span>
          <span><b class="mono">{{ nodeOf(planetCard.camp.id)!.oppose }}</b><i class="mono">反对</i></span>
          <span><b class="mono">{{ pct(nodeOf(planetCard.camp.id)!.mention) }}%</b><i class="mono">提及</i></span>
        </template>
        <template v-else-if="isReview && aspectOf(planetCard.camp.id)">
          <span><b class="mono">{{ aspectOf(planetCard.camp.id)!.support }}</b><i class="mono">夸</i></span>
          <span><b class="mono">{{ aspectOf(planetCard.camp.id)!.oppose }}</b><i class="mono">批评</i></span>
          <span><b class="mono">{{ aspectOf(planetCard.camp.id)!.rate != null ? pct(aspectOf(planetCard.camp.id)!.rate!) + '%' : '—' }}</b><i class="mono">好评率</i></span>
        </template>
        <template v-else>
        <span><b class="mono">{{ planetCard.camp.size }}</b><i class="mono">answers</i></span>
        <span><b class="mono">{{ pct(planetCard.camp.share) }}%</b><i class="mono">share</i></span>
        <span><b class="mono">{{ campVotes(planetCard.camp.id) }}</b><i class="mono">赞同</i></span>
        </template>
      </div>
      <ul class="sigs"><li v-for="id in planetCard.camp.signature.slice(0, 3)" :key="id">{{ prop(id)?.text ?? id }}</li></ul>
      <div v-if="planetCard.top" class="top">
        <span class="mono dim">top answer · 赞同最多的一条</span>
        <p class="topq">「{{ planetCard.top.excerpt.slice(0, 70) }}…」</p>
        <div class="by mono">{{ planetCard.top.author || '匿名用户' }} · {{ planetCard.top.votes }} 赞同</div>
      </div>
      <div class="hint mono">scroll to zoom in → stars</div>
    </div>
    <i v-if="starCard" :key="'sr' + starCard.s.i" class="vring now" :style="{ left: starCard.s.x + 'px', top: starCard.s.y + 'px' }" />
    <div v-if="starCard" :key="'s' + starCard.s.i" class="hud auto star k-voice" :style="{ ...starCard.style, '--c': starCard.claim ? (starCard.claim.stance === 1 ? 'var(--sup)' : 'var(--opp)') : 'var(--ink)' }">
      <div class="kind mono"><i />{{ KIND_LABEL.voice }}</div>
      <div class="chips mono">
        <span v-if="starCard.ci >= 0" :style="{ color: colorOf(starCard.ci) }">{{ t.camps[starCard.ci].label }}</span>
        <span v-else class="dim">未归入阵营</span>
        <span class="dim">认同 {{ starCard.sup }} · 不认同 {{ starCard.opp }} 条命题</span>
      </div>
      <div v-if="starCard.claim" class="claim">
        <span class="st mono" :class="starCard.claim.stance === 1 ? 'sup' : 'opp'">{{ starCard.claim.stance === 1 ? '认同' : '不认同' }}</span>
        <TypeText :text="starCard.claim.text" :cps="26" />
      </div>
      <p class="ex"><TypeText :text="'「' + starCard.a.excerpt.slice(0, 140) + (starCard.a.excerpt.length > 140 ? '…」' : '」')" :cps="90" :max-ms="1200" :delay="300" /></p>
      <div class="by mono">{{ starCard.a.author || '匿名用户' }} · {{ year(starCard.a.created_at) }} · {{ starCard.a.votes }} 赞同 · {{ starCard.a.comments }} 评论</div>
      <button class="open mono" @click="emit('answer', starCard.a.id)">read full answer →</button>
    </div>

    <div v-if="hover && !starCard && mode === 'explore'" class="hcard" :style="{ left: Math.min(hover.x + 16, W - 290) + 'px', top: hover.y + 'px' }">
      <div class="mono dim">{{ hover.answer.author || '匿名用户' }} · {{ year(hover.answer.created_at) }} · {{ hover.answer.votes }} 赞同</div>
      <p>{{ hover.answer.excerpt.slice(0, 100) }}…</p>
      <div class="mono dim">click → 飞过去</div>
    </div>

    <!-- 演示的文字栏：只有这一页的大字，翻页时才变 -->
    <div v-if="mode === 'deck' && slide && !holdCopy" class="copy" @touchstart.passive="startSwipe" @touchend.passive="endSwipe" @touchcancel="swipe = null" :class="slide.body === 'meta' || slide.body === 'answer' ? 'wide' : 'hudt'">
     <div :key="idx" class="cin">
      <div ref="readEl" class="read" :class="{ reading: held && heldOn === 'title' }" @pointermove="onCardMove($event, 'title')" @pointerleave="onCardLeave">
      <div class="mono lbl"><span class="num">{{ String(idx + 1).padStart(2, '0') }}</span>{{ slide.body === 'crux' ? '分歧命题' : chapters[slide.label] ?? slide.label }}<span v-if="slide.title !== topic.question" class="subject" :title="topic.question">{{ topic.question }}</span></div>
      <OneLiner v-if="slide.body === 'meta' && verdictParts" class="vlead" size="lg" :text="t.summary.one_liner" typed :delay="200" />
      <h2 v-else :class="{ long: slide.title.length > 34, asked: slide.body === 'answer' }"><TypeText :text="slide.title" :cps="40" :max-ms="1200" :delay="150" /></h2>
      <!-- 答案卡：一句一拍；每句标出依据的类型、多少人这么说，点来源星打开原回答 -->
      <ol v-if="slide.body === 'answer'" class="answer">
        <li v-for="(a, i) in answerLines" :key="a.basis" :class="['k-' + a.kind, { hid: beat < i + 1, cur: beat === i + 1 }]">
          <span class="atag mono">{{ KIND_TAG[a.kind] ?? '' }}</span>
          <div class="abody">
            <p><TypeText :text="a.text" :run="beat >= i + 1" :cps="60" /></p>
            <div class="astat mono">
              <span class="abar" :title="`${a.support} 认同 · ${a.oppose} 反对`">
                <i class="s" :style="{ width: (a.stated ? a.support / a.stated * 100 : 0) + '%' }" /><i class="o" :style="{ width: (a.stated ? a.oppose / a.stated * 100 : 0) + '%' }" />
              </span>
              <span>{{ a.stated }} 人表态 · {{ a.support }} 认同<template v-if="a.oppose"> · {{ a.oppose }} 反对</template></span>
              <button v-for="id in a.answers" :key="id" class="src" :title="answerById(id)?.excerpt?.slice(0, 60)" @click="emit('answer', id)">✦ {{ answerById(id)?.author || '匿名用户' }}</button>
            </div>
          </div>
        </li>
      </ol>
      <div v-if="slide.body === 'meta' || (slide.body === 'answer' && beat > answerLines.length)" class="meta">
        <div v-for="([v, k], j) in metas" :key="k" :class="{ hid: slide.body === 'meta' && beat < (j < 2 ? 1 : 2) }">
          <b><TypeText :text="v" :run="slide.body === 'answer' || beat >= (j < 2 ? 1 : 2)" :cps="6" :delay="(j % 2) * 150" /></b><span class="mono dim">{{ k }}</span>
        </div>
      </div>
      <ul v-else-if="slide.body === 'options' && pd" class="legend">
        <li v-for="o in pickOrder.slice(0, 8)" :key="o.id"><i :style="{ background: optionColor(o) }" />{{ o.name }}<span class="mono dim">{{ PICK_ROLE[o.role] }} · {{ o.support }}:{{ o.oppose }}</span></li>
      </ul>
      <ol v-else-if="slide.body === 'ranking' && pd" class="legend route">
        <li v-for="(id, k) in pd.ranking.slice(0, 6)" :key="id" :class="{ cur: beat === k, done: beat > k && k < 3 }"><span class="mono num">{{ String(k + 1).padStart(2, '0') }}</span>{{ optionOf(id)?.name }}<span class="mono dim">{{ optionOf(id)?.support }} 推荐<template v-if="optionOf(id)?.ad_support"> · +{{ optionOf(id)?.ad_support }} 带货</template></span></li>
      </ol>
      <ul v-else-if="slide.body === 'radar' && pd" class="legend">
        <li><i style="background:var(--sup)" />计入的推荐<span class="mono dim">{{ pd.radar.recommend_cells - pd.radar.ad_cells }} 次</span></li>
        <li><i style="background:var(--wash)" />像带货、没计入<span class="mono dim">{{ pd.radar.ad_cells }} 次 · {{ pd.radar.ad_recommenders }} 个回答</span></li>
      </ul>
      <ul v-else-if="slide.body === 'conds' && pd" class="legend">
        <li v-for="(c, k) in pd.conditions.slice(0, 5)" :key="c.label" :class="{ cur: beat === k }"><i style="background:var(--pick)" />{{ c.label }}<span class="mono dim">{{ c.options.map(id => optionOf(id)?.name).slice(0, 3).join('、') }}</span></li>
      </ul>
      <ul v-else-if="slide.body === 'kinds' && gd" class="legend">
        <li v-for="[r, n] in roleCounts" :key="r"><i :style="{ background: ROLE_COLOR[r] }" />{{ ROLE_NAME[r] }}<span class="mono dim">{{ n }} 颗</span></li>
        <li><i class="ln" />连线 = 回答里说出的先后、依赖<span class="mono dim">虚线 = 只有一两个回答说过</span></li>
      </ul>
      <ol v-else-if="slide.body === 'route' && gd" class="legend route">
        <li v-for="(id, k) in gd.route" :key="id" :class="{ cur: beat === k, done: beat > k }"><span class="mono num">{{ String(k + 1).padStart(2, '0') }}</span>{{ nodeOf(id)?.name }}<span class="mono dim">{{ nodeOf(id)?.support }} 推荐</span></li>
      </ol>
      <ul v-else-if="slide.body === 'aspects'" class="legend">
        <li v-for="(c, i) in camps" :key="c.id" :class="{ cur: beat === i + 2 }"><i :style="{ background: colorOf(i) }" />{{ c.label }}<span class="mono dim">{{ aspectOf(c.id)?.rate != null ? pct(aspectOf(c.id)!.rate!) + '% 好评' : c.size + ' 提及' }}</span></li>
      </ul>
      <ul v-else-if="slide.body === 'planets'" class="legend">
        <li v-for="(c, i) in camps" :key="c.id" :class="{ cur: beat === i + 1 }"><i :style="{ background: colorOf(i) }" />{{ c.label }}<span class="mono dim">{{ c.size }} 条 · {{ pct(c.share) }}%</span></li>
      </ul>
      <div v-else-if="slide.body === 'crux' && crux" class="mono dim">{{ KIND_NAME[crux.kind] ?? '' }} · 绿色认同这条命题 · 红色不认同</div>
      <p v-else-if="slide.body === 'time' && isReview" class="lede">每颗星按回答发出的年份排开。上面一行是整体肯定的回答，下面一行是整体否定的。</p>
      <p v-else-if="slide.body === 'time'" class="lede">每颗星按回答发出的年份排开。<template v-if="t.camps.length >= 2">上面一行是「{{ t.camps[0].label }}」，下面一行是「{{ t.camps[1].label }}」。</template></p>
      <span v-if="slide.body === 'planets'" class="dim basis">{{ campBasis(t) }}</span>
      </div>
      <button class="skip mono" @click="explore">直接探索 →</button>
     </div>
    </div>

    <ExploreSidebar v-else-if="mode === 'explore'" :topic="topic" :lens="lens" :collapsed="collapsed" :full="reading"
                    @toggle="toggleSide" @lens="setLens" @fly="i => scene?.flyTo({ camp: i })" @prop="id => emit('prop', id)" @answer="id => emit('answer', id)" @read="emit('read')" />

    <p v-if="failed3d" class="no3d mono dim">这台设备画不了星图，切到阅读视图看文字版。</p>

    <div v-if="starHint && !reading && !failed3d && (mode === 'explore' || slide?.body === 'planets' || slide?.body === 'crux')" class="star-hint">✦ {{ mode === 'deck' ? '点击星点看回答 · 点击行星探索' : '点星靠近，再点看原回答' }}</div>
    <!-- 刘看山缩在右下角，台词进底部字幕 -->
    <div class="comms" aria-live="polite" :class="{ off: !line }">
      <span class="mono who"><i />kanshan</span>
      <TypeText :key="line" class="say" :text="line" :cps="22" />
    </div>
    <div class="buddy-slot" :class="{ open: menuOpen }" title="点我打开控制台"><KanshanBuddy ref="buddy" :width="120" :height="148" :show-bubble="false" @poke="toggleMenu" /></div>
    <span v-if="!menuOpen && !reading" class="poke mono" aria-hidden="true">click me</span>

    <!-- 刘看山的控制台 -->
    <div v-if="menuOpen" class="hud menu" style="--c: var(--sup)">
      <div class="tag mono">kanshan › console</div>
      <template v-if="mode === 'explore'">
        <div class="mrow zoomrow">
          <button class="mono" aria-label="缩小" @click="scene?.zoomBy(1.3)">−</button>
          <span class="zbar"><span :style="{ width: Math.round(zoom * 100) + '%' }" /></span>
          <button class="mono" aria-label="放大" @click="scene?.zoomBy(0.75)">+</button>
        </div>
        <button class="mrow" @click="reset(); menuOpen = false"><b>回到全景</b><span class="mono dim">overview · esc</span></button>
        <button v-if="resumeAt" class="mrow" @click="backToTour(); menuOpen = false"><b>回到演示</b><span class="mono dim">back to tour</span></button>
        <button v-else class="mrow" @click="goTo(0, false); playing = true; menuOpen = false"><b>从头再演一遍</b><span class="mono dim">replay</span></button>
        <button class="mrow" @click="emit('read'); menuOpen = false"><b>{{ reading ? '回到星图' : '阅读视图' }}</b><span class="mono dim">{{ reading ? 'star map' : 'reading' }}</span></button>
        <p class="mtip mono">scroll 缩放 · drag 旋转 · click 星飞过去 · 点空白收起卡片</p>
      </template>
      <template v-else>
        <div class="mrow zoomrow">
          <button class="mono" @click="prev">← 上一步</button>
          <button class="mono" @click="togglePlay">{{ held ? 'reading' : playing ? '暂停' : '播放' }}</button>
          <button class="mono" @click="next">下一步 →</button>
        </div>
        <button class="mrow" @click="explore(); menuOpen = false"><b>直接探索</b><span class="mono dim">explore</span></button>
        <button class="mrow" @click="emit('read'); menuOpen = false"><b>阅读视图</b><span class="mono dim">reading</span></button>
        <p class="mtip mono">← → / 空格 / 滚轮 翻页 · 点星球直接探索</p>
      </template>
    </div>

    <nav v-if="mode === 'deck'" class="segs" aria-label="翻页" @touchstart.passive="startSwipe" @touchend.passive="endSwipe" @touchcancel="swipe = null">
      <button v-for="(s, i) in slides" :key="s.label" class="seg" :aria-current="i === idx ? 'step' : undefined" :class="{ on: i === idx, past: i < idx }"
              :style="{ '--p': i === idx ? (beat + 1) / s.beats.length : i < idx ? 1 : 0 }" @click="goTo(i)">
        <span class="chapter">{{ chapters[s.label] ?? s.label }}<small class="mono">{{ s.label }}</small></span>
        <span class="pips"><i v-for="(_, k) in s.beats" :key="k" :class="{ lit: i < idx || (i === idx && k <= beat) }" /></span>
      </button>
      <button class="seg go" @click="explore"><span>探索 →</span></button>
      <div class="ctrl">
        <button class="mono" :disabled="idx <= 0 && beat <= 0" aria-label="上一步" @click="prev">←</button>
        <button class="mono play" :class="{ hold: held }" @click="togglePlay">{{ held ? '阅读中' : playing ? '暂停' : '播放' }}</button>
        <button class="mono" aria-label="下一步" @click="next">→</button>
      </div>
    </nav>
    <div v-else-if="!reading" class="tools" :class="{ wide: collapsed }">
      <button class="mono" aria-label="缩小" @click="scene?.zoomBy(1.3)">−</button>
      <span class="zbar"><span :style="{ width: Math.round(zoom * 100) + '%' }" /></span>
      <button class="mono" aria-label="放大" @click="scene?.zoomBy(0.75)">+</button>
      <button class="mono" @click="reset">全景</button>
      <button v-if="resumeAt" class="mono back" @click="backToTour">↩ 回到演示</button>
      <button v-else class="mono" @click="goTo(0, false); playing = true">重播 ▸</button>
      <span class="mono dim tip">scroll 缩放 · drag 旋转 · click 飞到星</span>
    </div>
  </section>
</template>

<style scoped>
.stage { position: relative; height: calc(100svh - var(--top-h)); min-height: 540px; overflow: hidden; width: 100vw; margin-left: calc(50% - 50vw); }
.scene { position: absolute; left: 0; top: 0; width: 100%; height: calc(100% - 56px); display: block; touch-action: none; }
.explore .scene { height: 100%; }
.dim { color: var(--ink-3); }

/* 演示文字栏 */
.copy { position: absolute; left: 0; top: 0; bottom: 56px; width: min(560px, 44vw); z-index: 2; animation: in .6s ease-out both;
  transition: width .9s cubic-bezier(.65, 0, .35, 1), bottom .9s cubic-bezier(.65, 0, .35, 1), background .9s; pointer-events: none; }
.copy button { pointer-events: auto; }
.read { pointer-events: auto; display: flex; flex-direction: column; gap: inherit; width: fit-content; max-width: 100%; }
.wide .read { width: fit-content; }
/* 悬停阅读时：卡片角上标出"正在读"，翻页条上的播放按钮也写 reading */
.hud.reading::after { content: "❙❙ reading"; position: absolute; bottom: calc(100% + 6px); right: 0; font: 10px var(--mono);
  color: var(--ink-2); letter-spacing: .04em; animation: in .3s both; }
.hud.reading { border-color: rgba(var(--fg), .3); }
.read.reading .lbl::after { content: "  ·  ❙❙ reading"; white-space: pre; color: var(--ink-2); animation: in .3s both; }
.ctrl .play.hold { color: var(--ink); }
/* 其余页：标题是星图左上角的一块 HUD，不占侧栏 */
.copy.hudt { bottom: 45%; background: radial-gradient(ellipse 100% 100% at 0 0, rgba(var(--bg), .88) 30%, rgba(var(--bg), 0) 72%); }
.hudt .cin { padding: 76px 32px 20px; gap: 14px; }
.hudt h2 { text-shadow: 0 2px 20px var(--paper); }
.hudt .skip { display: none; }
.hudt .legend { max-width: 340px; }
.cin { height: 100%; padding: 84px 32px 28px; display: flex; flex-direction: column; gap: 18px; animation: in .6s ease-out both; }
/* 结论页：只有文字在变，文字栏展开成整屏，星图压暗在后面 */
.copy.wide { width: 100%; pointer-events: auto; background: radial-gradient(ellipse 80% 90% at 35% 50%, rgba(var(--bg), .9), rgba(var(--bg), .55)); }
.wide .cin { max-width: 1040px; margin: 0 auto; justify-content: center; padding: 84px 48px 40px; gap: 28px; }
.wide .meta { grid-template-columns: repeat(4, 1fr); max-width: 760px; }
.wide .meta b { font-size: clamp(28px, 3vw, 40px); }
.wide .skip { margin-top: 0; }
@keyframes in { from { opacity: 0; } }
.lbl { color: var(--ink-2); display: flex; align-items: center; white-space: nowrap; }
.subject { margin-left: 14px; padding-left: 14px; border-left: 1px solid var(--line); overflow: hidden; text-overflow: ellipsis; color: var(--ink-2); font: 14px/1.5 sans-serif; }
.star-hint { position: absolute; top: 18px; left: 50%; transform: translateX(-50%); color: var(--camp-a); pointer-events: none; font-size: 13px; white-space: nowrap; }
.chapter { white-space: nowrap; font-size: 14px; }
.chapter small { display: block; font-size: 10px; color: var(--ink-3); }
.seg.on .chapter { color: var(--camp-a); }
.segs button:focus-visible { outline: 2px solid var(--camp-a); outline-offset: -3px; }
.segs .ctrl { gap: 0; padding: 0 4px; }
.segs .ctrl button { min-width: 44px; min-height: 44px; text-align: center; font-size: 14px; }
@media (max-width: 1100px) {
  .segs .seg { padding: 0 6px; justify-content: center; }
  .chapter small, .star-hint { display: none; }
}
.lbl .num { color: var(--ink); margin-right: 10px; }
h2 { font-size: clamp(24px, 2.4vw, 36px); line-height: 1.3; font-weight: 420; margin: 0; }
h2.long { font-size: clamp(20px, 1.9vw, 28px); }
.lede { color: var(--ink-2); font-size: 14px; line-height: 1.8; margin: 0; }
.legend .ln { width: 14px; height: 1px; border-radius: 0; background: var(--line-strong); align-self: center; }
.legend.route { counter-reset: none; padding-left: 0; }
.legend.route .num { color: var(--ink-3); margin-right: 8px; }
.legend.route li.done { opacity: .55; }
.answer { list-style: none; margin: 6px 0 18px; padding: 0; display: flex; flex-direction: column; gap: 14px; max-width: 860px; }
.answer li { display: grid; grid-template-columns: 52px 1fr; gap: 14px; align-items: start; transition: opacity .6s, filter .6s, transform .6s cubic-bezier(.16, 1, .3, 1); }
.answer li.hid { opacity: 0; filter: blur(5px); transform: translateY(6px); }
.answer li:not(.cur):not(.hid) { opacity: .62; }
.answer li:hover { opacity: 1 !important; }
.atag { --k: var(--sup); margin-top: 4px; font-size: 11px; letter-spacing: .1em; text-align: center; padding: 3px 0; color: var(--k);
  border: 1px solid color-mix(in srgb, var(--k) 45%, transparent); background: color-mix(in srgb, var(--k) 10%, transparent); }
.k-crux .atag, .k-split .atag { --k: var(--camp-b); }
.k-majority .atag, .k-overall .atag { --k: var(--camp-a); }
.k-criticism .atag { --k: var(--opp); }
.abody p { margin: 0; font-size: clamp(17px, 1.7vw, 22px); line-height: 1.6; color: var(--ink); }
.astat { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; margin-top: 6px; font-size: 11px; color: var(--ink-3); }
.abar { display: inline-flex; width: 72px; height: 3px; background: rgba(var(--fg), .1); }
.abar .s { background: var(--sup); } .abar .o { background: var(--opp); }
.src { all: unset; cursor: pointer; pointer-events: auto; color: var(--ink-2); max-width: 9em; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.src:hover { color: var(--ink); text-decoration: underline; text-underline-offset: 3px; }
h2.asked { font-size: clamp(18px, 1.8vw, 24px) !important; color: var(--ink-2); font-weight: 450; }
.meta { display: grid; grid-template-columns: repeat(2, 1fr); border-top: 1px solid var(--line); }
.meta > div { padding: 12px 0; border-bottom: 1px solid var(--line); display: flex; flex-direction: column; gap: 2px; transition: opacity .5s, filter .5s; }
.meta > div.hid { opacity: 0; filter: blur(4px); }
.meta b { font: 500 clamp(24px, 2.2vw, 30px) var(--mono); }
.basis { font-size: 13px; }
.legend { list-style: none; margin: 0; padding: 0; border-top: 1px solid var(--line); }
.legend li { display: flex; align-items: center; gap: 10px; padding: 10px 0; border-bottom: 1px solid var(--line); font-size: 15px; color: var(--ink-3); transition: color .4s; }
.legend li i { width: 8px; height: 8px; border-radius: 50%; opacity: .5; transition: opacity .4s, box-shadow .4s; }
.legend li .mono { margin-left: auto; }
.legend li.cur { color: var(--ink); }
.legend li.cur i { opacity: 1; box-shadow: 0 0 10px currentColor; }
.skip { all: unset; cursor: pointer; margin-top: auto; align-self: flex-start; color: var(--ink-3); font-size: 12px; }
.skip:hover { color: var(--ink); }

.plabel { white-space: nowrap; position: absolute; transform: translate(-50%, -100%); display: flex; flex-direction: column; align-items: center; gap: 2px;
  pointer-events: none; z-index: 1; animation: in .6s both; }
.pname { font-size: 15px; font-weight: 500; letter-spacing: .06em; }
.tick { position: absolute; transform: translate(-50%, 0); color: var(--ink-3); pointer-events: none; }

.reticle { position: absolute; transform: translate(-50%, -50%); pointer-events: none; z-index: 1; animation: lock .7s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes lock { from { opacity: 0; scale: 1.5; } 60% { opacity: 1; } }
.reticle .c { position: absolute; width: 14px; height: 14px; border: 0 solid var(--c); opacity: .8; }
.reticle .tl { left: 0; top: 0; border-width: 1px 0 0 1px; } .reticle .tr { right: 0; top: 0; border-width: 1px 1px 0 0; }
.reticle .bl { left: 0; bottom: 0; border-width: 0 0 1px 1px; } .reticle .br { right: 0; bottom: 0; border-width: 0 1px 1px 0; }
.rxy { position: absolute; right: 0; top: calc(100% + 6px); color: var(--ink-3); font-size: 10px; }

/* HUD 卡片：深色玻璃、细线、四角刻痕、左边一条阵营色 */
.hud { position: absolute; z-index: 4; width: 300px; padding: 12px 16px 14px; background: rgba(var(--bg2), .82); border: 1px solid rgba(var(--fg), .14);
  border-left: 2px solid var(--c); border-radius: 3px; backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
  box-shadow: 0 0 40px rgba(var(--shadow-rgb), .4); transition: left .15s linear, top .15s linear; }
.hud.deck { animation: card .6s .55s cubic-bezier(.16, 1, .3, 1) both; }
.hud.voice { cursor: pointer; pointer-events: auto; width: 270px; --c: rgba(var(--fg), .5); padding: 9px 14px 11px; animation: card .5s 1.7s cubic-bezier(.16, 1, .3, 1) both; }
.hud.voice p { font-size: 13.5px; margin-top: 4px; color: var(--ink); opacity: .88; }
.vline { position: absolute; left: 0; top: 0; pointer-events: none; z-index: 3; animation: in .4s 1.6s both; }
.vline line { stroke: rgba(var(--fg), .35); stroke-width: 1; stroke-dasharray: 3 3; }
.vring { position: absolute; width: 18px; height: 18px; margin: -9px 0 0 -9px; border: 1px solid var(--ink); border-radius: 50%; z-index: 3; pointer-events: none;
  animation: ring 1.6s 1.5s ease-out both; }
.vring.now { animation-delay: 0s; }
@keyframes ring { 0% { opacity: 0; transform: scale(2.4); } 40% { opacity: 1; transform: scale(1); } 100% { opacity: .8; } }
.hud.auto { width: 320px; pointer-events: auto; animation: card .45s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes card { from { opacity: 0; clip-path: inset(-24px -24px 100% -24px); } to { opacity: 1; clip-path: inset(-24px -24px -24px -24px); } }
.tag { font-size: 10.5px; color: var(--ink-3); letter-spacing: .03em; }
/* 类别标识：卡片最上面一行，前面一个小图标 */
.kind { display: flex; align-items: center; gap: 7px; font-size: 10px; letter-spacing: .08em; text-transform: uppercase; color: var(--ink-3); margin-bottom: 6px; }
.kind i { flex: none; }

/* 派系：阵营色顶带、整圈阵营色细框、星球图标、三格读数 */
.hud.k-camp { border: 1px solid color-mix(in srgb, var(--c) 42%, transparent); border-radius: 6px; padding-top: 0;
  background: linear-gradient(180deg, color-mix(in srgb, var(--c) 18%, rgba(var(--bg2), .9)) 0, rgba(var(--bg2), .88) 64px); }
.k-camp .kind { margin: 0 -16px 10px; padding: 7px 16px; color: var(--c); border-bottom: 1px solid color-mix(in srgb, var(--c) 30%, transparent); }
.k-camp .kind i { width: 9px; height: 9px; border-radius: 50%; background: var(--c); box-shadow: 0 0 0 3px color-mix(in srgb, var(--c) 25%, transparent), 0 0 10px var(--c); }
.k-camp .ht { font-size: 22px; letter-spacing: .02em; }
.metrics { display: grid; grid-template-columns: repeat(3, 1fr); border: 1px solid color-mix(in srgb, var(--c) 25%, transparent); border-radius: 3px; margin: 6px 0 8px; }
.metrics span { display: flex; flex-direction: column; padding: 6px 8px; border-right: 1px solid color-mix(in srgb, var(--c) 20%, transparent); }
.metrics span:last-child { border-right: 0; }
.metrics b { font-size: 16px; font-weight: 500; color: var(--ink); }
.metrics i { font-style: normal; font-size: 10px; color: var(--ink-3); }

/* 观点：左侧立场色粗线（认同绿 / 不认同红 / 中性白），右上角一个淡淡的大引号，不用阵营色 */
.hud.k-voice { border-left: 3px solid var(--c); background: rgba(var(--bg2), .9); }
.hud.k-voice::before { content: "❞"; position: absolute; right: 10px; top: 2px; font-size: 64px; line-height: 1; color: rgba(var(--fg), .06); pointer-events: none; }
.k-voice .kind i::before { content: "❝"; font-style: normal; font-size: 13px; color: var(--ink-2); }
.k-voice .ht { color: var(--c); font-size: 17px; }

/* 数据：虚线框、等宽读数 */
.hud.k-data { border: 1px dashed rgba(var(--fg), .24); border-left: 1px dashed rgba(var(--fg), .24); background: rgba(var(--bg), .84); border-radius: 2px; }
.k-data .kind i { width: 9px; height: 9px; background: repeating-linear-gradient(0deg, var(--ink-3) 0 1px, transparent 1px 3px); }
.k-data .ht { font-family: var(--mono); font-weight: 500; color: var(--c); }
.k-data p { font-family: var(--mono); font-size: 12px; }
.ht { font-size: 19px; font-weight: 500; color: var(--c); margin: 4px 0 6px; }
.hud p { margin: 6px 0 0; font-size: 13px; line-height: 1.7; color: var(--ink-2); }
.hud .meter { height: 2px; background: var(--line); position: relative; margin: 8px 0 4px; }
.hud .meter span { position: absolute; inset: 0 auto 0 0; background: var(--c); animation: fill 1.2s 1s cubic-bezier(.2, .7, .2, 1) both; }
@keyframes fill { from { width: 0 !important; } }
.sigs { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 4px; }
.sigs li { font-size: 13px; color: var(--ink-2); line-height: 1.6; padding-left: 14px; position: relative; }
.sigs li::before { content: "—"; position: absolute; left: 0; color: var(--ink-3); }
.top { margin-top: 10px; padding-top: 8px; border-top: 1px solid var(--line); }
.top .mono { font-size: 10.5px; }
.top p { margin: 4px 0 0; font-size: 13px; }
.top .topq { color: var(--ink); opacity: .86; }
.hint { margin-top: 10px; font-size: 10.5px; color: var(--ink-3); }
.chips { display: flex; flex-wrap: wrap; gap: 4px 10px; font-size: 11px; }
.chips .sup { color: var(--sup); } .chips .opp { color: var(--opp); }
.star { width: 340px; }
.claim { margin: 8px 0 2px; font-size: 17px; line-height: 1.5; font-weight: 500; color: var(--ink); }
.claim .st { display: inline-block; font-size: 10.5px; font-weight: 400; padding: 0 6px; margin-right: 8px; border: 1px solid; border-radius: 2px; vertical-align: 2px; line-height: 1.7; }
.claim .st.sup { color: var(--sup-text); border-color: rgba(var(--sup-rgb), .5); }
.claim .st.opp { color: var(--opp-text); border-color: rgba(var(--opp-rgb), .5); }
.hud.star .ex { font-size: 14px; color: var(--ink); opacity: .86; min-height: 4.5em; }
.by { margin-top: 8px; font-size: 10px; color: var(--ink-3); opacity: .8; }
.open { all: unset; cursor: pointer; display: inline-block; margin-top: 10px; font-size: 11px; color: var(--ink); border-bottom: 1px solid var(--ink-3); }
.open:hover { border-color: var(--ink); }
.hcard { position: absolute; width: 280px; transform: translateY(-50%); z-index: 4; pointer-events: none;
  background: rgba(var(--bg2), .9); border: 1px solid var(--line); border-radius: 3px; padding: 10px 12px; backdrop-filter: blur(6px); }
.hcard p { font-size: 12.5px; line-height: 1.7; margin: 6px 0; color: var(--ink-2); }
.no3d { position: absolute; right: 40px; top: 50%; }

/* 底部字幕与刘看山 */
.comms { position: absolute; left: min(400px, 34vw); right: 150px; bottom: 74px; z-index: 3; display: flex; justify-content: center; align-items: baseline; gap: 12px;
  pointer-events: none; padding: 0 24px; transition: opacity .5s; }
.explore .comms { left: 340px; bottom: 70px; }
.comms.off { opacity: 0; }
.comms .who { color: var(--ink-3); display: inline-flex; align-items: center; gap: 6px; flex: none; }
.comms .who i { width: 6px; height: 6px; border-radius: 50%; background: var(--sup); box-shadow: 0 0 6px var(--sup); animation: blink 1.4s ease-in-out infinite; }
@keyframes blink { 50% { opacity: .3; } }
.comms .say { font-size: 15px; color: var(--ink); text-shadow: 0 1px 12px var(--paper), 0 0 2px var(--paper); }
.buddy-slot { position: absolute; right: 14px; bottom: 60px; z-index: 5; cursor: pointer; }
.buddy-slot.open { filter: drop-shadow(0 0 14px rgba(var(--sup-rgb), .35)); }
.poke { position: absolute; right: 44px; bottom: 214px; z-index: 5; font-size: 10px; color: var(--ink-3); pointer-events: none; opacity: .7; }
.explore .poke { bottom: 168px; }
/* 控制台卡片：在刘看山左上方展开 */
.hud.menu { right: 140px; bottom: 120px; width: 268px; pointer-events: auto; animation: card .35s cubic-bezier(.16, 1, .3, 1) both; }
.explore .hud.menu { bottom: 74px; }
.mrow { all: unset; box-sizing: border-box; cursor: pointer; display: flex; align-items: baseline; justify-content: space-between; gap: 10px; width: 100%;
  padding: 9px 2px; border-bottom: 1px solid var(--line); font-size: 14px; color: var(--ink); }
.mrow b { font-weight: 450; }
.mrow:hover b { color: #fff; }
.mrow .dim { font-size: 10.5px; }
.zoomrow { cursor: default; align-items: center; margin-top: 6px; }
.zoomrow button { all: unset; cursor: pointer; font: 12px var(--mono); color: var(--ink-2); padding: 2px 4px; }
.zoomrow button:hover { color: var(--ink); }
.zoomrow .zbar { flex: 1; }
.mtip { font-size: 10.5px; color: var(--ink-3); margin: 10px 0 0; line-height: 1.6; }
.explore .buddy-slot { bottom: 14px; }

/* 演示翻页条 */
.segs { position: absolute; left: 0; right: 0; bottom: 0; height: 56px; display: flex; border-top: 1px solid var(--line); background: var(--paper); z-index: 3; }
.seg { all: unset; cursor: pointer; flex: 1; border-right: 1px solid var(--line); padding: 0 16px; position: relative; color: var(--ink-3);
  display: flex; align-items: center; justify-content: space-between; gap: 8px; min-width: 0; }
.seg::before { content: ""; position: absolute; left: 0; top: -1px; height: 2px; width: 100%; transform-origin: 0 50%; transform: scaleX(var(--p, 0));
  background: var(--ink); transition: transform .8s cubic-bezier(.2, .7, .2, 1); }
.seg.past::before { background: rgba(var(--hi), .35); }
.seg.on, .seg:hover { color: var(--ink); }
.seg.go { flex: .7; color: var(--ink-2); }
.pips { display: flex; gap: 4px; }
.pips i { width: 4px; height: 4px; border-radius: 50%; background: var(--line); transition: background .4s; }
.pips i.lit { background: currentColor; }
.ctrl { display: flex; align-items: center; gap: 16px; padding: 0 22px; }
.ctrl button { all: unset; cursor: pointer; color: var(--ink-2); font: 12px var(--mono); }
.ctrl button:hover { color: var(--ink); }
.ctrl button:disabled { opacity: .3; cursor: default; }
.ctrl .play { width: 3.5em; text-align: center; }

/* 探索工具条 */
.tools { display: none; position: absolute; left: calc(340px + 24px); bottom: 18px; z-index: 5; align-items: center; gap: 14px; padding: 8px 14px;
  background: rgba(var(--bg2), .75); border: 1px solid var(--line); border-radius: 6px; backdrop-filter: blur(10px); animation: in .6s .3s both;
  transition: left .45s cubic-bezier(.16, 1, .3, 1); }
.tools.wide { left: 64px; }
.tools button { all: unset; cursor: pointer; font: 12px var(--mono); color: var(--ink-2); }
.tools button:hover { color: var(--ink); }
.zbar { width: 90px; height: 2px; background: var(--line); position: relative; }
.zbar span { position: absolute; inset: 0 auto 0 0; background: var(--ink); transition: width .2s; }
.tip { font-size: 11px; }
.tools .back { color: var(--ink); }
.pickhint { position: absolute; z-index: 6; pointer-events: none; font-size: 11px; color: var(--ink); white-space: nowrap; display: flex; align-items: center; gap: 6px;
  padding: 4px 9px; background: rgba(var(--bg2), .85); border: 1px solid rgba(var(--fg), .16); border-left: 2px solid var(--c); border-radius: 3px; animation: in .25s both; }
.pickhint i { width: 6px; height: 6px; border-radius: 50%; background: var(--c); }

@media (max-width: 1100px) { .pips, .tip { display: none; } }
@media (max-width: 760px) {
  .stage { min-height: 600px; }
  .scene { height: calc(100% - 90px); }
  .deck .copy { bottom: 90px; touch-action: pan-y; overflow-y: auto; }
  .deck .copy.hudt { top: auto; max-height: 40%; background: linear-gradient(0deg, var(--paper) 72%, transparent); }
  .deck .hudt .cin { padding: 20px 16px; gap: 8px; }
  .deck .cin { height: auto; min-height: 100%; }
  .star-hint { display: block; top: auto; bottom: 96px; z-index: 3; background: var(--paper); }
  /* 避开底部翻页栏和最高占四成的讲解区，聚焦回答卡时让出画面。 */
  .deck .star-hint { top: min(50%, calc(60% - 104px)); bottom: auto; background: rgba(var(--bg), .75); }
  .deck .reticle ~ .star-hint { display: none; }
  .subject { font-size: 12px; }
  .copy, .copy.wide { width: 100%; top: auto; bottom: 48px; max-height: 50%; border-right: 0;
    background: linear-gradient(0deg, rgba(var(--bg), .96) 80%, transparent); }
  .copy.wide { max-height: none; top: 0; }
  .cin, .wide .cin { padding: 16px; gap: 10px; }
  .wide .cin { padding-top: 70px; }
  .wide .meta { grid-template-columns: repeat(2, 1fr); }
  h2, h2.long { font-size: 20px; }
  .meta b { font-size: 22px; }
  .hud { width: min(300px, calc(100vw - 24px)); left: 12px !important; top: 64px !important; }
  .segs { height: 90px; flex-wrap: wrap; touch-action: pan-y; }
  .segs .seg { height: 44px; padding: 0; }
  .chapter { font-size: clamp(11px, 3vw, 13px); }
  .segs .seg.go { position: absolute; bottom: 0; left: 0; padding: 0 16px; font-size: 14px; }
  .segs .ctrl { flex-basis: 100%; justify-content: flex-end; border-top: 1px solid var(--line); }
  .seg .mono { display: none; }
  .seg.go { flex: none; white-space: nowrap; }

  .seg { padding: 0; }

  .buddy-slot, .hcard, .comms, .voice, .vline, .vring { display: none; }
  .tools { display: flex; left: 12px; right: 12px; bottom: 56px; justify-content: space-between; }
  .poke, .hud.menu { display: none; }
  .tools.wide { left: 12px; }
}
</style>
