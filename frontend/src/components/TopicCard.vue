<script setup lang="ts">
// 首页议题卡：一格一个议题，细线分隔；等宽标签写数字，正文是标题和一句话结论，底部是争议度刻度。
// 悬停时取回这个议题的真实数据，在卡片右侧画一张缓缓转动的迷你星图（每颗星是一个真实回答，按阵营上色）；
// 点击时镜头冲进这张星图、全屏跃迁，再换页（规格 05 §7）。
import { computed, onBeforeUnmount, ref } from 'vue'
import type { TopicItem } from '../api'
import { drawStars, layoutStars, loadTopic, type MiniStar } from '../lib/miniStars'
import { skyFocus, skyWarp } from '../lib/sky'
import { go } from '../router'
import OneLiner from './OneLiner.vue'
import { LENS, lensOf } from '../lib/lens'

// 卡片按"实际用哪个透镜画的"呈现（topic.lens / route.applied）：口碑卡是好评率刻度，争鸣卡是争议度刻度。
// 题型判断与实际画法不一致时（那个透镜还没接入），标签如实写"暂按争鸣"
const applied = computed(() => props.item.route?.applied ?? 'debate')
const detected = computed(() => lensOf(props.item.route))
const pending = computed(() => !!detected.value && props.item.route!.lens !== applied.value)
const FLIP: Record<string, string> = { came_true: '后来应验了', failed: '后来落空了', partly: '只应验了一半' }
const temp = computed(() => props.item.summary?.temperature ?? null)

const props = defineProps<{ item: TopicItem }>()
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches

const el = ref<HTMLElement>()
const canvas = ref<HTMLCanvasElement>()
const shown = ref(false)
const diving = ref(false)
let stars: MiniStar[] | null = null
let raf = 0, timer = 0, hovering = false, angle = 0.4

function draw() {
  const c = canvas.value
  if (!c || !stars) return
  const w = c.clientWidth, h = c.clientHeight, dpr = Math.min(devicePixelRatio, 2)
  if (c.width !== w * dpr) { c.width = w * dpr; c.height = h * dpr }
  const g = c.getContext('2d')!
  g.setTransform(dpr, 0, 0, dpr, 0, 0)
  g.clearRect(0, 0, w, h)
  drawStars(g, stars, { cx: w * 0.66, cy: h * 0.5, unit: w / 11, angle })
}
function loop() {
  raf = requestAnimationFrame(loop)
  if (!reduced) angle += 0.004
  draw()
  if (!hovering && !diving.value) cancelAnimationFrame(raf)
}

function enter() {
  hovering = true
  clearTimeout(timer)
  timer = window.setTimeout(async () => {
    const t = await loadTopic(props.item.topic_id)
    if (!t || !hovering) return
    stars ??= layoutStars(t)
    shown.value = true
    cancelAnimationFrame(raf)
    loop()
  }, 160)
}
function leave() { hovering = false; clearTimeout(timer); shown.value = false }

function spot(e: PointerEvent) {
  const r = el.value!.getBoundingClientRect()
  el.value!.style.setProperty('--mx', e.clientX - r.left + 'px')
  el.value!.style.setProperty('--my', e.clientY - r.top + 'px')
}

/** 冲进去：迷你星图放大、全屏跃迁，0.5 秒后换页 */
function open(e: MouseEvent) {
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
  e.preventDefault()
  if (diving.value) return
  diving.value = true
  if (stars) { shown.value = true; cancelAnimationFrame(raf); loop() }
  skyFocus(el.value ?? null)
  skyWarp()
  setTimeout(() => { skyFocus(null); go(`/t/${props.item.topic_id}`) }, reduced ? 0 : 520)
}
onBeforeUnmount(() => { cancelAnimationFrame(raf); clearTimeout(timer) })
</script>

<template>
  <a ref="el" class="tc" :class="{ shown, diving }" :href="`/t/${item.topic_id}`" @click="open" @pointermove="spot" @pointerenter="enter" @pointerleave="leave">
    <canvas ref="canvas" class="mini" aria-hidden="true" />
    <span class="head">
      <span class="label stat">{{ !item.summary ? item.topic_id : applied === 'review' ? `${item.summary.answer_count} answers · ${item.summary.proposition_count} aspects` : applied === 'guide' ? `${item.summary.answer_count} answers · ${item.summary.proposition_count} stars` : applied === 'pick' ? `${item.summary.answer_count} answers · ${item.summary.proposition_count} options` : `${item.summary.answer_count} answers · ${item.summary.consensus_count} common · ${item.summary.crux_count} faults` }}</span>
      <span v-if="detected" class="lens mono" :class="{ pending }" :style="{ '--lc': detected.color }"
            :title="pending ? `分类是${detected.name}，这种画法还在造，先按正反两方画（争鸣）` : '分类'"><i />{{ detected.name }}<template v-if="pending"> → {{ LENS.debate.name }}</template></span>
    </span>
    <span class="q">{{ item.question }}</span>
    <span v-if="item.headline" class="flip" :class="item.headline.verdict">
      <span class="mono">{{ item.headline.made_in }} · {{ item.headline.backers }} 个回答认为</span>
      {{ item.headline.claim }}——<b>{{ FLIP[item.headline.verdict] }}</b>
    </span>
    <OneLiner v-else-if="item.summary?.one_liner" class="one" :text="item.summary.one_liner" />
    <span v-if="applied === 'pick'" class="scale" :aria-label="`推荐里像带货的 ${Math.round((item.summary?.ad_share ?? 0) * 100)}%`">
      <span class="label">真心</span>
      <span class="track ad"><i :style="{ left: (item.summary?.ad_share ?? 0) * 100 + '%' }" /></span>
      <span class="label">带货</span>
    </span>
    <span v-else-if="applied === 'guide'" class="scale" aria-hidden="true">
      <span class="label">start</span>
      <span class="track route"><i v-for="k in Math.min(7, item.summary?.route_len ?? 0)" :key="k" :style="{ left: ((k - 1) / Math.max(1, Math.min(7, item.summary?.route_len ?? 1) - 1)) * 100 + '%' }" /></span>
      <span class="label">goal</span>
    </span>
    <span v-else-if="applied === 'review'" class="scale" :aria-label="`整体好评 ${temp == null ? '未知' : Math.round(temp * 100) + '%'}`">
      <span class="label">差评</span>
      <span class="track warm"><i v-if="temp != null" :style="{ left: temp * 100 + '%' }" /></span>
      <span class="label">好评</span>
    </span>
    <span v-else class="scale" :aria-label="`争议度 ${Math.round((item.summary?.controversy ?? 0) * 100)}%`">
      <span class="label">consensus</span>
      <span class="track"><i :style="{ left: (item.summary?.controversy ?? 0) * 100 + '%' }" /></span>
      <span class="label">dispute</span>
    </span>
  </a>
