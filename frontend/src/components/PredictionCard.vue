<script setup lang="ts">
// 预测翻牌（规格 03 §5.5）：牌面是"{时期}，{N} 个回答认为：{claim}"；点击翻面，显示结论、依据、证据链接、当年的代表回答。
// 证据都是预测时期之后发布的全网网页（02 §H），结论已经人工核对过才上线。
import { computed, ref } from 'vue'
import type { Prediction, Topic } from '../api'

const props = defineProps<{ p: Prediction; topic: Topic; compact?: boolean }>()
const flipped = ref(false)

const VERDICT: Record<string, { text: string; tone: string }> = {
  came_true: { text: '后来应验了', tone: 'yes' },
  failed: { text: '后来落空了', tone: 'no' },
  partly: { text: '只应验了一半', tone: 'half' },
  pending: { text: '时候未到', tone: 'wait' },
  undetermined: { text: '查不清', tone: 'wait' },
}
const v = computed(() => VERDICT[props.p.verdict] ?? VERDICT.undetermined)
const backers = computed(() => props.p.answers.map(id => props.topic.answers.find(a => a.id === id)).filter(Boolean).slice(0, 2))
const day = (ts?: number) => (ts ? new Date(ts * 1000).toLocaleDateString('zh-CN', { year: 'numeric', month: 'short' }) : '')
</script>

<template>
  <div class="pc" :class="[v.tone, { flipped, compact }]">
    <button type="button" class="face" :aria-expanded="flipped" @click="flipped = !flipped">
      <span class="mono when">{{ p.made_in }} · {{ p.backers }} 个回答认为</span>
      <span class="claim">{{ p.claim }}</span>
      <span class="tag mono"><i />{{ flipped ? v.text : '翻开看结果' }}</span>
    </button>
    <div v-if="flipped" class="back">
      <p class="note">{{ p.note.replace(/\[e\d+\]/g, '') }}</p>
      <div v-if="p.evidence.length" class="ev">
        <span class="mono lab">事后证据</span>
        <a v-for="e in p.evidence" :key="e.url" :href="e.url" target="_blank" rel="noopener">
          <span class="mono host">{{ e.host }}<template v-if="e.published_at"> · {{ day(e.published_at) }}</template></span>
          <span class="t">{{ e.title }}</span>
        </a>
      </div>
      <div v-if="backers.length && !compact" class="ev">
        <span class="mono lab">当年的回答</span>
        <a v-for="a in backers" :key="a!.id" :href="a!.url" target="_blank" rel="noopener">
          <span class="mono host">{{ a!.author || '匿名' }} · {{ new Date(a!.created_at * 1000).getFullYear() }}</span>
          <span class="t">{{ a!.excerpt }}</span>
        </a>
      </div>
    </div>
  </div>
</template>

<style scoped>
.pc { --vc: var(--ink-3); border: 1px solid var(--line); border-radius: 10px; overflow: hidden; transition: border-color .3s;
  background: rgba(var(--hi), .02); }
.pc.yes { --vc: var(--sup, #6fcf97); } .pc.no { --vc: var(--opp, #eb7a6f); } .pc.half { --vc: #e8c26a; }
.pc.flipped { border-color: color-mix(in srgb, var(--vc) 55%, transparent); }
.face { all: unset; box-sizing: border-box; cursor: pointer; display: flex; flex-direction: column; gap: 6px; width: 100%; padding: 14px 16px; }
.face:focus-visible { outline: 1px solid var(--ink-2); outline-offset: -3px; }
.when { font-size: 11px; color: var(--ink-3); }
.claim { font-size: 16px; color: var(--ink); line-height: 1.5; }
.compact .claim { font-size: 14px; }
.tag { display: inline-flex; align-items: center; gap: 6px; font-size: 11.5px; color: var(--ink-3); }
.flipped .tag { color: var(--vc); font-size: 13px; }
.tag i { width: 6px; height: 6px; border-radius: 50%; background: currentColor; box-shadow: 0 0 8px currentColor; }
.back { padding: 0 16px 14px; animation: flip-in .5s cubic-bezier(.16, 1, .3, 1) both; transform-origin: top; }
@keyframes flip-in { from { opacity: 0; transform: rotateX(-35deg); } }
@media (prefers-reduced-motion: reduce) { .back { animation: none; } }
.note { margin: 0 0 10px; font-size: 13.5px; line-height: 1.7; color: var(--ink-2); }
.ev { display: flex; flex-direction: column; gap: 6px; margin-top: 8px; }
.lab { font-size: 10.5px; color: var(--ink-3); }
.ev a { display: flex; flex-direction: column; gap: 1px; text-decoration: none; padding: 6px 8px; margin: 0 -8px; border-radius: 6px; }
.ev a:hover { background: rgba(var(--hi), .05); }
.host { font-size: 10.5px; color: var(--ink-3); }
.ev .t { font-size: 13px; color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
