<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { BRAND } from './brand'
import { archive, offline } from './lib/demo'
import AccountMenu from './components/AccountMenu.vue'
import SpaceBackdrop from './components/SpaceBackdrop.vue'
import ActivatePage from './pages/ActivatePage.vue'
import AboutPage from './pages/AboutPage.vue'
import HomePage from './pages/HomePage.vue'
import QuickPage from './pages/QuickPage.vue'
import TopicPage from './pages/TopicPage.vue'
import { linkClick, route } from './router'
import { page } from './lib/scroll'
import { ui } from './lib/ui'

// 页头底边的航迹：滚动进度画成一条亮线，线头一颗小星
// 每帧直接改样式，不走响应式：否则滚动时整个 App 每帧重渲染一次
const trailLine = ref<HTMLElement>()
const trailStar = ref<HTMLElement>()
const scrollable = ref(false)
// 滚动回调按帧合并（规格 05 §8）：一帧最多算一次，读布局也只在这一次
let frame = 0
function update() {
  frame = 0
  const max = page.max   // 缓存值，帧回调里不读布局
  if (scrollable.value !== max > 120) scrollable.value = max > 120
  const p = max > 0 ? Math.min(1, page.y / max) : 0
  if (trailLine.value) trailLine.value.style.transform = `scaleX(${p})`
  if (trailStar.value) trailStar.value.style.left = p * 100 + '%'
}
function onScroll() { if (!frame) frame = requestAnimationFrame(update) }
onMounted(() => { addEventListener('scroll', onScroll, { passive: true }); addEventListener('resize', onScroll); onScroll() })
onBeforeUnmount(() => { removeEventListener('scroll', onScroll); removeEventListener('resize', onScroll); cancelAnimationFrame(frame) })
</script>

<template>
  <SpaceBackdrop />
  <header class="top" :class="{ float: ui.immersive }">
    <div class="bar">
      <a class="brand cell" :aria-label="BRAND" href="/" @click="linkClick($event, '/')">
        <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><circle cx="6" cy="9" r="3.2" /><circle cx="13" cy="9" r="2" /><path d="M1 9h16" /></svg>
        <span>{{ BRAND }}</span>
      </a>
      <span class="cell grow label">zhihu, mapped as stars · zhihu hackathon s3</span>
      <AccountMenu v-if="!ui.immersive && !offline" />
      <span v-if="!ui.immersive && offline" class="cell label" :title="archive ? '比赛已结束，这里是 2026 年 12 月的线上存档' : undefined">{{ archive ? '赛后存档' : '离线演示' }}</span>
      <nav class="cell"><a href="/about" @click="linkClick($event, '/about')">about</a></nav>
    </div>
    <div v-if="!ui.immersive" class="trail" :class="{ on: scrollable }" aria-hidden="true">
      <i ref="trailLine" /><b ref="trailStar" />
    </div>
  </header>
  <main>
    <Transition name="page" mode="out-in" @after-enter="onScroll">
      <HomePage v-if="route.name === 'home'" key="home" />
      <TopicPage v-else-if="route.name === 'topic'" :id="route.id" :key="'t' + route.id" />
      <QuickPage v-else-if="route.name === 'quick'" :id="route.id" :q="route.q" :key="'q' + (route.id ?? route.q)" />
      <AboutPage v-else-if="route.name === 'about'" key="about" />
      <ActivatePage v-else-if="route.name === 'activate'" key="activate" />
      <div v-else key="404" class="wrap missing">
        <div class="label">404 · lost in space</div>
        <h1>这一页不存在</h1>
        <a class="btn" href="/" @click="linkClick($event, '/')">回首页</a>
      </div>
    </Transition>
  </main>
  <footer v-if="!ui.immersive" class="foot">
    <div class="wrap label">数据来自知乎开放平台 · 内容由 AI 分析，可能有误 · 知乎黑客松 S3 参赛作品</div>
  </footer>
</template>

<style scoped>
/* 不用毛玻璃：背后的星空每帧都在变，backdrop-filter 会每帧重算（规格 05 §8） */
.top { position: sticky; top: 0; z-index: 20; background: rgba(var(--bg), .9); border-bottom: 1px solid var(--line); }
/* 沉浸模式：页头收成左上角一枚悬浮小标，不占版面 */
.top.float { position: fixed; top: 14px; left: 14px; border: 1px solid var(--line); border-radius: 6px; background: rgba(var(--bg), .6); }
.float .bar { height: 38px; }
.float .grow { display: none; }
.float .cell { padding: 0 14px; }
.float .brand { font-size: 14px; gap: 8px; }
.float .brand svg { width: 15px; height: 15px; }
.trail { position: absolute; left: 0; right: 0; bottom: -1px; height: 1px; opacity: 0; transition: opacity .4s; pointer-events: none; }
.trail.on { opacity: 1; }
.trail i { position: absolute; inset: 0; transform-origin: 0 50%; background: linear-gradient(90deg, transparent, rgba(var(--fg), .55)); }
.trail b { position: absolute; top: -2px; width: 5px; height: 5px; margin-left: -2.5px; border-radius: 50%; background: var(--ink);
  box-shadow: 0 0 8px 2px rgba(var(--fg), .6); }
/* 品牌小图标：悬停时小星绕着大星转一圈 */
.brand svg circle:last-of-type { transform-origin: 6px 9px; transition: transform .2s; }
.brand:hover svg circle:last-of-type { animation: orbit 1.6s linear infinite; }
@keyframes orbit { to { transform: rotate(360deg); } }
/* 换页：旧页淡出缩远，新页从稍近处落回 */
.page-enter-active { transition: opacity .45s ease-out, transform .6s cubic-bezier(.16, 1, .3, 1); }
.page-leave-active { transition: opacity .22s ease-in, transform .22s ease-in; }
.page-enter-from { opacity: 0; transform: scale(1.015) translateY(10px); }
.page-leave-to { opacity: 0; transform: scale(.985); }
.bar { display: flex; height: 56px; }
.cell { display: flex; align-items: center; padding: 0 24px; border-right: 1px solid var(--line); }
.cell:last-child { border-right: 0; }
.grow { flex: 1; min-width: 0; overflow: hidden; }
.brand { gap: 10px; text-decoration: none; font: 420 17px var(--sans); font-stretch: 125%; letter-spacing: .01em; }
.brand svg { fill: none; stroke: var(--ink); stroke-width: 1.2; }
.brand svg circle:first-child { fill: var(--ink); }
nav a { text-decoration: none; font: 12px var(--mono); color: var(--ink-2); }
nav a:hover { color: var(--ink); }
.missing { padding: 18vh 24px; }
.missing h1 { font-size: 36px; margin: 10px 0 24px; }
.foot { border-top: 1px solid var(--line); padding: 22px 0 30px; }
@media (max-width: 640px) { .cell { padding: 0 16px; } .grow { visibility: hidden; padding: 0; } .float nav { display: none; } }
@media (max-width: 380px) {
  .float .brand span { display: none; }
  .float .brand { padding: 0 10px; }
}
</style>
