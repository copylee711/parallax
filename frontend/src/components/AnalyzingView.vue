<script setup lang="ts">
// 分析中（规格 05 §6）：刘看山开着飞船巡星。整段铺满一屏，信息以 HUD 的形式叠在星空四角，不另起版块。
// 每一步只展示这一步的信息：
//   想怎么搜：追尾视角，飞船慢慢起步
//   检索：加速巡航，两侧掠过大行星；每进入一个时间片，迎面来一颗那个年份的行星（旁边标年份和星数）；
//         每读到一个回答，一颗光点飞进飞船，弹一句摘录。检索结束后减速，镜头拉高，变回星云图
//   读观点：飞船再巡一遍，读完一个回答，那颗星吐出几粒光点（观点）
//   归纳命题：光点汇向十几个命题锚点，新写出的命题在锚点旁显示
//   判立场：星与锚点之间连线，飞船在锚点之间穿梭
//   划分阵营：星被引力拉成左右两团，飞船退到远处；收到 partial 后切到结果页的星图幻灯片
import { href } from '../router'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Live, LiveAnswer, StageState } from '../lib/live'
import type { Phase, Voyage } from '../lib/voyage'
import { ui } from '../lib/ui'
import { lensOf, routeLine } from '../lib/lens'

const props = defineProps<{ question: string; live: Live; connected: boolean; failed: { message: string } | null }>()

const STAGES_BASE: { key: string; name: string }[] = [
  { key: 'rewrite', name: '想想怎么搜' },
  { key: 'retrieve', name: '去知乎检索' },
  { key: 'claims', name: '读每个回答的观点' },
  { key: 'propositions', name: '归纳成命题' },
  { key: 'stance', name: '两位判官判立场' },
  { key: 'camps', name: '划分阵营' },
  { key: 'compose', name: '起名、写论证' },
]
// 口碑透镜没有阵营：第四、五、六步讲的是方面、夸与骂、口碑
const STAGE_NAME: Record<string, Record<string, string>> = {
  review: { propositions: '归纳被评价的方面', stance: '两位判官判夸与骂', camps: '统计口碑' },
  guide: { propositions: '归成十来颗星', stance: '两位判官判推荐与反对', camps: '连线、排航道' },
  pick: { propositions: '归并候选选项', stance: '两位判官判推荐与劝退', camps: '排推荐榜、查软广' },
}
const STAGES = computed(() => STAGES_BASE.map(s => ({ ...s, name: STAGE_NAME[props.live.route?.applied ?? '']?.[s.key] ?? s.name })))
const BAND_LABEL: Record<string, string> = {
  '2012-2015': '2012–15', '2016-2018': '2016–18', '2019-2020': '2019–20',
  '2021-2022': '2021–22', '2023-2024': '2023–24', recent: '近一年',
}

const st = (k: string) => props.live.stages[k]?.state ?? 'wait'
const phase = computed<Phase>(() => {
  if (props.failed) return 'failed'
  if (st('camps') !== 'wait') return 'camps'
  if (st('stance') !== 'wait' && props.live.props.length) return 'stance'
  if (props.live.props.length) return 'props'
  if (props.live.claims.count > 0 && st('retrieve') === 'done') return 'claims'
  if (st('retrieve') !== 'wait') return 'retrieve'
  return 'rewrite'
})

const canvas = ref<HTMLCanvasElement>()
let voyage: Voyage | null = null
const no3d = ref(false)
const seen = new Set<string>()
const byId = new Map<string, LiveAnswer>()
let claimsDone = 0
let raf = 0
const ship = ref<{ x: number; y: number } | null>(null)
const propLabel = ref<{ x: number; y: number; text: string } | null>(null)
const planet = ref<{ x: number; y: number; band: string; near: number } | null>(null)
let lastBand = ''

function sync() {
  const v = voyage
  if (!v) return
  const band = props.live.search?.band
  if (band && band !== lastBand) { lastBand = band; v.enterBand(band) }
  for (const a of props.live.answers) {
    byId.set(a.id, a)
    if (!seen.has(a.id)) { seen.add(a.id); v.addStar(a.id, a.band) }
  }
  const d = props.live.claims.done - claimsDone
  if (d > 0) { v.readClaims(d); claimsDone = props.live.claims.done }
  v.setProps(props.live.props.length)
  const s = props.live.stance
  v.setStance(s.total ? s.done / s.total : 0)
  v.setPhase(phase.value)
}
watch(() => [props.live.answers.length, props.live.answers[props.live.answers.length - 1]?.id, props.live.claims.done, props.live.props.length,
  props.live.stance.done, phase.value, props.live.search?.band], sync)

