<script setup lang="ts">
// 新手教程（规格 05 §5.2）：页面压暗，当前讲的元素挖出亮框，旁边一张通讯样式卡片写着刘看山这一步的话。
// 刘看山的动作由外面根据 mood 事件去换；这里只管框、卡片、滚动和键盘。
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import type { Mood } from '../lib/kanshan'
import TypeText from './TypeText.vue'

export interface TourStep {
  /** 依次尝试的选择器，取第一个看得见的（手机上刘看山不显示，就退到大标题） */
  sel: string[]
  text: string
  mood: Mood
  /** 主视觉里的步骤滚回顶部，其余滚到元素居中 */
  top?: boolean
}
const props = defineProps<{ steps: TourStep[] }>()
const emit = defineEmits<{ mood: [Mood]; close: [] }>()

const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const idx = ref(0)
const box = ref<{ l: number; t: number; w: number; h: number } | null>(null)
const cardPos = ref({ x: 0, y: 0 })
const card = ref<HTMLElement>()
const nextBtn = ref<HTMLButtonElement>()
let target: HTMLElement | null = null
let raf = 0

const step = computed(() => props.steps[idx.value])
const last = computed(() => idx.value === props.steps.length - 1)

function find(s: TourStep): HTMLElement | null {
  for (const q of s.sel) {
    const el = document.querySelector<HTMLElement>(q)
    if (el) { const r = el.getBoundingClientRect(); if (r.width > 0 && r.height > 0) return el }
  }
  return null
}

/** 跳到第 i 步；目标找不到就沿着方向继续找，走出范围就结束 */
function goTo(i: number, dir = 1) {
  while (i >= 0 && i < props.steps.length && !find(props.steps[i])) i += dir
  if (i < 0) i = idx.value
  if (i >= props.steps.length) { emit('close'); return }
  idx.value = i
  const s = props.steps[i]
  target = find(s)
  const behavior: ScrollBehavior = reduced ? 'auto' : 'smooth'
  if (s.top) scrollTo({ top: 0, behavior })
  else target?.scrollIntoView({ block: 'center', behavior })
  emit('mood', s.mood)
  nextTick(() => nextBtn.value?.focus({ preventScroll: true }))
}

// 每帧量一次：滚动、主视觉视差、窗口缩放都会让目标移动
function frame() {
  raf = requestAnimationFrame(frame)
  if (!target) return
  const r = target.getBoundingClientRect()
  const pad = 8
  const b = { l: r.left - pad, t: r.top - pad, w: r.width + pad * 2, h: r.height + pad * 2 }
  box.value = b
  const cw = card.value?.offsetWidth ?? 320, ch = card.value?.offsetHeight ?? 150
  const gap = 18, m = 12
  let x: number, y: number
  // 窄的目标（刘看山、按钮组）旁边放得下就放旁边，否则放下面，下面放不下放上面
  if (b.w < 420 && b.l - gap - cw > m) { x = b.l - gap - cw; y = b.t + b.h / 2 - ch / 2 }
  else if (b.w < 420 && b.l + b.w + gap + cw < innerWidth - m) { x = b.l + b.w + gap; y = b.t + b.h / 2 - ch / 2 }
  else {
    x = b.l
    y = b.t + b.h + gap + ch < innerHeight - m ? b.t + b.h + gap : b.t - gap - ch
  }
  cardPos.value = { x: Math.max(m, Math.min(innerWidth - cw - m, x)), y: Math.max(m + 57, Math.min(innerHeight - ch - m, y)) }
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') { e.preventDefault(); emit('close') }
  else if (e.key === 'ArrowRight') { e.preventDefault(); goTo(idx.value + 1) }
  else if (e.key === 'ArrowLeft') { e.preventDefault(); goTo(idx.value - 1, -1) }
}

onMounted(() => {
  addEventListener('keydown', onKey)
  goTo(0)
  frame()
})
onBeforeUnmount(() => { removeEventListener('keydown', onKey); cancelAnimationFrame(raf) })
</script>

<template>
  <div class="tour" :class="{ reduced }">
    <!-- 整屏挡住点击；亮框用一圈超大阴影把框外压暗 -->
    <div class="shield" />
    <div v-if="box" class="hole" :style="{ left: box.l + 'px', top: box.t + 'px', width: box.w + 'px', height: box.h + 'px' }" />
    <div ref="card" class="card" role="dialog" aria-modal="true" aria-label="新手教程"
         :style="{ transform: `translate(${cardPos.x}px, ${cardPos.y}px)` }">
      <div class="head mono"><span>kanshan ›</span><span class="n">{{ idx + 1 }} / {{ steps.length }}</span></div>
      <p class="say" aria-live="polite"><TypeText :key="idx" :text="step.text" :cps="40" :max-ms="1200" /></p>
      <div class="dots" aria-hidden="true"><i v-for="(_, i) in steps" :key="i" :class="{ on: i === idx, past: i < idx }" /></div>
      <div class="acts">
        <button v-if="!last" type="button" class="skip mono" @click="emit('close')">跳过</button>
        <span class="sp" />
        <button v-if="idx > 0" type="button" class="btn ghost" @click="goTo(idx - 1, -1)">上一步</button>
        <button ref="nextBtn" type="button" class="btn next" @click="goTo(idx + 1)">{{ last ? '开始探索' : '下一步' }}</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tour { position: fixed; inset: 0; z-index: 80; }
.shield { position: absolute; inset: 0; }
.hole { position: fixed; border-radius: 8px; pointer-events: none;
  box-shadow: 0 0 0 200vmax rgba(var(--bg), .74), 0 0 0 1px rgba(var(--fg), .35), 0 0 32px rgba(var(--camp-a-rgb), .18);
  transition: left .45s cubic-bezier(.2, .7, .2, 1), top .45s cubic-bezier(.2, .7, .2, 1), width .45s cubic-bezier(.2, .7, .2, 1), height .45s cubic-bezier(.2, .7, .2, 1); }
.card { position: fixed; left: 0; top: 0; width: min(340px, calc(100vw - 24px)); padding: 12px 16px 12px; color: var(--ink);
  background: rgba(var(--bg2), .92); border: 1px solid rgba(var(--fg), .18); border-radius: 6px;
  backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px); box-shadow: 0 10px 40px rgba(0, 0, 0, .35), 0 0 24px rgba(var(--camp-a-rgb), .08);
  transition: transform .45s cubic-bezier(.2, .7, .2, 1); animation: card-in .4s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes card-in { from { opacity: 0; scale: .96; } }
.reduced .hole, .reduced .card { transition: none; animation: none; }
.head { display: flex; justify-content: space-between; font-size: 11px; color: var(--ink-3); margin-bottom: 4px; }
.say { margin: 0 0 12px; font-size: 14px; line-height: 1.75; min-height: 3.5em; }
.dots { display: flex; gap: 5px; margin-bottom: 12px; }
.dots i { width: 14px; height: 2px; border-radius: 1px; background: rgba(var(--fg), .15); transition: background .3s; }
.dots i.past { background: rgba(var(--fg), .4); }
.dots i.on { background: var(--camp-a); }
.acts { display: flex; align-items: center; gap: 8px; }
.sp { flex: 1; }
.skip { all: unset; cursor: pointer; font-size: 12px; color: var(--ink-3); }
.skip:hover { color: var(--ink); }
.skip:focus-visible { outline: 1px solid var(--ink-2); outline-offset: 2px; }
.acts .btn { padding: 6px 14px; font-size: 13px; }
.ghost { background: transparent; color: var(--ink-2); border-color: var(--line); }
</style>