</template>

<style scoped>
.flip { position: relative; display: flex; flex-direction: column; gap: 3px; font-size: 14px; line-height: 1.6; color: var(--ink-2); }
.flip .mono { font-size: 11px; color: var(--ink-3); }
.flip b { font-weight: 500; color: var(--ink); }
.flip.came_true b { color: var(--sup); } .flip.failed b { color: var(--opp); } .flip.partly b { color: #e8c26a; }
.tc { position: relative; overflow: hidden; display: flex; flex-direction: column; gap: 10px; padding: 22px 22px 20px; text-decoration: none; color: var(--ink);
  border-right: 1px solid var(--line); border-bottom: 1px solid var(--line); transition: background .2s; background: rgba(var(--bg), .5); }
.tc > :not(.mini) { position: relative; z-index: 1; transition: opacity .3s, filter .3s; }
.tc::before { content: ""; position: absolute; inset: 0; pointer-events: none; opacity: 0; transition: opacity .35s;
  background: radial-gradient(320px circle at var(--mx, 50%) var(--my, 50%), rgba(var(--fg), .07), transparent 65%); }
.tc::after { content: ""; position: absolute; left: 0; top: -1px; height: 1px; width: 0; background: linear-gradient(90deg, transparent, var(--ink), transparent);
  transition: width .6s cubic-bezier(.16, 1, .3, 1); }
.tc:hover::before { opacity: 1; }
.tc:hover::after { width: 100%; }
.tc:hover .q { color: #fff; }
/* 迷你星图：在卡片右侧，往左渐隐，不挡字 */
.mini { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; pointer-events: none; transition: opacity .6s, transform .55s cubic-bezier(.6, 0, .9, .4), filter .55s;
  -webkit-mask-image: linear-gradient(90deg, transparent 15%, #000 60%); mask-image: linear-gradient(90deg, transparent 15%, #000 60%); }
.shown .mini { opacity: .85; }
.diving .mini { opacity: 1; transform: scale(3.2); transform-origin: 62% 46%; filter: blur(1px) brightness(1.4); }
.diving > :not(.mini) { opacity: 0; filter: blur(4px); }
.q { font-size: 18px; font-weight: 460; line-height: 1.45; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; transition: color .3s; }
.one { flex: 1; }
.scale { display: grid; grid-template-columns: auto 1fr auto; gap: 10px; align-items: center; margin-top: 4px; }
.track { position: relative; height: 1px; background: var(--line); }
.track i { position: absolute; top: -3px; width: 7px; height: 7px; border-radius: 50%; background: var(--ink); transform: translateX(-3px); transition: box-shadow .3s; }
.tc:hover .track i { box-shadow: 0 0 0 4px rgba(var(--fg), .12), 0 0 10px var(--ink); animation: ping 1.6s ease-out infinite; }
@keyframes ping { 70% { box-shadow: 0 0 0 9px rgba(var(--fg), 0), 0 0 10px var(--ink); } }
/* 统计行和题型标签同一行：标签靠右、不缩，统计行放不下就省略号 */
.head { display: flex; align-items: center; gap: 12px; min-width: 0; }
.head .stat { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tc .lens { flex: none; white-space: nowrap; display: inline-flex; align-items: center; gap: 6px; font-size: 10.5px; color: var(--lc); letter-spacing: .06em; }
.tc .lens i { width: 5px; height: 5px; border-radius: 50%; background: var(--lc); box-shadow: 0 0 6px var(--lc); }
.tc .lens.pending { opacity: .75; }
.track.warm { background: linear-gradient(90deg, rgba(var(--opp-rgb), .55), rgba(var(--amber-rgb), .4), rgba(var(--sup-rgb), .55)); }
.track.route { background: rgba(var(--camp-a-rgb), .45); }
.track.route i { background: var(--camp-a); }
.track.ad { background: linear-gradient(90deg, rgba(var(--sup-rgb), .5), rgba(var(--fg), .5)); }
</style>
