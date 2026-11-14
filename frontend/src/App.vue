<script setup lang="ts">
import { defineAsyncComponent } from 'vue'
import AboutPage from './pages/AboutPage.vue'
import HomePage from './pages/HomePage.vue'
import TopicPage from './pages/TopicPage.vue'
import { linkClick, route } from './router'

const PlanB = defineAsyncComponent(() => import('./lab/PlanB.vue'))
</script>

<template>
  <PlanB v-if="route.name === 'lab'" />
  <template v-else>
  <header class="top">
    <div class="wrap bar">
      <a class="brand" href="/" @click="linkClick($event, '/')">横看成岭</a>
      <nav class="sans"><a href="/about" @click="linkClick($event, '/about')">关于</a></nav>
    </div>
  </header>
  <main>
    <HomePage v-if="route.name === 'home'" />
    <TopicPage v-else-if="route.name === 'topic'" :id="route.id" />
    <AboutPage v-else-if="route.name === 'about'" />
    <div v-else class="wrap missing">
      <h1>这一页不存在</h1>
      <a class="btn" href="/" @click="linkClick($event, '/')">回首页</a>
    </div>
  </main>
  <footer class="foot sans">
    <div class="wrap">数据来自知乎开放平台 · 内容由 AI 分析，可能有误 · 知乎黑客松 S3 参赛作品</div>
  </footer>
  </template>
</template>

<style scoped>
.top { position: relative; z-index: 5; }
.bar { display: flex; justify-content: space-between; align-items: center; height: 56px; }
.brand { text-decoration: none; letter-spacing: .25em; font: 20px var(--brush); }
nav a { text-decoration: none; font-size: 13px; color: var(--ink-2); }
nav a:hover { color: var(--ink); }
.missing { padding: 18vh 0; text-align: center; }
.foot { border-top: 1px solid var(--paper-2); padding: 18px 0 28px; font-size: 12px; color: var(--ink-3); }
</style>