// 引文：飞船拜访到哪颗星，就露那颗星的摘录；每 2.6 秒最多换一次
const quote = ref<LiveAnswer | null>(null)
let lastSwap = 0
function onVisit(id: string) {
  const a = byId.get(id)
  if (!a || Date.now() - lastSwap < 2600) return
  quote.value = a
  lastSwap = Date.now()
}

function frame() {
  raf = requestAnimationFrame(frame)
  const v = voyage
  if (!v) return
  ship.value = v.shipScreen()
  planet.value = phase.value === 'retrieve' ? v.planetLabel() : null
  // 归纳时显示最新写出的命题；判立场时显示飞船正在拜访的命题
  const ps = props.live.props
  const i = phase.value === 'props' ? Math.min(ps.length, 40) - 1 : phase.value === 'stance' ? v.visitingAnchor : -1
  const at = i >= 0 ? v.anchorScreen(i) : null
  propLabel.value = at && ps[i] ? { ...at, text: ps[i].text } : null
}

onMounted(async () => {
  ui.immersive = true
  try {
    const { Voyage } = await import('../lib/voyage')
    if (!canvas.value) return
    voyage = new Voyage(canvas.value)
    voyage.onVisit = onVisit
    sync()
    frame()
  } catch {
    no3d.value = true
  }
})
onBeforeUnmount(() => { ui.immersive = false; cancelAnimationFrame(raf); voyage?.dispose() })

// 字幕：每一步一句话，只说这一步在做什么
const caption = computed(() => {
  const l = props.live
  switch (phase.value) {
    case 'rewrite': return '先想想，这个问题大家会换哪些说法来问'
    case 'retrieve': {
      const b = l.search?.band ? BAND_LABEL[l.search.band] : ''
      return l.search && b ? `飞到 ${b}，搜「${l.search.query}」，新找到 ${l.search.fresh} 颗星` : '去知乎检索'
    }
    case 'claims': return `读了 ${l.claims.done} / ${l.claims.total} 个回答，记下 ${l.claims.count} 条观点`
    case 'props': return l.route?.applied === 'pick' ? `把 ${l.claims.count} 次选项提及归并成 ${l.props.length} 个候选` : l.route?.applied === 'guide' ? `把 ${l.claims.count} 条建议归成 ${l.props.length} 颗星` : l.route?.applied === 'review' ? `把 ${l.claims.count} 条评价归成 ${Math.max(0, l.props.length - 1)} 个方面` : `把 ${l.claims.count} 条观点合并成 ${l.props.length} 条命题`
    case 'stance': return l.route?.applied === 'pick' ? `两位判官逐个判断：每个回答推荐还是劝退每个选项（${l.stance.done} / ${l.stance.total}）` : l.route?.applied === 'guide' ? `两位判官逐个判断：每个回答推荐还是反对每一步（${l.stance.done} / ${l.stance.total}）` : l.route?.applied === 'review' ? `两位判官逐个判断：每个回答在每个方面是夸还是批评（${l.stance.done} / ${l.stance.total}）` : `两位判官逐个判断：每个回答认不认同每条命题（${l.stance.done} / ${l.stance.total}）`
    case 'camps': return props.live.route?.applied === 'pick' ? '逐个回答查像不像带货，再按推荐数排出推荐榜' : props.live.route?.applied === 'guide' ? '把回答里说出的先后关系连成线，排出多数人认可的主航道' : props.live.route?.applied === 'review' ? '每个回答落到它评价最明确的那个方面上，口碑星图马上出来' : '引力生效：看法相近的回答聚到一起，星图马上出来'
    default: return ''
  }
})

const secs = (s: StageState) => (s.started && s.ended && s.ended - s.started > 150 ? ((s.ended - s.started) / 1000).toFixed(1) + ' 秒' : '')
// 路由结果出来后，开头那句换成刘看山对题型的判断（规格 06 §3）
const lens = computed(() => lensOf(props.live.route))
const PICK_LINE: Record<string, string> = { props: '把大家提到的型号、选项归并起来，同一个东西的不同写法算一个。', stance: '两位判官看每个回答：这个选项是推荐还是劝退。', camps: '再看看哪些推荐像带货，然后排出推荐榜。' }
const GUIDE_LINE: Record<string, string> = { props: '把大家给的步骤、资源和坑归成十来颗星。', stance: '两位判官看每个回答：这一步推荐还是反对。', camps: '把星连起来，排出主航道。' }
const REVIEW_LINE: Record<string, string> = { props: '把大家评价的东西归成几个方面。', stance: '两位判官看每个回答：这一方面是夸还是骂。', camps: '退远一点看：哪里受夸，哪里挨骂。' }
const kanshanLine = computed(() => (phase.value === 'rewrite' || phase.value === 'retrieve') && props.live.route ? routeLine(props.live.route) ?? KANSHAN[phase.value]
  : props.live.route?.applied === 'review' ? REVIEW_LINE[phase.value] ?? KANSHAN[phase.value]
  : props.live.route?.applied === 'guide' ? GUIDE_LINE[phase.value] ?? KANSHAN[phase.value]
  : props.live.route?.applied === 'pick' ? PICK_LINE[phase.value] ?? KANSHAN[phase.value] : KANSHAN[phase.value])
