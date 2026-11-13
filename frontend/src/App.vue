<script setup lang="ts">
// M0 占位页：显示服务状态，验证前后端联通。正式界面在 M2 按 docs/design/03-界面规格.md 实现。
import { onMounted, ref } from 'vue'

type Status = { accepting: boolean; zhihu?: { keys: number }; llm?: { provider: string | null }; judges?: string[] }
const status = ref<Status | null>(null)
const failed = ref(false)

onMounted(async () => {
  try {
    const res = await fetch('/api/status')
    const body = await res.json()
    status.value = body.data
  } catch {
    failed.value = true
  }
})
</script>

<template>
  <main class="page">
    <h1>横看成岭</h1>
    <p>把知乎上的一场争论，画成一张看得见共识与分歧的地图。</p>
    <p class="muted">正在建设中。</p>
    <p v-if="status" class="muted small">
      服务{{ status.accepting ? '可用' : '暂不接受新分析' }}
    </p>
    <p v-else-if="failed" class="muted small">服务暂时连不上。</p>
  </main>
</template>

<style scoped>
.page { max-width: 34rem; margin: 18vh auto; padding: 0 1rem; line-height: 1.7; }
h1 { font-weight: 600; }
.muted { color: #888; }
.small { font-size: 0.9rem; }
</style>
