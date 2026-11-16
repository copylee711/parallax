<script setup lang="ts">
// 3D 刘看山小助手（规格 05 §5）：画布 + 气泡。three.js 按需加载，不进首屏主包；不支持 WebGL 时整块不显示。
import { onBeforeUnmount, onMounted, ref } from 'vue'
import type { Kanshan, Mood } from '../lib/kanshan'

// showBubble 为 false 时不画气泡，台词交给外面显示（结果页把它放进底部字幕，免得挡住星图）
const props = withDefaults(defineProps<{ width?: number; height?: number; greet?: string; side?: 'left' | 'right'; showBubble?: boolean }>(),
  { width: 170, height: 210, side: 'left', showBubble: true })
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
const emit = defineEmits<{ poke: [] }>()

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

function poke() { say('我是刘看山，这趟星际巡航的领航员。', 'wave', 3200); emit('poke') }
</script>

<template>
  <div v-if="ok" class="buddy" :class="side" :style="{ '--w': width + 'px', '--h': height + 'px' }">
    <transition name="bub"><div v-if="bubble && showBubble" class="bubble" aria-live="polite">{{ bubble }}</div></transition>
    <canvas ref="canvas" class="kc" :style="{ width: width + 'px', height: height + 'px' }" title="刘看山" @click="poke" />
  </div>
</template>

<style scoped>
.buddy { position: relative; width: var(--w); pointer-events: none; }
/* 气泡绝对定位、不占位：容器始终只有画布大小。气泡在文档流里时，每换一句话容器宽高就变，挂在容器上的首页星球会跟着跳 */
.kc { pointer-events: auto; cursor: pointer; display: block; }
.bubble {
  pointer-events: auto; position: absolute; bottom: calc(var(--h) * .74); width: max-content; max-width: 250px; padding: 10px 14px 11px; z-index: 1; font-size: 13px; line-height: 1.7; color: var(--ink);
  background: rgba(var(--bg2), .78); border: 1px solid rgba(var(--fg), .16); border-radius: 4px;
  backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px); box-shadow: 0 0 24px rgba(var(--camp-a-rgb), .06);
}
/* 气泡贴近刘看山的头：右边缘压进画布 30%（画布左右两侧本来就是空的），底边在头顶附近，长句往上长 */
.buddy:not(.right) .bubble { right: calc(var(--w) * .7); }
.right .bubble { left: calc(var(--w) * .7); }
/* 通讯样式：等宽小标题 + 一个指向刘看山的小折角 */
.bubble::before { content: "kanshan ›"; display: block; font: 11px var(--mono); color: var(--ink-3); margin-bottom: 2px; }
.bubble::after { content: ""; position: absolute; right: -24px; top: calc(50% - 3px); width: 24px; height: 6px;
  background: radial-gradient(circle at calc(100% - 3px) 50%, rgba(var(--fg), .75) 0 2px, transparent 2.6px),
    linear-gradient(rgba(var(--fg), .3), rgba(var(--fg), .3)) no-repeat 0 50% / calc(100% - 5px) 1px; }
.right .bubble::after { right: auto; left: -24px; transform: scaleX(-1); }
.bub-enter-active, .bub-leave-active { transition: opacity .3s, transform .3s; }
.bub-enter-from, .bub-leave-to { opacity: 0; transform: translateY(6px); }
</style>