const KANSHAN: Record<string, string> = {
  rewrite: '系好安全带，先规划航线。',
  retrieve: '先去 2012 年，再一路飞到今天。',
  claims: '一颗颗看过去，把每个人的意思记下来。',
  props: '好多说法其实是一个意思，合并一下。',
  stance: '两位判官各看一遍，看法不一致的就不算。',
  camps: '退远一点看：这两拨人看到的，不是同一面。',
}
</script>

<template>
  <div class="ana" :class="phase">
    <p v-if="!connected && !failed" class="lost">连接断了，正在接上……</p>
    <canvas v-show="!no3d && !failed" ref="canvas" class="cv" role="img" aria-label="刘看山开着飞船拜访每一个回答" />
    <i class="corner tl" /><i class="corner tr" /><i class="corner bl" /><i class="corner br" />

    <!-- 左上：问题与读数 -->
    <header class="hud top">
      <div class="label"><span class="blink" />voyage · {{ phase }}</div>
      <h1>{{ question }}</h1>
      <div v-if="lens && live.route" class="lens mono" :class="{ low: live.route.low }" :style="{ '--lc': lens.color }"
        :title="live.route.low ? '两路判断不一致，可能不准' : '分类判断'">
        <i />lens · {{ lens.code }} · {{ lens.name }}<span v-if="live.route.low"> ?</span>
        <span v-if="live.route.applied && live.route.applied !== live.route.lens" class="dim">→ 暂按争鸣</span>
      </div>
      <div v-if="!failed" class="count">
        <span><b>{{ live.total }}</b><i>stars</i></span>
        <span v-if="live.claims.count"><b>{{ live.claims.count }}</b><i>claims</i></span>
        <span v-if="live.props.length"><b>{{ live.props.length }}</b><i>propositions</i></span>
      </div>
    </header>

    <!-- 右上：航程，竖着的一条航线，走过的点亮 -->
    <ol v-if="!failed" class="hud route" aria-label="分析进度">
      <li v-for="s in STAGES" :key="s.key" :class="live.stages[s.key]?.state ?? 'wait'">
        <span class="nm">{{ s.name }}</span>
        <span class="tm">{{ live.stages[s.key] ? secs(live.stages[s.key]) : '' }}</span>
        <span class="dot" aria-hidden="true" />
      </li>
    </ol>

    <div v-if="failed" class="fail">
      <div class="label">signal lost</div>
      <p>{{ failed.message }}</p>
      <p class="muted small">可以换个问法再试，或者先看看已经画好的议题。</p>
      <a class="btn ghost" :href="href('/')">回首页</a>
    </div>

    <template v-else>
      <div v-if="planet" class="planet" :style="{ left: planet.x + 'px', top: planet.y + 'px', opacity: planet.near }">
        <span class="label">time zone</span><b>{{ BAND_LABEL[planet.band] ?? planet.band }}</b>
        <span v-if="live.bands[planet.band]" class="label">{{ live.bands[planet.band] }} stars</span>
      </div>
      <div v-if="ship" class="say" :style="{ left: ship.x + 'px', top: ship.y + 'px' }">{{ kanshanLine }}</div>
      <div v-if="propLabel" :key="propLabel.text" class="plabel" :style="{ left: propLabel.x + 'px', top: propLabel.y + 'px' }">{{ propLabel.text }}</div>

      <!-- 底部：字幕、引文，下面是时间轴 -->
      <div class="hud bottom">
        <div class="capline" aria-live="polite">
          <Transition name="cap" mode="out-in">
            <p :key="phase" class="caption">{{ caption }}</p>
          </Transition>
        </div>
        <Transition name="quote" mode="out-in">
          <blockquote v-if="quote && (phase === 'retrieve' || phase === 'claims')" :key="quote.id" class="quote">
            <p>「{{ quote.excerpt }}」</p>
            <cite class="label">{{ quote.author || '匿名用户' }} · {{ quote.year }} · {{ quote.votes }} 赞同</cite>
          </blockquote>
        </Transition>
        <div class="axis">
          <span v-for="(lab, key) in BAND_LABEL" :key="key" :class="{ lit: live.bands[key], on: live.search?.band === key && phase === 'retrieve' }">
            <i />{{ lab }}<b v-if="live.bands[key]">{{ live.bands[key] }}</b>
          </span>
        </div>
        <p class="hint label">关掉页面分析也不会停，稍后回到这个链接就能看到结果</p>
      </div>
    </template>
  </div>
