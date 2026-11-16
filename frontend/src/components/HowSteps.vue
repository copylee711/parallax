<script setup lang="ts">
// 首页"怎么做的"：三段循环小动画代替说明文字（规格 05 §7）。
//   读回答：一张张回答卡片滑进来，各自缩成一颗星飞上天
//   判立场：一句说法悬在上方，两位判官的扫描环掠过，星一颗颗亮成绿（认同）或红（不认同）
//   画星图：散落的星聚成两颗行星，外面长出轨道，中间搭起一座光桥
// 纯 SVG + CSS 动画，颜色走主题变量；进入视口才开始播（v-reveal 加的 .in），减少动效时停在最终画面。
const CARDS = [0, 1, 2, 3, 4]
// 卡片缩成星后飞到的位置
const SKY = [[40, 26], [92, 18], [150, 30], [196, 16], [122, 44]]
// 判立场：星的位置与最终立场（1 认同、-1 不认同、0 没表态）
const JUDGED: [number, number, number][] = [[34, 92, 1], [62, 104, -1], [90, 88, 1], [118, 108, 1], [146, 92, -1], [174, 104, 0], [202, 90, 1]]
// 画星图：散点的起点与归属（0 左星、1 右星）
const r = (i: number, k: number) => ((Math.sin(i * 12.9898 + k * 78.233) * 43758.5453) % 1 + 1) % 1
const DOTS = Array.from({ length: 22 }, (_, i) => {
  const side = i % 3 === 0 ? 1 : 0
  const [cx, cy] = side ? [168, 72] : [70, 72]
  const ang = r(i, 1) * Math.PI * 2, rad = 6 + r(i, 2) * (side ? 14 : 20)
  return { x0: 12 + r(i, 3) * 216, y0: 14 + r(i, 4) * 112, x1: cx + Math.cos(ang) * rad, y1: cy + Math.sin(ang) * rad * 0.8, side, d: r(i, 5) * 0.5 }
})
</script>

<template>
  <section class="how">
    <figure v-reveal class="step s-read">
      <svg viewBox="0 0 240 140" aria-hidden="true">
        <g v-for="i in CARDS" :key="i" class="card" :style="{ '--i': i, '--tx': SKY[i][0] - 120 + 'px', '--ty': SKY[i][1] - 96 + 'px' }">
          <rect x="74" y="80" width="92" height="32" rx="4" />
          <line x1="82" y1="90" x2="140" y2="90" /><line x1="82" y1="98" x2="156" y2="98" /><line x1="82" y1="105" x2="122" y2="105" />
          <circle class="dot" cx="120" cy="96" r="3" />
        </g>
        <circle v-for="(p, i) in SKY" :key="'s' + i" class="sky" :cx="p[0]" :cy="p[1]" r="2.6" :style="{ '--i': i }" />
      </svg>
      <figcaption><span class="label">01 · search</span><b>读回答</b></figcaption>
    </figure>

    <figure v-reveal="120" class="step s-judge">
      <svg viewBox="0 0 240 140" aria-hidden="true">
        <rect class="claim" x="56" y="22" width="128" height="22" rx="11" />
        <line class="claim-l" x1="72" y1="33" x2="168" y2="33" />
        <line v-for="(s, i) in JUDGED" :key="'l' + i" class="tie" :x1="120" y1="44" :x2="s[0]" :y2="s[1]" :class="s[2] > 0 ? 'sup' : s[2] < 0 ? 'opp' : 'none'" :style="{ '--i': i }" />
        <circle v-for="(s, i) in JUDGED" :key="i" class="vote" :cx="s[0]" :cy="s[1]" r="5" :class="s[2] > 0 ? 'sup' : s[2] < 0 ? 'opp' : 'none'" :style="{ '--i': i }" />
        <circle class="judge j1" cx="0" cy="98" r="11" />
        <circle class="judge j2" cx="0" cy="98" r="15" />
      </svg>
      <figcaption><span class="label">02 · judge</span><b>判立场</b></figcaption>
    </figure>

    <figure v-reveal="240" class="step s-map">
      <svg viewBox="0 0 240 140" aria-hidden="true">
        <ellipse class="orbit a" cx="70" cy="72" rx="34" ry="26" />
        <ellipse class="orbit b" cx="168" cy="72" rx="26" ry="20" />
        <path class="bridge" d="M98 64 Q119 34 142 64" />
        <circle v-for="(d, i) in DOTS" :key="i" class="m" :class="d.side ? 'b' : 'a'" r="2.4"
                :style="{ '--x0': d.x0 + 'px', '--y0': d.y0 + 'px', '--x1': d.x1 + 'px', '--y1': d.y1 + 'px', '--d': d.d + 's' }" />
      </svg>
      <figcaption><span class="label">03 · map</span><b>画星图</b></figcaption>
    </figure>
  </section>
</template>

<style scoped>
.how { position: relative; z-index: 1;   /* 压在首页星球下半部分的前面 */
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 0; max-width: 1200px; margin: 0 auto; padding: 24px 24px 40px; }
.step { margin: 0; padding: 18px 22px 8px; display: flex; flex-direction: column; align-items: center; gap: 6px; }
svg { width: 100%; max-width: 320px; height: auto; overflow: visible; }
figcaption { display: flex; flex-direction: column; align-items: center; gap: 2px; }
figcaption b { font-size: 20px; font-weight: 450; letter-spacing: .04em; }
* { transform-box: fill-box; }
/* 进视口前全部暂停在第一帧；减少动效时停在最终画面（见文末） */
.step:not(.in) * { animation-play-state: paused !important; }

