<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { BRAND } from './brand'
import AccountMenu from './components/AccountMenu.vue'
import SpaceBackdrop from './components/SpaceBackdrop.vue'
import ActivatePage from './pages/ActivatePage.vue'
import AboutPage from './pages/AboutPage.vue'
import HomePage from './pages/HomePage.vue'
import QuickPage from './pages/QuickPage.vue'
import TopicPage from './pages/TopicPage.vue'
import { linkClick, route } from './router'
import { ui } from './lib/ui'
import { setTheme, theme } from './lib/theme'

// 页头底边的航迹：滚动进度画成一条亮线，线头一颗小星
const progress = ref(0)
const scrollable = ref(false)
function onScroll() {
  const max = document.documentElement.scrollHeight - innerHeight
  scrollable.value = max > 120
  progress.value = max > 0 ? Math.min(1, scrollY / max) : 0
}
onMounted(() => { addEventListener('scroll', onScroll, { passive: true }); addEventListener('resize', onScroll); onScroll() })
onBeforeUnmount(() => { removeEventListener('scroll', onScroll); removeEventListener('resize', onScroll) })
</script>

<template>
  <SpaceBackdrop />
  <header class="top" :class="{ float: ui.immersive }">
    <div class="bar">
      <a class="brand cell" href="/" @click="linkClick($event, '/')">
        <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><circle cx="6" cy="9" r="3.2" /><circle cx="13" cy="9" r="2" /><path d="M1 9h16" /></svg>
        {{ BRAND }}
      </a>
      <span class="cell grow label">zhihu, mapped as stars · zhihu hackathon s3</span>
      <button class="cell theme" type="button" :aria-label="theme === 'dark' ? '切换到亮色（星图集）' : '切换到深色（夜空）'"
              :title="theme === 'dark' ? '亮色：星图集' : '深色：夜空'" @click="setTheme(theme === 'dark' ? 'light' : 'dark')">
        <svg v-if="theme === 'dark'" width="15" height="15" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="3.2" /><path d="M8 1v2M8 13v2M1 8h2M13 8h2M3 3l1.4 1.4M11.6 11.6L13 13M3 13l1.4-1.4M11.6 4.4L13 3" /></svg>
        <svg v-else width="15" height="15" viewBox="0 0 16 16" aria-hidden="true"><path d="M13.5 9.8A5.8 5.8 0 0 1 6.2 2.5a5.8 5.8 0 1 0 7.3 7.3z" /></svg>
      </button>
      <AccountMenu v-if="!ui.immersive" />
      <nav class="cell"><a href="/about" @click="linkClick($event, '/about')">about</a></nav>
    </div>
    <div v-if="!ui.immersive" class="trail" :class="{ on: scrollable }" aria-hidden="true">
      <i :style="{ transform: `scaleX(${progress})` }" /><b :style="{ left: progress * 100 + '%' }" />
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
.top { position: sticky; top: 0; z-index: 20; background: rgba(var(--bg), .72); backdrop-filter: blur(12px) saturate(1.2);
  -webkit-backdrop-filter: blur(12px) saturate(1.2); border-bottom: 1px solid var(--line); }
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
.page-enter-active { transition: opacity .45s ease-out, transform .6s cubic-bezier(.16, 1, .3, 1), filter .45s; }
.page-leave-active { transition: opacity .22s ease-in, transform .22s ease-in, filter .22s; }
.page-enter-from { opacity: 0; transform: scale(1.015) translateY(10px); filter: blur(6px); }
.page-leave-to { opacity: 0; transform: scale(.985); filter: blur(4px); }
.bar { display: flex; height: 56px; }
.cell { display: flex; align-items: center; padding: 0 24px; border-right: 1px solid var(--line); }
.cell:last-child { border-right: 0; }
.grow { flex: 1; }
.brand { gap: 10px; text-decoration: none; font: 420 17px var(--sans); font-stretch: 125%; letter-spacing: .01em; }
.brand svg { fill: none; stroke: var(--ink); stroke-width: 1.2; }
.brand svg circle:first-child { fill: var(--ink); }
nav a { text-decoration: none; font: 12px var(--mono); color: var(--ink-2); }
.theme { all: unset; cursor: pointer; display: flex; align-items: center; padding: 0 18px; border-right: 1px solid var(--line); color: var(--ink-2); }
.theme:hover { color: var(--ink); }
.theme:focus-visible { outline: 2px solid var(--sup); outline-offset: -2px; }
.theme svg { fill: none; stroke: currentColor; stroke-width: 1.3; transition: transform .4s cubic-bezier(.2, .7, .2, 1); }
.theme:hover svg { transform: rotate(30deg); }
.float .theme { display: none; }
nav a:hover { color: var(--ink); }
.missing { padding: 18vh 24px; }
.missing h1 { font-size: 36px; margin: 10px 0 24px; }
.foot { border-top: 1px solid var(--line); padding: 22px 0 30px; }
@media (max-width: 640px) { .grow { visibility: hidden; padding: 0; } .cell { padding: 0 16px; } .float nav { display: none; } }
</style>
