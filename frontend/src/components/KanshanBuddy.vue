<script setup lang="ts">
// 3D 刘看山小助手（规格 05 §5）：画布 + 气泡。three.js 按需加载，不进首屏主包；不支持 WebGL 时整块不显示。
import { onBeforeUnmount, onMounted, ref } from 'vue'
import type { Kanshan, Mood } from '../lib/kanshan'

const props = withDefaults(defineProps<{ width?: number; height?: number; greet?: string; side?: 'left' | 'right' }>(),
  { width: 170, height: 210, side: 'left' })
const canvas = ref<HTMLCanvasElement>()
const bubble = ref('')
const ok = ref(true)
let kan: Kanshan | null = null
let timer = 0
let queued: { text: string; mood: Mood } | null = null

function say(text: string, mood: Mood = 'point', ms = 4800) {
  if (!kan) { queued = { text, mood }; return }
  kan.setMood(mood)
  bubble.value = text
  clearTimeout(timer)
  if (ms > 0) timer = window.setTimeout(() => { bubble.value = '' }, ms)
}
function mood(m: Mood) { if (kan) kan.setMood(m) }
defineExpose({ say, mood })

onMounted(async () => {
  try {
    const { Kanshan } = await import('../lib/kanshan')
    if (!canvas.value) return
    kan = new Kanshan(canvas.value)
    if (queued) say(queued.text, queued.mood)
    else if (props.greet) say(props.greet, 'wave', 6000)
  } catch {
    ok.value = false
  }
})
onBeforeUnmount(() => { clearTimeout(timer); kan?.dispose() })

function poke() { say('我是刘看山，今天当观星员。', 'wave', 3200) }
</script>

<template>
  <div v-if="ok" class="buddy" :class="side">
    <transition name="bub"><div v-if="bubble" class="bubble" aria-live="polite">{{ bubble }}</div></transition>
    <canvas ref="canvas" class="kc" :style="{ width: width + 'px', height: height + 'px' }" title="刘看山" @click="poke" />
  </div>
</template>

<style scoped>
.buddy { display: flex; align-items: flex-end; gap: 0; pointer-events: none; }
.buddy.right { flex-direction: row-reverse; }
.kc { pointer-events: auto; cursor: pointer; display: block; }
.bubble {
  pointer-events: auto; max-width: 240px; margin-bottom: 62%; padding: 10px 14px; font-size: 13px; line-height: 1.7;
  background: #f0f6fc; color: #0a0c10; border-radius: 10px 10px 2px 10px; margin-right: -18px;
}
.right .bubble { border-radius: 10px 10px 10px 2px; margin-right: 0; margin-left: -18px; }
.bub-enter-active, .bub-leave-active { transition: opacity .3s, transform .3s; }
.bub-enter-from, .bub-leave-to { opacity: 0; transform: translateY(6px); }
</style>
