<script setup lang="ts">
// 统一的回答呈现：作者、认证、赞同、年份、摘录、原文链接（保留溯源参数，新标签页打开）。
import type { Answer } from '../api'
import { year } from '../api'

defineProps<{ a: Answer; compact?: boolean; tone?: 'sup' | 'opp' | '' }>()
</script>

<template>
  <a class="ans" :class="[tone, { compact }]" :href="a.url" target="_blank" rel="noopener">
    <span class="who sans">
      <b>{{ a.author || '匿名用户' }}</b>
      <span v-if="a.badge" class="badge">{{ a.badge }}</span>
      <span class="meta">{{ year(a.created_at) }} · 赞同 {{ a.votes }}</span>
    </span>
    <span class="ex">{{ a.excerpt }}</span>
    <span class="go sans">读原文 ↗</span>
  </a>
</template>

<style scoped>
.ans { display: block; text-decoration: none; color: var(--ink); padding: 10px 0 10px 10px; border-left: 2px solid var(--paper-2); margin: 6px 0; }
.ans.sup { border-left-color: var(--sup); }
.ans.opp { border-left-color: var(--opp); }
.who { display: flex; flex-wrap: wrap; gap: 6px; align-items: baseline; font-size: 13px; }
.badge { font-size: 11px; color: var(--ink-2); border: 1px solid var(--paper-2); padding: 0 5px; border-radius: 2px; max-width: 14em; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.meta { color: var(--ink-3); font-size: 12px; }
.ex { display: block; font-size: 13.5px; line-height: 1.75; color: var(--ink-2); margin-top: 3px; }
.compact .ex { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
.go { font-size: 12px; color: var(--ink-3); }
.ans:hover .go { color: var(--sup); }
.ans:hover b { text-decoration: underline; }
</style>