</template>

<style scoped>
/* 铺满一屏：从 .wrap 里撑出去，高度是视口减去页头 */
.ana { position: relative; width: 100vw; margin-left: calc(50% - 50vw); height: calc(100svh - var(--top-h)); min-height: 520px; overflow: hidden;
  background: radial-gradient(ellipse at 50% 60%, rgba(var(--camp-a-rgb), .05), transparent 60%); }
.cv { position: absolute; inset: 0; width: 100%; height: 100%; display: block; animation: fade 1.2s ease-out both; }
@keyframes fade { from { opacity: 0; } }
.lost { position: fixed; top: 0; left: 0; right: 0; text-align: center; padding: 6px; background: var(--opp); color: #fff; font-size: 13px; z-index: 60; }

/* 取景框四角 */
.corner { position: absolute; width: 18px; height: 18px; border: 0 solid rgba(var(--fg), .35); pointer-events: none; }
.tl { display: none; } .tr { right: 20px; top: 20px; border-width: 1px 1px 0 0; }
.bl { left: 20px; bottom: 20px; border-width: 0 0 1px 1px; } .br { right: 20px; bottom: 20px; border-width: 0 1px 1px 0; }

.hud { position: absolute; z-index: 2; pointer-events: none; animation: hud-in .9s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes hud-in { from { opacity: 0; filter: blur(6px); translate: 0 8px; } }
.top { left: 44px; top: 76px; max-width: min(46vw, 620px); }
.blink { display: inline-block; width: 6px; height: 6px; border-radius: 50%; background: var(--sup); margin-right: 8px; vertical-align: 1px;
  box-shadow: 0 0 8px var(--sup); animation: blink 1.4s ease-in-out infinite; }
@keyframes blink { 50% { opacity: .25; } }
h1 { font-size: clamp(22px, 2.6vw, 34px); font-weight: 430; margin: 8px 0 14px; text-shadow: 0 2px 24px var(--paper); }
.count { display: flex; gap: 22px; flex-wrap: wrap; }
.count span { display: flex; align-items: baseline; gap: 6px; }
.count b { font: 500 22px var(--mono); font-variant-numeric: tabular-nums; }
.count i { font: normal 11px var(--mono); color: var(--ink-3); }

.route { right: 44px; top: 44px; list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0; }
.route li { position: relative; display: grid; grid-template-columns: auto auto 14px; justify-content: end; gap: 10px; align-items: center;
  height: 30px; font-size: 13px; color: var(--ink-3); transition: color .5s; }
.route li::after { content: ""; position: absolute; right: 6px; top: 19px; height: 22px; width: 1px; background: var(--line); }
.route li:last-child::after { display: none; }
.route li.done::after { background: rgba(var(--fg), .4); }
.route li.run { color: var(--ink); }
.route li.done { color: var(--ink-2); }
.dot { width: 7px; height: 7px; border-radius: 50%; border: 1px solid currentColor; justify-self: center; transition: background .5s; }
.run .dot { background: var(--ink); box-shadow: 0 0 0 4px rgba(var(--fg), .12), 0 0 12px var(--ink); animation: pulse 1.2s ease-in-out infinite; }
.done .dot { background: var(--ink-2); border-color: var(--ink-2); }
@keyframes pulse { 50% { box-shadow: 0 0 0 7px rgba(var(--fg), 0), 0 0 12px var(--ink); } }
.tm { font: 11px var(--mono); color: var(--ink-3); }

.lens { display: inline-flex; align-items: center; gap: 7px; margin-top: 8px; font-size: 11px; letter-spacing: .04em; color: var(--lc);
  border: 1px solid color-mix(in srgb, var(--lc) 40%, transparent); padding: 3px 9px; border-radius: 2px; animation: lensin .6s cubic-bezier(.16, 1, .3, 1) both; }
.lens i { width: 6px; height: 6px; border-radius: 50%; background: var(--lc); box-shadow: 0 0 8px var(--lc); }
.lens.low { border-style: dashed; }
.lens .dim { color: var(--ink-3); }
@keyframes lensin { from { opacity: 0; clip-path: inset(0 100% 0 0); } to { opacity: 1; clip-path: inset(0 0 0 0); } }
.say {
  position: absolute; z-index: 3; transform: translate(-50%, calc(-100% - 10px)); pointer-events: none; white-space: nowrap;
  background: rgb(var(--hi)); color: var(--paper); font-size: 12px; padding: 5px 10px; border-radius: 8px; transition: left .2s linear, top .2s linear;
}
/* 巡航时年份行星旁的标签：一根竖线挑出一个读数 */
.planet { position: absolute; z-index: 2; transform: translate(-50%, -100%); pointer-events: none; display: flex; flex-direction: column;
  align-items: center; gap: 2px; padding-bottom: 26px; white-space: nowrap; }
.planet::after { content: ""; position: absolute; bottom: 0; left: 50%; width: 1px; height: 22px; background: linear-gradient(rgba(var(--fg), .6), transparent); }
.planet b { font: 500 22px var(--mono); letter-spacing: .02em; text-shadow: 0 0 18px rgba(var(--bg), .9); }
.plabel {
  position: absolute; z-index: 3; transform: translate(-50%, calc(-100% - 14px)); max-width: 280px; pointer-events: none;
  font-size: 13px; color: var(--ink); background: rgba(var(--bg), .82); border: 1px solid rgba(var(--fg), .22); padding: 4px 10px; border-radius: 3px;
  backdrop-filter: blur(4px); animation: write .5s ease-out both;
}
@keyframes write { from { opacity: 0; transform: translate(-50%, calc(-100% - 6px)); } }

.bottom { left: 0; right: 0; bottom: 0; padding: 80px 44px 26px; text-align: center;
  background: linear-gradient(0deg, rgba(var(--bg), .92) 30%, rgba(var(--bg), 0)); }
.capline { min-height: 30px; }
.caption { margin: 0; font-size: clamp(16px, 1.6vw, 20px); font-weight: 430; color: var(--ink); }
.cap-enter-active, .quote-enter-active { transition: opacity .6s ease-out, transform .6s cubic-bezier(.16, 1, .3, 1), filter .6s; }
.cap-leave-active, .quote-leave-active { transition: opacity .25s; }
.cap-enter-from, .quote-enter-from { opacity: 0; transform: translateY(8px); filter: blur(4px); }
.cap-leave-to, .quote-leave-to { opacity: 0; }
.quote { max-width: 44em; margin: 8px auto 0; min-height: 70px; }
.quote p { margin: 0; font-size: 14px; color: var(--ink-2); line-height: 1.8; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.quote cite { font-style: normal; }
/* 时间轴：一根细线上六个刻度，读到哪个年份就点亮哪个 */
.axis { display: flex; margin: 16px auto 0; max-width: 860px; border-top: 1px solid var(--line); }
.axis span { position: relative; flex: 1; padding-top: 10px; font: 11px var(--mono); color: var(--ink-3); transition: color .4s; }
.axis i { position: absolute; left: 50%; top: -4px; width: 7px; height: 7px; margin-left: -3.5px; border-radius: 50%; background: var(--paper);
  border: 1px solid var(--ink-3); transition: background .4s, box-shadow .4s, border-color .4s; }
.axis span.lit { color: var(--ink-2); }
.axis span.lit i { background: var(--ink-2); border-color: var(--ink-2); }
.axis span.on { color: var(--ink); }
.axis span.on i { background: var(--ink); border-color: var(--ink); box-shadow: 0 0 0 5px rgba(var(--fg), .12), 0 0 12px var(--ink); }
.axis b { font-weight: 400; margin-left: 6px; color: var(--ink); }
.hint { margin: 14px 0 0; font-size: 11px; }

.fail { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; gap: 6px; }
.fail p { margin: 0; font-size: 18px; }
.small { font-size: 13px !important; }
.fail .btn { margin-top: 14px; }

@media (max-width: 820px) {
  .top { left: 18px; right: 18px; top: 66px; max-width: none; }
  .route { right: 18px; top: 26px; flex-direction: row; gap: 6px; }
  .route li { height: auto; grid-template-columns: 14px; }
  .route li::after, .route .nm, .route .tm { display: none; }
  .corner { display: none; }
  .bottom { padding: 60px 16px 16px; }
  .axis span { font-size: 10px; }
  .axis b { display: block; margin: 0; }
  .quote { min-height: 0; }
  .hint { display: none; }
}
</style>
