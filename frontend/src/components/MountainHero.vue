<script setup lang="ts">
// 首页主视觉（03 §3，画法 B）：远近几重墨色山形。最前一重随滚动或横向拖动，在"岭"（连绵）与"峰"（孤高）之间变形。
// 形状由两组预设参数插值得到，不上 3D。减少动效时固定在中间形态。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

const W = 1440, H = 560, N = 96
const m = ref(0.15) // 0 = 岭，1 = 峰
const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches

// 每重山：[底线高度, 岭形振幅, 峰形振幅, 峰位置, 相位, 变形系数]
const LAYERS = [
  [330, 30, 60, 0.30, 0.3, 0.25],
  [385, 42, 100, 0.74, 1.7, 0.4],
  [435, 54, 150, 0.40, 2.9, 0.6],
  [505, 64, 230, 0.60, 4.1, 1.0],
] as const

function ridgeY(u: number, amp: number, ph: number) {
  // 连绵的岭：几段起伏叠加
  return amp * (0.55 + 0.25 * Math.sin(u * 7.1 + ph) + 0.14 * Math.sin(u * 17.3 + ph * 2) + 0.06 * Math.sin(u * 41 + ph))
}
function peakY(u: number, amp: number, at: number, ph: number) {
  // 孤高的峰：主峰 + 侧峰 + 细碎岩纹
  const d = u - at
  return amp * (Math.exp(-(d * d) / 0.012) + 0.32 * Math.exp(-((d + 0.13) ** 2) / 0.006) + 0.22 * Math.exp(-((d - 0.17) ** 2) / 0.009))
    + 6 * Math.sin(u * 53 + ph)
}

const paths = computed(() => LAYERS.map(([base, ra, pa, at, ph, k], i) => {
  const t = Math.min(1, Math.max(0, m.value * k + (1 - k) * 0.35))
  const pts: string[] = []
  for (let j = 0; j <= N; j++) {
    const u = j / N
    const y = base - ((1 - t) * ridgeY(u, ra, ph) + t * peakY(u, pa, at, ph))
    pts.push(`${(u * W).toFixed(1)},${y.toFixed(1)}`)
  }
  return { i, edge: 'M' + pts.join('L'), fill: `M0,${H}L${pts.join('L')}L${W},${H}Z` }
}))

function onScroll() {
  if (reduced) return
  m.value = Math.min(1, 0.15 + window.scrollY / 520)
}
let dragX: number | null = null
function down(e: PointerEvent) { if (!reduced) dragX = e.clientX }
function move(e: PointerEvent) {
  if (dragX == null) return
  m.value = Math.min(1, Math.max(0, m.value + (e.clientX - dragX) / 500))
  dragX = e.clientX
}
function up() { dragX = null }
onMounted(() => {
  window.addEventListener('scroll', onScroll, { passive: true })
  window.addEventListener('pointerup', up)
})
onBeforeUnmount(() => {
  window.removeEventListener('scroll', onScroll)
  window.removeEventListener('pointerup', up)
})
const label = computed(() => (m.value < 0.5 ? '横看成岭' : '侧成峰'))
</script>

<template>
  <div class="hero-mtn" @pointerdown="down" @pointermove="move">
    <svg :viewBox="`0 0 ${W} ${H}`" preserveAspectRatio="xMidYMax slice" aria-hidden="true">
      <defs>
        <linearGradient v-for="p in paths" :id="'hm' + p.i" :key="p.i" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" :style="{ stopColor: 'var(--ink)', stopOpacity: 0.07 + p.i * 0.09 }" />
          <stop offset="0.6" :style="{ stopColor: 'var(--ink)', stopOpacity: 0.01 + p.i * 0.02 }" />
          <stop offset="1" :style="{ stopColor: 'var(--ink)', stopOpacity: 0 }" />
        </linearGradient>
        <filter id="hm-ink"><feGaussianBlur stdDeviation="0.7" /></filter>
      </defs>
      <g v-for="p in paths" :key="p.i" class="layer" :style="{ animationDelay: p.i * 180 + 'ms' }">
        <path :d="p.fill" :fill="`url(#hm${p.i})`" />
        <path :d="p.edge" class="edge" filter="url(#hm-ink)" :style="{ strokeOpacity: 0.2 + p.i * 0.22, strokeWidth: 0.8 + p.i * 0.45 }" />
      </g>
    </svg>
    <span class="hint sans" aria-hidden="true">{{ label }} · 左右拖动或往下滚</span>
  </div>
</template>

<style scoped>
.hero-mtn { position: absolute; inset: 0; overflow: hidden; touch-action: pan-y; cursor: ew-resize; z-index: 0; }
svg { position: absolute; left: 0; right: 0; bottom: 0; width: 100%; height: 100%; }
.layer { animation: rise 1.4s cubic-bezier(.2,.7,.2,1) both; }
@keyframes rise { from { opacity: 0; transform: translateY(30px); } }
.edge { fill: none; stroke: var(--ink); }
.hint { position: absolute; right: 24px; bottom: 14px; font-size: 12px; color: var(--ink-3); letter-spacing: .1em; }
</style>
