<script setup lang="ts">
// 首页议题卡（03 §3）：标题、争议度刻度条、三个数字、一句话。
import type { TopicItem } from '../api'
import { linkClick } from '../router'

defineProps<{ item: TopicItem }>()
</script>

<template>
  <a class="tc card" :href="`/t/${item.topic_id}`" @click="linkClick($event, `/t/${item.topic_id}`)">
    <span class="q">{{ item.question }}</span>
    <span class="scale sans" :aria-label="`争议度 ${Math.round((item.summary?.controversy ?? 0) * 100)}%`">
      <span class="end">共识多</span>
      <span class="track"><i :style="{ left: (item.summary?.controversy ?? 0) * 100 + '%' }" /></span>
      <span class="end">分歧大</span>
    </span>
    <span v-if="item.summary" class="n sans">共识 {{ item.summary.consensus_count }} · 分歧 {{ item.summary.crux_count }} · 回答 {{ item.summary.answer_count }}</span>
    <span v-if="item.summary?.one_liner" class="one">{{ item.summary.one_liner }}</span>
  </a>
</template>

<style scoped>
.tc { display: flex; flex-direction: column; gap: 10px; padding: 18px 18px 16px; text-decoration: none; color: var(--ink); transition: transform .15s, border-color .15s; }
.tc:hover { transform: translateY(-2px); border-color: var(--ink-3); }
.q { font-size: 17px; font-weight: 600; line-height: 1.5; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.scale { display: grid; grid-template-columns: auto 1fr auto; gap: 8px; align-items: center; font-size: 11px; color: var(--ink-3); }
.track { position: relative; height: 2px; background: linear-gradient(90deg, var(--sup), var(--paper-2) 50%, var(--opp)); }
.track i { position: absolute; top: -4px; width: 2px; height: 10px; background: var(--ink); transform: translateX(-1px); }
.n { font-size: 12px; color: var(--ink-2); }
.one { font-size: 14px; color: var(--ink-2); line-height: 1.65; }
</style>
