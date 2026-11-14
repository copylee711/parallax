<script setup lang="ts">
// PROTOTYPE — 原型变体切换条。只在开发环境挂载（见 main.ts）。
import { onBeforeUnmount, onMounted } from 'vue'

const props = defineProps<{ variants: { key: string; name: string }[]; current: string }>()
const emit = defineEmits<{ change: [key: string] }>()

function step(d: number) {
  const i = props.variants.findIndex(v => v.key === props.current)
  const next = props.variants[(i + d + props.variants.length) % props.variants.length].key
  const url = new URL(location.href)
  url.searchParams.set('variant', next)
  history.replaceState(null, '', url)
  emit('change', next)
}
function onKey(e: KeyboardEvent) {
  const t = e.target as HTMLElement
  if (t.closest('input, textarea, [contenteditable]')) return
  if (e.key === 'ArrowLeft') step(-1)
  if (e.key === 'ArrowRight') step(1)
}
onMounted(() => addEventListener('keydown', onKey))
onBeforeUnmount(() => removeEventListener('keydown', onKey))
</script>

<template>
  <div class="proto-bar">
    <button @click="step(-1)">‹</button>
    <span>{{ current }} — {{ variants.find(v => v.key === current)?.name }}</span>
    <button @click="step(1)">›</button>
  </div>
</template>

<style scoped>
.proto-bar {
  position: fixed; left: 50%; bottom: 18px; transform: translateX(-50%); z-index: 9999;
  display: flex; align-items: center; gap: 12px; padding: 6px 10px;
  background: #111; color: #fff; border-radius: 999px; font: 13px/1 system-ui, sans-serif;
  box-shadow: 0 6px 24px rgba(0,0,0,.35);
}
button { all: unset; cursor: pointer; padding: 4px 10px; border-radius: 999px; font-size: 18px; }
button:hover { background: #333; }
</style>
