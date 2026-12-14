<script setup lang="ts">
// /t/{id}：未完成时显示分析中并订阅事件流；收到 partial 后取草稿画主图，done 后换成完整结果。
// /t/{id}?replay：把已完成议题的事件按固定节奏重放一遍（演示备用：现场分析太慢时切到这里，观感与现场一致）。
import { onBeforeUnmount, reactive, ref, watch } from 'vue'
import type { Topic, TopicStub } from '../api'
import { api, ApiError, isFull, openStream } from '../api'
import AnalyzingView from '../components/AnalyzingView.vue'
import ResultView from '../components/ResultView.vue'
import { BRAND } from '../brand'
import { applyEvent, emptyLive } from '../lib/live'
import { href, query } from '../router'

const props = defineProps<{ id: string }>()

const topic = ref<Topic | TopicStub | null>(null)
const notFound = ref<string | null>(null)
const failed = ref<{ message: string } | null>(null)
const connected = ref(true)
// 这一页是看着分析跑完的：结果星图接着巡星最后一帧往下演（规格 05 §6）
const sawLive = ref(false)
const live = reactive(emptyLive())
let close: (() => void) | null = null
const replaying = query().has('replay')

// 重放节奏（毫秒）：按事件类型给停顿，整段约 30 秒
const PACE: Record<string, number> = { stage: 500, search: 700, answer: 90, claims: 60, propositions: 1800, stance: 45, camps: 1400 }

async function replay(full: Topic) {
  const text = await fetch(`/api/topics/${encodeURIComponent(props.id)}/stream?cursor=0`).then(r => r.text())
  const events: { type: string; data: any }[] = []
  for (const block of text.split(/\r?\n\r?\n/)) {
    const type = block.match(/^event: (.+)$/m)?.[1]
    const data = block.match(/^data: (.+)$/m)?.[1]
    if (type && data) events.push({ type, data: JSON.parse(data) })
  }
  topic.value = { id: full.id, question: full.question, status: 'running' }
  sawLive.value = true
  let cancelled = false
  close = () => { cancelled = true }
  for (const e of events) {
    if (cancelled) return
    if (e.type === 'partial' || e.type === 'done') { topic.value = full; return }
    applyEvent(live, e.type, e.data)
    await new Promise(r => setTimeout(r, PACE[e.type] ?? 300))
  }
  topic.value = full
}

async function refresh() {
  try {
    const t = await api.topic(props.id)
    // 已经有完整结果时，不让旧的草稿覆盖它
    if (!(isFull(topic.value) && !topic.value.partial && isFull(t) && t.partial)) topic.value = t
    document.title = `${t.question} · ${BRAND}`
    if (t.status === 'failed') failed.value = { message: (t as TopicStub).error?.message ?? '分析没能完成。' }
    return t
  } catch (e) {
    notFound.value = e instanceof ApiError ? e.message : '加载失败。'
    return null
  }
}

async function load() {
  close?.()
  Object.assign(live, emptyLive())
  failed.value = null
  notFound.value = null
  topic.value = null
  sawLive.value = false
  const t = await refresh()
  if (t && replaying && isFull(t) && t.status === 'done') { replay(t); return }
  if (!t || t.status === 'done' || t.status === 'failed') return
  sawLive.value = true
  close = openStream(props.id, {
    onConnection: ok => { connected.value = ok },
    onEvent: (type, d) => {
      applyEvent(live, type, d)
      if (type === 'partial' || type === 'done') refresh()
      if (type === 'error' && d.fatal) failed.value = { message: d.message }
    },
  })
}

watch(() => props.id, load, { immediate: true })
onBeforeUnmount(() => close?.())
</script>

<template>
  <div class="wrap">
    <div v-if="notFound" class="nf">
      <h1>没找到这个议题</h1>
      <p class="muted">{{ notFound }}</p>
      <a class="btn" :href="href('/')">回首页</a>
    </div>
    <p v-else-if="!topic" class="loading label">loading…</p>
    <ResultView v-else-if="isFull(topic)" :topic="topic" :arrive="sawLive" />
    <AnalyzingView v-else :question="topic.question" :live="live" :connected="connected" :failed="failed" />
  </div>
</template>

<style scoped>
.nf, .loading { padding: 18vh 0; text-align: center; }
</style>
