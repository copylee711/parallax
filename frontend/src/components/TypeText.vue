<script setup lang="ts">
// 终端式打字（规格 05 §4）：文字逐个吐出，最前面两三个字先是乱码再落定，打字时有闪烁光标。
// 先用隐形的全文占好位置，打字过程中排版不跳。run 为 false 时什么都不显示；减少动效时直接出全文。
import { onBeforeUnmount, ref, watch } from 'vue'

const props = withDefaults(defineProps<{ text: string; run?: boolean; cps?: number; maxMs?: number; delay?: number }>(),
  { run: true, cps: 36, maxMs: 1500, delay: 0 })
const emit = defineEmits<{ done: [] }>()

const GLYPHS = '01<>/\\|_=+*#%&@$ABCDEFXZ░▒▓█'
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const shown = ref('')
const typing = ref(false)
let raf = 0

function play() {
  cancelAnimationFrame(raf)
  const text = props.text
  if (!props.run) { shown.value = ''; typing.value = false; return }
  if (reduced || !text) { shown.value = text; typing.value = false; emit('done'); return }
  const start = performance.now() + props.delay
  const dur = Math.min(props.maxMs, (text.length / props.cps) * 1000)
  typing.value = true
  shown.value = ''
  const step = (now: number) => {
    const p = Math.max(0, Math.min(1, (now - start) / dur))
    const k = Math.floor(p * text.length)
    if (p >= 1) { shown.value = text; typing.value = false; emit('done'); return }
    let tail = ''
    for (let j = 0; j < Math.min(3, text.length - k); j++) tail += GLYPHS[Math.floor(Math.random() * GLYPHS.length)]
    shown.value = text.slice(0, k) + (now >= start ? tail : '')
    raf = requestAnimationFrame(step)
  }
  raf = requestAnimationFrame(step)
}
watch(() => [props.text, props.run], play, { immediate: true })
onBeforeUnmount(() => cancelAnimationFrame(raf))
</script>

<template>
  <span class="tt" :aria-label="text"><span class="ghost" aria-hidden="true">{{ text }}</span><span class="live" aria-hidden="true">{{ shown }}<i v-if="typing" class="caret" /></span></span>
</template>

<style scoped>
.tt { display: inline-grid; vertical-align: top; }
.ghost, .live { grid-area: 1 / 1; }
.ghost { visibility: hidden; }
.caret { display: inline-block; width: .5em; height: 1em; margin-left: 2px; vertical-align: -.12em; background: currentColor; opacity: .85;
  animation: caret .5s steps(1) infinite; }
@keyframes caret { 50% { opacity: 0; } }
</style>