/* ---------------- 读回答 ---------------- */
.card rect { fill: rgba(var(--bg2), .9); stroke: rgba(var(--fg), .35); stroke-width: 1; }
.card line { stroke: rgba(var(--fg), .3); stroke-width: 2; stroke-linecap: round; }
.card .dot { fill: var(--ink); opacity: 0; }
.card { transform-origin: center; animation: card 6s calc(var(--i) * .9s) cubic-bezier(.4, 0, .2, 1) infinite both; }
.card rect, .card line { animation: card-body 6s calc(var(--i) * .9s) cubic-bezier(.4, 0, .2, 1) infinite both; }
.card .dot { animation: card-dot 6s calc(var(--i) * .9s) cubic-bezier(.4, 0, .2, 1) infinite both; }
@keyframes card { 0% { transform: translate(-56px, 4px); opacity: 0; } 10% { transform: translate(0, 0); opacity: 1; }
  28% { transform: translate(0, 0); } 42%, 100% { transform: translate(var(--tx), var(--ty)); opacity: 1; } }
@keyframes card-body { 0%, 26% { opacity: 1; } 34%, 100% { opacity: 0; } }
@keyframes card-dot { 0%, 24% { opacity: 0; } 32%, 92% { opacity: 1; } 100% { opacity: 0; } }
.sky { fill: var(--ink); opacity: .14; }

/* ---------------- 判立场 ---------------- */
.claim { fill: none; stroke: rgba(var(--fg), .45); stroke-width: 1; }
.claim-l { stroke: rgba(var(--fg), .35); stroke-width: 3; stroke-linecap: round; stroke-dasharray: 2 6; }
.vote { fill: rgba(var(--fg), .2); animation: vote 7s calc(.6s + var(--i) * .45s) ease-out infinite both; }
.vote.sup { --c: var(--sup); } .vote.opp { --c: var(--opp); } .vote.none { --c: rgba(var(--fg), .35); }
@keyframes vote { 0% { fill: rgba(var(--fg), .2); transform: scale(1); } 6% { fill: var(--c); transform: scale(1.6); }
  12%, 82% { fill: var(--c); transform: scale(1); } 94%, 100% { fill: rgba(var(--fg), .2); } }
.tie { stroke-width: 1; opacity: 0; animation: tie 7s calc(.6s + var(--i) * .45s) ease-out infinite both; }
.tie.sup { stroke: var(--sup); } .tie.opp { stroke: var(--opp); } .tie.none { stroke: transparent; }
@keyframes tie { 0% { opacity: 0; } 6% { opacity: .6; } 30%, 82% { opacity: .18; } 94%, 100% { opacity: 0; } }
.judge { fill: none; stroke: rgba(var(--fg), .55); stroke-width: 1; stroke-dasharray: 3 4; animation: sweep 7s .2s ease-in-out infinite both; }
.judge.j2 { stroke: rgba(var(--camp-a-rgb), .7); animation-delay: .45s; }
@keyframes sweep { 0% { transform: translate(20px, 0); opacity: 0; } 8% { opacity: 1; } 60% { transform: translate(214px, 0); opacity: 1; } 68%, 100% { transform: translate(214px, 0); opacity: 0; } }

/* ---------------- 画星图 ---------------- */
.m { fill: var(--c); animation: gather 7s var(--d) cubic-bezier(.65, 0, .35, 1) infinite both; }
.m.a { --c: var(--camp-a); } .m.b { --c: var(--camp-b); }
@keyframes gather { 0%, 12% { transform: translate(var(--x0), var(--y0)); opacity: .5; } 46%, 88% { transform: translate(var(--x1), var(--y1)); opacity: 1; }
  100% { transform: translate(var(--x0), var(--y0)); opacity: .5; } }
.orbit { fill: none; stroke-width: 1; stroke-dasharray: 2 4; opacity: 0; animation: orbit 7s ease-out infinite both; }
.orbit.a { stroke: var(--camp-a); } .orbit.b { stroke: var(--camp-b); animation-delay: .2s; }
@keyframes orbit { 0%, 44% { opacity: 0; transform: scale(.6); } 56%, 86% { opacity: .7; transform: scale(1); } 96%, 100% { opacity: 0; } }
.bridge { fill: none; stroke: var(--ink); stroke-width: 1.2; stroke-dasharray: 80; stroke-dashoffset: 80; animation: bridge 7s ease-in-out infinite both; }
@keyframes bridge { 0%, 54% { stroke-dashoffset: 80; opacity: .9; } 70%, 86% { stroke-dashoffset: 0; opacity: .9; } 96%, 100% { stroke-dashoffset: 0; opacity: 0; } }

@media (max-width: 760px) { .how { grid-template-columns: 1fr; padding-top: 8px; } .step { padding-bottom: 16px; } svg { max-width: 280px; } }
@media (prefers-reduced-motion: reduce) {
  .card, .card rect, .card line, .card .dot, .vote, .tie, .judge, .m, .orbit, .bridge { animation-delay: -3.5s !important; animation-play-state: paused !important; }
}
</style>
