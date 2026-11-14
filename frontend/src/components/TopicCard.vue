<script setup lang="ts">
// 首页议题卡：一格一个议题，细线分隔；等宽标签写数字，正文是标题和一句话结论，底部是争议度刻度。
import type { TopicItem } from '../api'
import { linkClick } from '../router'

defineProps<{ item: TopicItem }>()
</script>

<template>
  <a class="tc" :href="`/t/${item.topic_id}`" @click="linkClick($event, `/t/${item.topic_id}`)">
    <span class="label">{{ item.summary ? `${item.summary.answer_count} answers · ${item.summary.consensus_count} common · ${item.summary.crux_count} fault lines` : item.topic_id }}</span>
    <span class="q">{{ item.question }}</span>
    <span v-if="item.summary?.one_liner" class="one">{{ item.summary.one_liner }}</span>
    <span class="scale" :aria-label="`争议度 ${Math.round((item.summary?.controversy ?? 0) * 100)}%`">
      <span class="label">consensus</span>
      <span class="track"><i :style="{ left: (item.summary?.controversy ?? 0) * 100 + '%' }" /></span>
      <span class="label">dispute</span>
    </span>
  </a>
</template>

<style scoped>
.tc { display: flex; flex-direction: column; gap: 10px; padding: 22px 22px 20px; text-decoration: none; color: var(--ink);
  border-right: 1px solid var(--line); border-bottom: 1px solid var(--line); transition: background .2s; }
.tc:hover { background: rgba(240, 246, 252, .03); }
.q { font-size: 18px; font-weight: 460; line-height: 1.45; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.one { font-size: 14px; color: var(--ink-2); line-height: 1.65; flex: 1; }
.scale { display: grid; grid-template-columns: auto 1fr auto; gap: 10px; align-items: center; margin-top: 4px; }
.track { position: relative; height: 1px; background: var(--line); }
.track i { position: absolute; top: -3px; width: 7px; height: 7px; border-radius: 50%; background: var(--ink); transform: translateX(-3px); }
</style>
