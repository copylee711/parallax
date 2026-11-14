<script setup lang="ts">
import { BRAND } from '../brand'
document.title = `关于 · ${BRAND}`
</script>

<template>
  <article class="wrap about">
    <div class="label">about</div>
    <h1>这是什么</h1>
    <p>{{ BRAND }} 把知乎上一个有争议的问题画成一张星图：每个回答是一颗星，同一种看法聚成一颗行星。哪些说法两边都认，两拨人真正吵的是什么，是事实之争还是取舍不同，这些年主流看法有没有变，一眼看清。</p>
    <p>Parallax 是"视差"：站的位置不同，看到的星就不同。天文学家正是靠视差量出星有多远。一场争论里，每个人也只看到自己那一面。</p>
    <h2>怎么做的</h2>
    <ol>
      <li>用知乎开放平台的搜索接口，按不同问法、不同年份分批检索，读到几十个相关回答的摘要。</li>
      <li>大模型从每个回答里抽出主张，再把意思相同的合并成十几条命题。</li>
      <li>两个独立的判官模型分别判断每个回答对每条命题的立场，意见不一致的不计。</li>
      <li>按立场把回答聚成几拨，算出每条命题在各方的支持率：各方都支持的是共识，各方相反的是分歧。</li>
    </ol>
    <h2>数据来源与局限</h2>
    <ul>
      <li>数据来自知乎开放平台，只用回答摘要，不抓取原文页面。每颗星都链接回原回答。</li>
      <li>搜索结果偏向高赞回答，不代表全体知乎用户。</li>
      <li>摘要可能截断作者的真实意思，讽刺和反话容易判错。阵营是算法聚出来的，不是作者自己选的。</li>
      <li>内容由 AI 分析，可能有误。</li>
    </ul>
    <p class="label">知乎黑客松 S3「AI × 知识与探索」参赛作品 · 主持人刘看山</p>
  </article>
</template>

<style scoped>
.about { max-width: 720px; padding-top: 64px; padding-bottom: 100px; }
h1 { font-size: 36px; margin: 8px 0 18px; }
h2 { font-size: 20px; margin-top: 40px; }
p, li { color: var(--ink-2); }
li { margin: 6px 0; }
</style>
