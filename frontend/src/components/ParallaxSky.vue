<script setup lang="ts">
// 首页背景的星空：三层远近不同的星，随鼠标做视差位移（产品名的由来）。纯 Canvas 2D，不加载 three.js。
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { hash01 } from '../lib/geo'

const canvas = ref<HTMLCanvasElement>()
let raf = 0
let ro: ResizeObserver | null = null
const mouse = { x: 0, y: 0, tx: 0, ty: 0 }
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const STARS = Array.from({ length: 260 }, (_, i) => ({
  x: hash01('x' + i, 1), y: hash01('y' + i, 2), z: [0.25, 0.55, 1][i % 3],
  r: 0.4 + hash01('r' + i, 3) * 1.1, tw: hash01('t' + i, 4) * Math.PI * 2,
}))

function onMove(e: PointerEvent) {
  mouse.tx = e.clientX / innerWidth - 0.5
  mouse.ty = e.clientY / innerHeight - 0.5
}

onMounted(() => {
  const c = canvas.value!
  const g = c.getContext('2d')!
  const fit = () => {
    const dpr = Math.min(devicePixelRatio, 2)
    c.width = c.clientWidth * dpr; c.height = c.clientHeight * dpr
    g.setTransform(dpr, 0, 0, dpr, 0, 0)
  }
  ro = new ResizeObserver(fit)
  ro.observe(c)
  fit()
  window.addEventListener('pointermove', onMove)
  const draw = (now: number) => {
    raf = requestAnimationFrame(draw)
    mouse.x += (mouse.tx - mouse.x) * 0.05
    mouse.y += (mouse.ty - mouse.y) * 0.05
    const w = c.clientWidth, h = c.clientHeight
    g.clearRect(0, 0, w, h)
    for (const s of STARS) {
      const x = ((s.x * w - mouse.x * 60 * s.z) % w + w) % w
      const y = ((s.y * h - mouse.y * 40 * s.z) % h + h) % h
      const a = (0.25 + 0.55 * s.z) * (reduced ? 1 : 0.75 + 0.25 * Math.sin(now / 1400 + s.tw))
      g.fillStyle = `rgba(230,237,243,${a})`
      g.beginPath()
      g.arc(x, y, s.r * (0.6 + s.z * 0.6), 0, Math.PI * 2)
      g.fill()
    }
  }
  raf = requestAnimationFrame(draw)
})
onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
  ro?.disconnect()
  window.removeEventListener('pointermove', onMove)
})
</script>

<template>
  <canvas ref="canvas" class="sky" aria-hidden="true" />
</template>

<style scoped>
.sky { position: absolute; inset: 0; width: 100%; height: 100%; display: block; pointer-events: none; }
</style>
