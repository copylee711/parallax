<script setup lang="ts">
// 分歧卡（03 §5.4）：标题是疑问句；两栏对应两方，各写立场、最强论证与代表回答；底部按类型给查证条或说明。
import { computed, ref } from 'vue'
import type { Crux, Topic } from '../api'
import { pct, TYPE_LABEL } from '../api'
import { campRate, orderedCamps } from '../lib/geo'
import AnswerCard from './AnswerCard.vue'

const props = defineProps<{ c: Crux; topic: Topic; index: number }>()
defineEmits<{ select: [id: string] }>()

const p = computed(() => props.topic.propositions.find(x => x.id === props.c.proposition)!)
const order = computed(() => orderedCamps(props.topic).map(c => c.id))
const sides = computed(() => [...props.c.sides].sort((a, b) => order.value.indexOf(a.camp) - order.value.indexOf(b.camp)))
const camp = (id: string) => props.topic.camps.find(c => c.id === id)
const open = ref(false)
const answer = (id: string) => props.topic.answers.find(a => a.id === id)

const VERDICT: Record<string, string> = {
  support: '证据支持「认同」一方', oppose: '证据支持「不认同」一方', leans_support: '证据倾向「认同」一方',
  leans_oppose: '证据倾向「不认同」一方', mixed: '证据相互矛盾', undetermined: '没查到足够的证据',
}
</script>

<template>
  <article class="crux card">
    <header>
      <span class="no sans">分歧 {{ index + 1 }}</span>
      <span class="kind sans" :class="c.kind">{{ TYPE_LABEL[c.kind] }}</span>
      <h3><button class="q" @click="$emit('select', c.proposition)">{{ c.question }}</button></h3>
      <p class="prop sans">命题：{{ p.text }}</p>
    </header>
    <div class="cols">
      <section v-for="s in sides" :key="s.camp" class="side" :class="s.stance">
        <div class="who sans">
          <b>{{ camp(s.camp)?.label }}</b>
          <span class="st">{{ s.stance === 'support' ? '认同' : '不认同' }}</span>
          <span class="rate">支持率 {{ pct(campRate(p, s.camp)) }}</span>
        </div>
        <p v-if="s.argument" class="arg">{{ s.argument }}</p>
        <p v-else class="arg faint">论证整理中…</p>
        <Transition name="unfold">
          <div v-if="open">
            <AnswerCard v-for="a in s.answers.slice(0, 3).map(answer).filter(x => !!x)" :key="a!.id" :a="a!" compact
                        :tone="s.stance === 'support' ? 'sup' : 'opp'" />
          </div>
        </Transition>
      </section>
    </div>
    <button class="more sans" @click="open = !open">{{ open ? '收起代表回答' : '看双方的代表回答' }}</button>
    <footer class="sans">
      <template v-if="c.kind === 'fact'">
        <template v-if="c.check">
          <b>查证：{{ VERDICT[c.check.verdict] ?? c.check.verdict }}</b> {{ c.check.note }}
          <a v-for="s in c.check.sources" :key="s.url" :href="s.url" target="_blank" rel="noopener" class="src">{{ s.host }} ↗</a>
        </template>
        <template v-else>这是事实之争，可以查证。查证功能还在接入中。</template>
      </template>
      <template v-else-if="c.kind === 'value'">这是取舍不同，不是谁对谁错。</template>
      <template v-else-if="c.kind === 'prediction'">这是对未来的判断，要等时间来检验。</template>
      <template v-else>这是对概念的理解不同，先对齐说的是不是同一件事。</template>
    </footer>
  </article>
</template>

<style scoped>
.crux { padding: 22px 24px 0; overflow: hidden; }
header { position: relative; }
.no { font-size: 12px; color: var(--ink-3); letter-spacing: .15em; }
.kind { font-size: 11px; margin-left: 8px; padding: 1px 7px; border: 1px solid var(--ink-3); border-radius: 2px; color: var(--ink-2); }
h3 { margin: 6px 0 2px; font-size: 21px; }
.q { all: unset; cursor: pointer; }
.q:hover { text-decoration: underline; text-underline-offset: 4px; }
.q:focus-visible { outline: 2px solid var(--sup); }
.prop { font-size: 12px; color: var(--ink-3); margin: 0 0 14px; }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 0; border-top: 1px solid var(--paper-2); }
@media (max-width: 720px) { .cols { grid-template-columns: 1fr; } }
.side { padding: 14px 16px 10px; }
.side + .side { border-left: 1px solid var(--paper-2); }
@media (max-width: 720px) { .side + .side { border-left: 0; border-top: 1px solid var(--paper-2); } }
.side.support { background: linear-gradient(var(--sup-soft), transparent 70%); }
.side.oppose { background: linear-gradient(var(--opp-soft), transparent 70%); }
.who { display: flex; gap: 8px; align-items: baseline; font-size: 14px; flex-wrap: wrap; }
.st { font-size: 12px; padding: 0 6px; border-radius: 2px; color: var(--card); }
.support .st { background: var(--sup); } .oppose .st { background: var(--opp); }
.rate { font-size: 12px; color: var(--ink-3); }
.arg { font-size: 15px; line-height: 1.75; margin: 8px 0; }
.more { all: unset; cursor: pointer; display: block; text-align: center; font-size: 12px; color: var(--ink-2); padding: 8px; margin: 0 -24px; border-top: 1px solid var(--paper-2); }
.more:hover { color: var(--sup); background: color-mix(in srgb, var(--paper-2) 30%, transparent); }
.unfold-enter-active { transition: opacity .5s ease-out, transform .5s cubic-bezier(.16, 1, .3, 1); }
.unfold-enter-from { opacity: 0; transform: translateY(-6px); }
footer { font-size: 13px; color: var(--ink-2); padding: 12px 24px; margin: 0 -24px; border-top: 1px dashed var(--paper-2); background: color-mix(in srgb, var(--paper) 55%, transparent); }
.src { margin-left: 8px; color: var(--sup); }
</style>
