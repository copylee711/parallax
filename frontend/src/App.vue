<script setup lang="ts">
import { BRAND } from './brand'
import AboutPage from './pages/AboutPage.vue'
import HomePage from './pages/HomePage.vue'
import TopicPage from './pages/TopicPage.vue'
import { linkClick, route } from './router'
</script>

<template>
  <header class="top">
    <div class="bar">
      <a class="brand cell" href="/" @click="linkClick($event, '/')">
        <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><circle cx="6" cy="9" r="3.2" /><circle cx="13" cy="9" r="2" /><path d="M1 9h16" /></svg>
        {{ BRAND }}
      </a>
      <span class="cell grow label">debates, mapped as stars · zhihu hackathon s3</span>
      <nav class="cell"><a href="/about" @click="linkClick($event, '/about')">about</a></nav>
    </div>
  </header>
  <main>
    <HomePage v-if="route.name === 'home'" />
    <TopicPage v-else-if="route.name === 'topic'" :id="route.id" />
    <AboutPage v-else-if="route.name === 'about'" />
    <div v-else class="wrap missing">
      <div class="label">404 · lost in space</div>
      <h1>这一页不存在</h1>
      <a class="btn" href="/" @click="linkClick($event, '/')">回首页</a>
    </div>
  </main>
  <footer class="foot">
    <div class="wrap label">数据来自知乎开放平台 · 内容由 AI 分析，可能有误 · 知乎黑客松 S3 参赛作品</div>
  </footer>
</template>

<style scoped>
.top { position: sticky; top: 0; z-index: 20; background: var(--paper); border-bottom: 1px solid var(--line); }
.bar { display: flex; height: 56px; }
.cell { display: flex; align-items: center; padding: 0 24px; border-right: 1px solid var(--line); }
.cell:last-child { border-right: 0; }
.grow { flex: 1; }
.brand { gap: 10px; text-decoration: none; font: 420 17px var(--sans); font-stretch: 125%; letter-spacing: .01em; }
.brand svg { fill: none; stroke: var(--ink); stroke-width: 1.2; }
.brand svg circle:first-child { fill: var(--ink); }
nav a { text-decoration: none; font: 12px var(--mono); color: var(--ink-2); }
nav a:hover { color: var(--ink); }
.missing { padding: 18vh 24px; }
.missing h1 { font-size: 36px; margin: 10px 0 24px; }
.foot { border-top: 1px solid var(--line); padding: 22px 0 30px; }
@media (max-width: 640px) { .grow { visibility: hidden; padding: 0; } .cell { padding: 0 16px; } }
</style>
