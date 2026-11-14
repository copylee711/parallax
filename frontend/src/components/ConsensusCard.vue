<script setup lang="ts">
// 共识卡（03 §5.3）：命题、各阵营支持率并排条、"N 个回答这么说"。
import type { Proposition } from '../api'
import { pct, TYPE_LABEL } from '../api'
import type { CampView } from '../lib/geo'
import { campRate, shape } from '../lib/geo'

defineProps<{ p: Proposition; camps: CampView[] }>()
defineEmits<{ select: [id: string] }>()
</script>

<template>
  <button class="cons card" @click="$emit('select', p.id)">
    <span class="type sans">
      <svg width="12" height="12" aria-hidden="true"><path :d="shape(p.type, 6, 6, 4)" /></svg>{{ TYPE_LABEL[p.type] }}
    </span>
    <span class="text">{{ p.text }}</span>
    <span class="bars sans">
      <span v-for="c in camps" :key="c.id" class="row">
        <span class="name">{{ c.label }}</span>
        <span class="track"><span class="fill" :style="{ width: pct(campRate(p, c.id) ?? 0) }" /></span>
        <span class="v">{{ pct(campRate(p, c.id)) }}</span>
      </span>
    </span>
    <span class="foot sans">{{ p.support }} 个回答这么说 · 看代表回答 →</span>
  </button>
</template>

<style scoped>
.cons { all: unset; box-sizing: border-box; cursor: pointer; display: flex; flex-direction: column; gap: 10px; padding: 18px 18px 14px;
  background: var(--card); border: 1px solid var(--paper-2); border-radius: 4px; box-shadow: var(--shadow); transition: transform .15s, border-color .15s; }
.cons:hover { transform: translateY(-2px); border-color: var(--ink-3); }
.cons:focus-visible { outline: 2px solid var(--sup); outline-offset: 2px; }
.type { font-size: 11px; color: var(--ink-3); display: inline-flex; gap: 5px; align-items: center; letter-spacing: .1em; }
.type path { fill: var(--ink); }
.text { font-size: 16.5px; line-height: 1.6; }
.bars { display: grid; gap: 4px; }
.row { display: grid; grid-template-columns: 6.5em 1fr 3em; align-items: center; gap: 8px; font-size: 12px; color: var(--ink-2); }
.name { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.track { height: 6px; background: var(--paper-2); border-radius: 3px; overflow: hidden; }
.fill { display: block; height: 100%; background: var(--sup); }
.v { text-align: right; }
.foot { font-size: 12px; color: var(--ink-3); }
.cons:hover .foot { color: var(--sup); }
</style>
