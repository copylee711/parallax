<script setup lang="ts">
// 结果页（规格 05 §4）：整屏星图，先演示再探索。右上角两种视图：
//   星图视图：详情在左侧 340px 的侧栏里，可收起；
//   阅读视图：同一个侧栏展开成整屏，原来长页里的内容（共识卡、分歧卡、时间检验、按命题逐条看、视野、方法）都在里面。
// 选择会被记住。页头收成悬浮小标，页面不滚动。
import { computed, defineAsyncComponent, onBeforeUnmount, ref, watch } from 'vue'
import type { Topic } from '../api'
import { query } from '../router'
import { archive, offline } from '../lib/demo'
import SideDrawer from './SideDrawer.vue'
import { quizQuestions } from '../lib/quiz'
import { saveView, savedView, ui } from '../lib/ui'

const StarStage = defineAsyncComponent(() => import('./StarStage.vue'))
const AskDrawer = defineAsyncComponent(() => import('./AskDrawer.vue'))
const QuizOverlay = defineAsyncComponent(() => import('./QuizOverlay.vue'))

const props = defineProps<{ topic: Topic; arrive?: boolean }>()

const selected = ref<string | null>(null)
const selectedAnswer = ref<string | null>(null)
function selectProp(id: string) { selectedAnswer.value = null; selected.value = selected.value === id ? null : id }
function selectAnswer(id: string) { selected.value = null; selectedAnswer.value = id }
function closeDrawer() { selected.value = null; selectedAnswer.value = null }
// 追问抽屉（03 §5.7）：与命题抽屉占同一个位置，打开一个就收起另一个
const asking = ref(false)
function toggleAsk() { asking.value = !asking.value; if (asking.value) closeDrawer() }
watch([selected, selectedAnswer], ([a, b]) => { if (a || b) asking.value = false })

const view = ref(query().has('manual') || query().has('preview') ? 'map' : savedView())
watch(view, v => saveView(v))
ui.immersive = true
onBeforeUnmount(() => { ui.immersive = false })

const t = computed(() => props.topic)
// 你站哪边（03 §6）：有可答的分歧命题才出现
const canQuiz = computed(() => quizQuestions(t.value).length > 0)
const quizzing = ref(false)
const copied = ref(false)
async function share() {
  try {
    await navigator.clipboard.writeText(location.href)
    copied.value = true
    setTimeout(() => (copied.value = false), 1800)
  } catch { /* 剪贴板不可用时什么也不做 */ }
}
</script>

<template>
  <div class="viewbar">
    <button class="mono" :class="{ on: view === 'map' }" @click="view = 'map'"><span class="desk">星图</span><span class="mob">星图</span></button>
    <button class="mono" :class="{ on: view === 'read' }" @click="view = 'read'"><span class="desk">阅读</span><span class="mob">阅读</span></button>
    <button v-if="canQuiz" class="mono" :class="{ on: quizzing }" @click="quizzing = true; asking = false; closeDrawer()">你站哪边</button>
    <button v-if="!offline" class="ask-btn" :class="{ on: asking }" :aria-expanded="asking" @click="toggleAsk">追问</button>
    <button v-if="!offline || archive" class="mono share" :aria-label="copied ? '已复制链接' : '复制分享链接'" @click="share"><span class="desk">{{ copied ? '已复制 ✓' : '分享' }}</span><span class="mob">{{ copied ? '✓' : '分享' }}</span></button>
  </div>

  <div class="map">
    <StarStage :topic="t" :arrive="arrive" :reading="view === 'read'" @answer="selectAnswer" @prop="selectProp" @read="view = view === 'read' ? 'map' : 'read'" />
    <p v-if="view === 'map'" class="credit mono">数据来自知乎开放平台 · 内容由 AI 分析，可能有误</p>
    <SideDrawer v-if="selected || selectedAnswer" :topic="t" :prop="selected" :answer="selectedAnswer"
                @close="closeDrawer" @select="selectProp" @answer="selectAnswer" />
    <AskDrawer v-if="asking" :topic="t" @close="asking = false" />
    <QuizOverlay v-if="quizzing" :topic="t" @close="quizzing = false" @answer="selectAnswer" />
  </div>
</template>

<style scoped>
/* 右上角的视图切换：悬浮在星图上 */
.viewbar { position: fixed; top: 14px; right: 14px; z-index: 21; display: flex; border: 1px solid var(--line); border-radius: 6px; overflow: hidden;
  background: rgba(var(--bg), .88); }
.viewbar button { all: unset; cursor: pointer; padding: 9px 14px; font-size: 12px; color: var(--ink-3); border-right: 1px solid var(--line); transition: color .2s, background .2s; }
.viewbar button:last-child { border-right: 0; }
.viewbar button:hover { color: var(--ink); }
.viewbar .ask-btn { font-size: 12.5px; color: var(--ink); background: rgba(var(--camp-a-rgb), .14); }
.viewbar .ask-btn:hover, .viewbar .ask-btn.on { background: rgba(var(--camp-a-rgb), .28); }
.viewbar button.on { color: var(--ink); background: rgba(var(--hi), .07); }
.viewbar .mob { display: none; }
.credit { position: absolute; right: 16px; top: 60px; font-size: 10px; color: var(--ink-3); opacity: .7; pointer-events: none; z-index: 2; }
.map { position: relative; }
@media (max-width: 760px) {
  .credit { display: none; }
  .viewbar { right: 8px; }
  .viewbar button { padding: 8px 8px; font-size: 11px; white-space: nowrap; }
  .viewbar .ask-btn { font-size: 11px; }
  .viewbar .desk { display: none; }
  .viewbar .mob { display: inline; }
}
</style>
