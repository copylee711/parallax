<script setup lang="ts">
// 分析中（03 §4）：左侧步骤条，主区域随阶段变化——时间片逐个点亮、回答卡片飞入、命题节点浮现、立场进度。
// 收到 partial 后由父组件切到结果页布局。
import { computed } from 'vue'
import { TYPE_LABEL } from '../api'
import type { Live, StageState } from '../lib/live'
import { shape } from '../lib/geo'

const props = defineProps<{ question: string; live: Live; connected: boolean; failed: { message: string } | null }>()
defineEmits<{ retry: [] }>()

const STAGES: { key: string; name: string }[] = [
  { key: 'rewrite', name: '想想怎么搜' },
  { key: 'retrieve', name: '去知乎检索' },
  { key: 'claims', name: '读每个回答的观点' },
  { key: 'propositions', name: '归纳成命题' },
  { key: 'stance', name: '两位判官判立场' },
  { key: 'camps', name: '划分阵营' },
  { key: 'compose', name: '起名、写论证' },
]
const BANDS = [
  { key: '2012-2015', label: '2012–15' }, { key: '2016-2018', label: '2016–18' }, { key: '2019-2020', label: '2019–20' },
  { key: '2021-2022', label: '2021–22' }, { key: '2023-2024', label: '2023–24' }, { key: 'recent', label: '近一年' },
]
const current = computed(() => {
  const running = STAGES.filter(s => props.live.stages[s.key]?.state === 'run')
  return running.length ? running[running.length - 1].key : null
})
const KANSHAN: Record<string, string> = {
  rewrite: '先想想这个问题，大家会怎么问。',
  retrieve: '我去 2012 年翻翻，再去近一年看看。',
  claims: '一个个读，把每个人的意思记下来。',
  propositions: '好多说法其实是一个意思，合并一下。',
  stance: '两位判官各看一遍，看法不一致的就不算。',
  camps: '这两拨人看到的，不是同一面。',
  compose: '快好了，给两边起个名字。',
}
const line = computed(() => (current.value ? KANSHAN[current.value] : '准备出发。'))
// 断线重连或中途打开时历史事件一次性回放，用时都接近 0，不显示
const secs = (s: StageState) => (s.started && s.ended && s.ended - s.started > 150 ? ((s.ended - s.started) / 1000).toFixed(1) + ' 秒' : '')
const pctOf = (a: number, b: number) => (b ? Math.min(100, Math.round((a / b) * 100)) : 0)
const recent = computed(() => props.live.answers.slice(-9).reverse())
</script>

<template>
  <div class="ana">
    <p v-if="!connected && !failed" class="lost sans">连接断了，正在接上……</p>

    <aside class="rail" aria-label="分析进度">
      <ol>
        <li v-for="s in STAGES" :key="s.key" :class="live.stages[s.key]?.state ?? 'wait'">
          <span class="dot" aria-hidden="true" />
          <span class="nm">{{ s.name }}</span>
          <span class="tm sans">{{ live.stages[s.key] ? secs(live.stages[s.key]) : '' }}</span>
        </li>
      </ol>
      <p class="hint sans">关掉页面分析也不会停。稍后回到这个链接就能看到结果。</p>
    </aside>

    <section class="stage">
      <h1>{{ question }}</h1>

      <div v-if="failed" class="fail">
        <p>{{ failed.message }}</p>
        <p class="muted sans small">可以换个问法再试，或者先看看已经画好的议题。</p>
        <a class="btn ghost" href="/">回首页</a>
      </div>

      <template v-else>
        <div class="bands" aria-label="检索的时间片">
          <div v-for="b in BANDS" :key="b.key" class="band" :class="{ lit: live.bands[b.key] }">
            <span class="bl sans">{{ b.label }}</span>
            <span class="bn sans">{{ live.bands[b.key] ? '+' + live.bands[b.key] : '' }}</span>
          </div>
        </div>
        <p class="counter"><b>{{ live.total }}</b> 个回答已读到</p>

        <div class="flow">
          <TransitionGroup name="fly" tag="div" class="cards">
            <div v-for="a in recent" :key="a.id" class="acard card">
              <span class="sans meta"><b>{{ a.author || '匿名用户' }}</b> · {{ a.year }} · 赞同 {{ a.votes }}</span>
              <span class="ex">{{ a.excerpt }}</span>
            </div>
          </TransitionGroup>

          <div class="right">
            <div v-if="live.claims.total" class="prog">
              <span class="sans">读观点 {{ live.claims.done }}/{{ live.claims.total }} · 记下 {{ live.claims.count }} 条主张</span>
              <span class="pbar"><i :style="{ width: pctOf(live.claims.done, live.claims.total) + '%' }" /></span>
            </div>
            <div v-if="live.stance.total" class="prog">
              <span class="sans">判立场 {{ live.stance.done }}/{{ live.stance.total }}</span>
              <span class="pbar"><i :style="{ width: pctOf(live.stance.done, live.stance.total) + '%' }" /></span>
            </div>
            <TransitionGroup name="pop" tag="ul" class="props">
              <li v-for="(p, i) in live.props" :key="p.id" :style="{ transitionDelay: i * 60 + 'ms' }"
                  :class="{ judging: live.stages.stance?.state === 'run' }">
                <svg width="14" height="14" aria-hidden="true"><path :d="shape(p.type, 7, 7, 4.5)" /></svg>
                <span>{{ p.text }}</span><small class="sans">{{ TYPE_LABEL[p.type] }}</small>
              </li>
            </TransitionGroup>
          </div>
        </div>
      </template>

      <p v-if="!failed" class="kanshan"><span class="sans">刘看山：</span>{{ line }}</p>
    </section>
  </div>
