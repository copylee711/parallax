<script setup lang="ts">
// 快答结尾深研卡里的迷你星图（规格 07 §3 constellation）：这道题已有星图时，画出它的真实回答，按阵营上色，
// 在视口里时缓缓转动；离开视口或要求减少动效时停住。
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { drawStars, layoutStars, loadTopic, type MiniStar } from '../lib/miniStars'

const props = defineProps<{ topicId: string }>()
const canvas = ref<HTMLCanvasElement>()
const ready = ref(false)
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
let stars: MiniStar[] = []
let raf = 0, angle = 0.4, visible = false
let io: IntersectionObserver | null = null

function draw() {
  const c = canvas.value
  if (!c) return
  const w = c.clientWidth, h = c.clientHeight, dpr = Math.min(devicePixelRatio, 1.5)
  if (c.width !== Math.round(w * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr) }
  const g = c.getContext('2d')!
  g.setTransform(dpr, 0, 0, dpr, 0, 0)
  g.clearRect(0, 0, w, h)
  drawStars(g, stars, { cx: w / 2, cy: h / 2, unit: w / 13, angle, scale: 0.8 })
}
function loop() {
  angle += 0.003
  draw()
  raf = visible && !reduced ? requestAnimationFrame(loop) : 0
}

onMounted(async () => {
  const t = await loadTopic(props.topicId)
  if (!t || !canvas.value) return
  stars = layoutStars(t)
  ready.value = true
  draw()
  io = new IntersectionObserver(([e]) => {
    visible = e.isIntersecting
    if (visible && !raf && !reduced) raf = requestAnimationFrame(loop)
  })
  io.observe(canvas.value)
})
onBeforeUnmount(() => { cancelAnimationFrame(raf); io?.disconnect() })
</script>

<template>
  <canvas ref="canvas" class="mini" :class="{ ready }" aria-hidden="true" />
</template>

<style scoped>
.mini { display: block; width: 100%; height: 100%; opacity: 0; transition: opacity .8s; }
.mini.ready { opacity: 1; }
</style>
