<script setup lang="ts">
// 视野「还有多少没看到」（03 §5.6）：横轴读过的回答数，纵轴发现的命题数。
// 未见观点估计（Chao1）依赖模型自报的丢弃数，实测几乎总顶到上限，暂不显示数字，只说检索是否饱和。
import { computed } from 'vue'
import type { Coverage } from '../api'

const props = defineProps<{ cov: Coverage; answers: number; found: number }>()
const W = 600, H = 200, X0 = 44, Y0 = 170
const pts = computed(() => {
  let a = 0, p = 0
  const out = [{ a: 0, p: 0 }]
  for (const r of props.cov.rounds) { a += r.new_answers; p += r.new_propositions; out.push({ a, p }) }
  return out
})
const maxA = computed(() => Math.max(1, ...pts.value.map(x => x.a)))
const maxP = computed(() => Math.max(1, ...pts.value.map(x => x.p)))
const sx = (a: number) => X0 + (a / maxA.value) * (W - X0 - 20)
const sy = (p: number) => Y0 - (p / maxP.value) * (Y0 - 20)
const d = computed(() => 'M' + pts.value.map(x => `${sx(x.a)},${sy(x.p)}`).join('L'))
</script>

<template>
  <section class="cov">
    <h2 class="section-title">还有多少没看到</h2>
    <div class="grid">
      <svg :viewBox="`0 0 ${W} ${H}`" role="img" aria-label="累计读过的回答数与发现的观点数">
        <line :x1="X0" :x2="W - 20" :y1="Y0" :y2="Y0" class="axis" />
        <line :x1="X0" :x2="X0" :y1="20" :y2="Y0" class="axis" />
        <path :d="d" class="curve" pathLength="1" />
        <circle v-for="(x, i) in pts" :key="i" :cx="sx(x.a)" :cy="sy(x.p)" r="2.5" class="pt" />
        <text :x="W - 20" :y="Y0 + 18" class="ax sans" text-anchor="end">读过的回答 {{ maxA }}</text>
        <text :x="X0 - 6" :y="26" class="ax sans" text-anchor="end">{{ maxP }}</text>
        <text :x="X0 + 6" :y="18" class="ax sans">发现的说法</text>
      </svg>
      <div class="txt">
        <p>读了 {{ answers }} 个相关回答，归纳出 {{ found }} 种说法。</p>
        <p v-if="cov.saturated" class="muted">曲线后段变平：再往下读，新说法越来越少，主要观点应该都看到了。</p>
        <p v-else class="muted">检索读到设定的数量上限就停了，可能还有没看到的说法。</p>
        <p class="faint sans small">共检索 {{ cov.searches_used }} 次。知乎搜索每次最多返回 10 条，我们按不同年份和问法分批去搜。</p>
      </div>
    </div>
  </section>
</template>

<style scoped>
.cov { margin-top: 72px; }
.grid { display: grid; grid-template-columns: 1.3fr 1fr; gap: 28px; align-items: center; }
@media (max-width: 720px) { .grid { grid-template-columns: 1fr; } }
svg { width: 100%; height: auto; display: block; }
.axis { stroke: var(--ink-3); stroke-width: 1; }
.curve { fill: none; stroke: var(--ink); stroke-width: 2; stroke-dasharray: 1; animation: draw 1.4s ease-out both; }
@keyframes draw { from { stroke-dashoffset: 1 } to { stroke-dashoffset: 0 } }
.pt { fill: var(--ink); }
.ax { font-size: 11px; fill: var(--ink-3); }
.txt p { margin: 0 0 8px; }
.small { font-size: 12px; }
</style>