</template>

<style scoped>
.ana { display: grid; grid-template-columns: 220px 1fr; gap: 40px; padding: 36px 0 80px; min-height: 80vh; }
@media (max-width: 820px) { .ana { grid-template-columns: 1fr; gap: 16px; } }
.lost { position: fixed; top: 0; left: 0; right: 0; text-align: center; padding: 6px; background: var(--opp); color: #fff; font-size: 13px; z-index: 60; }
.rail ol { list-style: none; margin: 0; padding: 0; position: relative; }
.rail li { display: grid; grid-template-columns: 18px 1fr auto; gap: 10px; align-items: center; padding: 9px 0; color: var(--ink-3); font-size: 15px; }
.rail li.run { color: var(--ink); font-weight: 600; }
.rail li.done { color: var(--ink-2); }
.dot { width: 10px; height: 10px; border-radius: 50%; border: 1.5px solid currentColor; justify-self: center; }
.run .dot { background: var(--sup); border-color: var(--sup); animation: pulse 1.2s ease-in-out infinite; }
.done .dot { background: var(--ink-2); border-color: var(--ink-2); }
@keyframes pulse { 50% { transform: scale(1.5); opacity: .5; } }
.tm { font-size: 11px; color: var(--ink-3); font-weight: 400; }
.hint { font-size: 12px; color: var(--ink-3); margin-top: 18px; line-height: 1.6; }
@media (max-width: 820px) {
  .rail ol { display: flex; overflow-x: auto; gap: 14px; }
  .rail li { grid-template-columns: 12px auto; white-space: nowrap; font-size: 13px; }
  .tm { display: none; }
  .hint { display: none; }
}
h1 { font-size: clamp(22px, 3vw, 30px); margin: 0 0 22px; }
.bands { display: grid; grid-template-columns: repeat(6, 1fr); gap: 4px; }
.band { border-bottom: 3px solid var(--paper-2); padding: 4px 2px 6px; display: flex; justify-content: space-between; transition: border-color .5s, background .5s; }
.band.lit { border-color: var(--ink); background: linear-gradient(transparent, var(--paper-2)); }
.bl { font-size: 12px; color: var(--ink-3); }
.lit .bl { color: var(--ink); }
.bn { font-size: 11px; color: var(--sup); }
.counter { margin: 14px 0 18px; color: var(--ink-2); }
.counter b { font-size: 28px; color: var(--ink); font-variant-numeric: tabular-nums; margin-right: 4px; }
.flow { display: grid; grid-template-columns: 1fr 1fr; gap: 28px; }
@media (max-width: 820px) { .flow { grid-template-columns: 1fr; } }
.cards { display: flex; flex-direction: column; gap: 8px; position: relative; }
.acard { padding: 10px 12px; font-size: 13px; line-height: 1.6; }
.acard .meta { display: block; font-size: 12px; color: var(--ink-2); }
.acard .ex { color: var(--ink-2); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.fly-enter-active { transition: all .6s cubic-bezier(.2,.7,.2,1); }
.fly-enter-from { opacity: 0; transform: translateY(-28px) scale(.97); }
.fly-leave-active { transition: opacity .3s; position: absolute; }
.fly-leave-to { opacity: 0; }
.fly-move { transition: transform .5s; }
.prog { display: grid; gap: 4px; font-size: 13px; color: var(--ink-2); margin-bottom: 14px; }
.pbar { height: 4px; background: var(--paper-2); }
.pbar i { display: block; height: 100%; background: var(--ink); transition: width .4s; }
.props { list-style: none; padding: 0; margin: 0; }
.props li { display: flex; gap: 8px; align-items: baseline; padding: 6px 0; border-bottom: 1px dashed var(--paper-2); font-size: 14.5px; }
.props li svg { flex: none; transform: translateY(2px); }
.props li path { fill: var(--card); stroke: var(--ink); stroke-width: 1.3; }
.props li small { color: var(--ink-3); font-size: 11px; margin-left: auto; flex: none; }
.props li.judging path { animation: judge 1.6s ease-in-out infinite; }
.props li.judging:nth-child(odd) path { animation-delay: .8s; }
@keyframes judge { 0%, 100% { fill: var(--card); } 30% { fill: var(--sup); } 60% { fill: var(--opp); } }
.pop-enter-active { transition: all .5s ease-out; }
.pop-enter-from { opacity: 0; transform: translateX(12px); }
.kanshan { margin-top: 36px; font-size: 15px; color: var(--ink-2); border-left: 2px solid var(--sup); padding-left: 10px; }
.kanshan span { font-size: 12px; color: var(--ink-3); }
.fail { padding: 30px 0; }
.small { font-size: 13px; }
</style>
