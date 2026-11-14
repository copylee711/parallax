<script setup lang="ts">
// /t/{id}：未完成时显示分析中并订阅事件流；收到 partial 后取草稿画主图，done 后换成完整结果。
import { onBeforeUnmount, reactive, ref, watch } from 'vue'
import type { Topic, TopicStub } from '../api'
import { api, ApiError, isFull, openStream } from '../api'
import AnalyzingView from '../components/AnalyzingView.vue'
import ResultView from '../components/ResultView.vue'
import { applyEvent, emptyLive } from '../lib/live'

const props = defineProps<{ id: string }>()

const topic = ref<Topic | TopicStub | null>(null)
const notFound = ref<string | null>(null)
const failed = ref<{ message: string } | null>(null)
const connected = ref(true)
const live = reactive(emptyLive())
let close: (() => void) | null = null

async function refresh() {
  try {
    const t = await api.topic(props.id)
    // 已经有完整结果时，不让旧的草稿覆盖它
    if (!(isFull(topic.value) && !topic.value.partial && isFull(t) && t.partial)) topic.value = t
    document.title = `${t.question} · 横看成岭`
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
  const t = await refresh()
  if (!t || t.status === 'done' || t.status === 'failed') return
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
      <a class="btn" href="/">回首页</a>
    </div>
    <p v-else-if="!topic" class="loading muted">展开地图……</p>
    <ResultView v-else-if="isFull(topic)" :topic="topic" />
    <AnalyzingView v-else :question="topic.question" :live="live" :connected="connected" :failed="failed" />
  </div>
</template>

<style scoped>
.nf, .loading { padding: 18vh 0; text-align: center; }
</style>
