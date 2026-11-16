<script setup lang="ts">
// 首页主视觉右下角升起的巨型带环行星（规格 05 §3.1）。纯 SVG，不加载 three.js。
// 环分前后两半：后半圈先画、被球体挡住，前半圈最后画、压在球体上，读起来才是立体的。
// 颜色全走 style.css 的 --planet-* 变量：深色是深蓝球体配青色边缘光，亮色是冷灰白球体配墨色细环线。
// 视差沿用首页 hero 上的 --px / --py / --sc。
const TILT = 13   // 环与条纹的倾角（度）：正值让环朝左上扬起，从输入框下方扫过画面
const BANDS = [-34, -18, -6, 9, 22, 38]   // 纬向条纹的 y 位置（球半径 60）
const RINGS = [
  { rx: 92, ry: 19, w: 0.6, o: 0.5 },
  { rx: 100, ry: 21, w: 2.4, o: 0.75 },
  { rx: 106, ry: 22.5, w: 0.8, o: 0.55 },
  { rx: 114, ry: 24, w: 4.2, o: 0.35 },
  { rx: 121, ry: 25.5, w: 0.5, o: 0.45 },
]
</script>

<template>
  <!-- 主视觉不裁切星球：它的下半部分沉到下面"读回答 / 判立场 / 画星图"那一栏后面，按自身高度慢慢溶掉，没有水平切线 -->
  <div class="planet" aria-hidden="true">
    <svg viewBox="-130 -80 260 160">
      <defs>
        <radialGradient id="pl-body" cx="-0.28" cy="-0.38" r="1.15">
          <stop offset="0" stop-color="var(--planet-lit)" />
          <stop offset=".55" stop-color="var(--planet-mid)" />
          <stop offset="1" stop-color="var(--planet-dark)" />
        </radialGradient>
        <radialGradient id="pl-rim" cx="0" cy="0" r="1">
          <stop offset=".86" stop-color="var(--planet-rim)" stop-opacity="0" />
          <stop offset=".985" stop-color="var(--planet-rim)" stop-opacity=".55" />
          <stop offset="1" stop-color="var(--planet-rim)" stop-opacity="0" />
        </radialGradient>
        <radialGradient id="pl-night" cx="-0.35" cy="-0.45" r="1.45">
          <stop offset=".5" stop-color="var(--planet-dark)" stop-opacity="0" />
          <stop offset="1" stop-color="var(--planet-dark)" stop-opacity="1" />
        </radialGradient>
        <clipPath id="pl-ball"><circle r="60" /></clipPath>
        <!-- 环的前半圈：只保留环自身坐标系里 y > 0 的部分 -->
        <clipPath id="pl-front"><rect x="-140" y="0" width="280" height="60" :transform="`rotate(${TILT})`" /></clipPath>
      </defs>

      <!-- 后半圈 -->
      <g class="rings back" :transform="`rotate(${TILT})`">
        <ellipse v-for="(r, i) in RINGS" :key="'b' + i" :rx="r.rx" :ry="r.ry" :style="{ opacity: r.o, '--w': r.w }" />
      </g>

      <!-- 球体 -->
      <circle r="60" fill="url(#pl-body)" />
      <g clip-path="url(#pl-ball)">
        <g class="bands" :transform="`rotate(${TILT})`">
          <ellipse v-for="(y, i) in BANDS" :key="i" cx="0" :cy="y" rx="70" :ry="3 + (i % 3) * 2.2" :style="{ opacity: 0.10 + (i % 2) * 0.07 }" />
        </g>
        <!-- 环投在球面上的影子 -->
        <ellipse class="shadow" :transform="`rotate(${TILT})`" cx="0" cy="-6" rx="110" ry="8" />
        <!-- 背光面 -->
        <circle r="60" fill="url(#pl-night)" :style="{ opacity: 'var(--planet-night)' }" />
      </g>
      <circle class="rim" r="60" fill="url(#pl-rim)" />
      <circle class="outline" r="60" />

      <!-- 前半圈 -->
      <g class="rings front" clip-path="url(#pl-front)" :transform="`rotate(${TILT})`">
        <ellipse v-for="(r, i) in RINGS" :key="'f' + i" :rx="r.rx" :ry="r.ry" :style="{ opacity: r.o, '--w': r.w }" />
      </g>
    </svg>
  </div>
</template>

<style scoped>
.planet { --fade: linear-gradient(to bottom, #000 30%, rgba(0, 0, 0, .5) 42%, rgba(0, 0, 0, .14) 51%, transparent 58%);
  -webkit-mask-image: var(--fade); mask-image: var(--fade);   /* 星球本身从腰部往下溶进背景 */
  /* 以刘看山为锚：他在 .inner 右下角（右内边距 24px、宽 260px）。球心在他中心偏左 57px；
     球顶在 .inner 底边上方 --pb + 54px（.inner 的下内边距再往上 54px，正好接住他的脚）。球半径 = 宽度 × 60/260 */
  --w: min(96vw, 1320px);
  position: absolute; left: calc(100% - 211px); top: calc(100% - var(--pb, 56px) - 54px + var(--w) * .2308); translate: -50% -50%; width: var(--w); pointer-events: none; z-index: -1;   /* 在 .inner 里垫在文字和刘看山后面 */

  /* 滚动由外层 .inner 带着走（与刘看山同步），这里只做鼠标视差 */
  transform: translate(calc(var(--px, 0) * -22px), calc(var(--py, 0) * -14px));
  transition: transform .8s cubic-bezier(.2, .7, .2, 1);
  animation: planet-rise 2.2s .3s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes planet-rise { from { opacity: 0; translate: -50% -34%; } }
svg { display: block; width: 100%; height: auto; overflow: visible; }
.rings ellipse { fill: none; stroke: var(--planet-ring); stroke-width: calc(var(--w) * var(--planet-ring-k)); }
.rings.back { filter: drop-shadow(0 0 calc(4px * var(--sun-glow)) var(--planet-ring)); }
.rings.front { filter: drop-shadow(0 0 calc(6px * var(--sun-glow)) var(--planet-ring)); animation: ring-breathe 9s ease-in-out infinite; }
@keyframes ring-breathe { 50% { opacity: .82; } }
.bands ellipse { fill: var(--planet-band); }
.shadow { fill: var(--planet-dark); opacity: .35; }
.outline { fill: none; stroke: var(--planet-line); stroke-width: .35; }
.rim { opacity: var(--planet-rim-o); }
@media (prefers-reduced-motion: reduce) { .planet, .rings.front { animation: none; } }
/* 手机：挪到右下更远处、缩小，只露一角，不挡输入框 */
@media (max-width: 640px) { .planet { --w: 170vw; left: 88%; top: calc(100% + var(--w) * .2308 - 40px); opacity: .75; } }
</style>
