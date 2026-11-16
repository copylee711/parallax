<script setup lang="ts">
// 一句话结论：拆成"共识 / 核心分歧"两行，句式词变成等宽标签（lib/verdict.ts）。拆不出来就原样显示。
// size：sm 用在卡片和侧栏，lg 用在结论页大字（可打字吐出）。
import { computed } from 'vue'
import { splitVerdict } from '../lib/verdict'
import TypeText from './TypeText.vue'

const props = withDefaults(defineProps<{ text: string; size?: 'sm' | 'md' | 'lg'; typed?: boolean; delay?: number }>(), { size: 'sm', typed: false, delay: 0 })
const parts = computed(() => splitVerdict(props.text))
</script>

<template>
  <span v-if="parts" class="ol" :class="size">
    <span v-for="(p, i) in parts" :key="i" class="row" :class="p.key">
      <span v-if="p.tag" class="tag mono">{{ p.tag }}</span>
      <span class="txt"><TypeText v-if="typed" :text="p.text" :delay="delay + i * 900" :cps="22" :max-ms="1400" /><template v-else>{{ p.text }}</template></span>
    </span>
  </span>
  <span v-else class="ol plain" :class="size"><TypeText v-if="typed" :text="text" :delay="delay" :cps="26" /><template v-else>{{ text }}</template></span>
</template>

<style scoped>
.ol { display: flex; flex-direction: column; gap: .5em; }
.row { display: grid; grid-template-columns: auto 1fr; gap: .3em .8em; align-items: baseline; }
.tag { font-size: 10.5px; letter-spacing: .06em; padding: 1px 6px; border: 1px solid currentColor; border-radius: 2px; white-space: nowrap; line-height: 1.6; }
.consensus .tag { color: var(--sup-text); border-color: rgba(var(--sup-rgb), .5); }
.dispute .tag { color: var(--opp-text); border-color: rgba(var(--opp-rgb), .5); }
.note { grid-template-columns: 1fr; }
.txt { min-width: 0; }
.sm { font-size: 13.5px; line-height: 1.6; color: var(--ink-2); }
.md { font-size: 17px; line-height: 1.55; color: var(--ink-2); }
.lg { font-size: clamp(26px, 3.2vw, 46px); line-height: 1.25; font-weight: 420; color: var(--ink); gap: .55em; }
.lg .row { grid-template-columns: 1fr; gap: .25em; }
.lg .tag { justify-self: start; font-size: 12px; padding: 2px 8px; }
.plain.lg { display: block; }
</style>
