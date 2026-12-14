<script setup lang="ts">
// 首页大字"Parallax"（规格 05 §7 首页 SVG 艺术字）：细线自绘，像星座连线。
// 端点和转折是会闪的小星；三个 a 的字碗是三颗小行星（海洋星、岩石卫星、气态巨行星，地貌见 lib/planetSkin.ts，缓慢自转），
// 各带一条倾斜的轨道环和一颗卫星；x 的交叉点是一颗四角星芒。
// 每个字母一层、各有深度，跟着 hero 上的 --px / --py 错开（两个 l 差得最多，呼应"视差"）。
// 每个字母的笔画放在 <g class="ch"> 里，刘看山按它的包围盒碰撞；轨道环在 .ch 外面，不算碰撞。
import { BRAND } from '../brand'
import { skin, TILE, type SkinKind } from '../lib/planetSkin'

const BASE = 170, XH = 92, ASC = 30   // 基线、x 高、升部顶
interface Planet { cx: number; tilt: number; color: string; dur: number; kind: SkinKind; base: number; spin: number }
interface Letter { key: string; z: number; paths: string[]; planet?: Planet; stars: [number, number, number][] }

const bowl = (cx: number) => `M${cx + 39} 131a39 39 0 1 0 -78 0a39 39 0 1 0 78 0`
const LETTERS: Letter[] = [
  { key: 'P', z: 0.6, paths: [`M8 ${BASE}V${ASC}`, `M8 ${ASC}H58A42 42 0 0 1 58 114H8`], stars: [[8, ASC, 2.6], [8, BASE, 1.8], [100, 72, 1.6]] },
  { key: 'a1', z: 0.9, paths: [bowl(172), `M211 ${XH}V${BASE}`], planet: { cx: 172, tilt: -16, color: 'var(--camp-a)', dur: 9, kind: 'ocean', base: 0.5, spin: 70 }, stars: [[211, XH, 1.8], [211, BASE, 1.5]] },
  { key: 'r', z: 0.45, paths: [`M251 ${BASE}V${XH}`, `M251 128C251 104 268 ${XH} 296 ${XH}`], stars: [[296, XH, 2.2], [251, BASE, 1.5]] },
  { key: 'a2', z: 0.8, paths: [bowl(354), `M393 ${XH}V${BASE}`], planet: { cx: 354, tilt: 12, color: 'var(--ink-2)', dur: 12, kind: 'rock', base: 0.42, spin: 110 }, stars: [[393, BASE, 1.6]] },
  { key: 'l1', z: 1.6, paths: [`M433 ${BASE}V${ASC}`], stars: [[433, ASC, 2.4], [433, BASE, 1.4]] },
  { key: 'l2', z: 0.15, paths: [`M463 ${BASE}V${ASC}`], stars: [[463, ASC, 1.6]] },
  { key: 'a3', z: 0.9, paths: [bowl(541), `M580 ${XH}V${BASE}`], planet: { cx: 541, tilt: -22, color: 'var(--camp-b)', dur: 10.5, kind: 'gas', base: 0.5, spin: 48 }, stars: [[580, XH, 1.8], [580, BASE, 1.5]] },
  { key: 'x', z: 0.55, paths: [`M616 ${XH}L694 ${BASE}`, `M694 ${XH}L616 ${BASE}`], stars: [[616, XH, 1.5], [694, BASE, 1.9], [694, XH, 1.4]] },
]
// 轨道环（rx 60、ry 13）写成两段弧，卫星沿它走
const orbit = (cx: number) => `M${cx - 60} 131A60 13 0 1 0 ${cx + 60} 131A60 13 0 1 0 ${cx - 60} 131`
// x 交叉点的四角星芒，和主视觉里的恒星同一画法
const PR = 36   // 行星半径：比字碗（39）小一圈，中间留一道大气辉光
const SKINS = Object.fromEntries(LETTERS.filter(l => l.planet).map(l => [l.key, skin(l.planet!.kind, l.key)]))
const SPARK = 'M0 -22C1.6 -4 4 -1.6 22 0C4 1.6 1.6 4 0 22C-1.6 4 -4 1.6 -22 0C-4 -1.6 -1.6 -4 0 -22Z'
</script>

<template>
  <svg class="wm" viewBox="-8 12 716 176" role="img" :aria-label="BRAND">
    <defs>
      <!-- 光从左上来，和首页主视觉的大行星一致：背光面沉进底色，受光处一小片高光 -->
      <radialGradient id="wm-night" cx=".28" cy=".22" r=".88">
        <stop offset=".34" style="stop-color: var(--pl-shade); stop-opacity: 0" />
        <stop offset=".62" style="stop-color: var(--pl-shade); stop-opacity: .62" />
        <stop offset=".84" style="stop-color: var(--pl-shade); stop-opacity: .97" />
      </radialGradient>
      <radialGradient id="wm-hi" cx=".3" cy=".25" r=".55">
        <stop offset="0" style="stop-color: var(--pl-light); stop-opacity: .34" />
        <stop offset="1" style="stop-color: var(--pl-light); stop-opacity: 0" />
      </radialGradient>
      <clipPath id="wm-ball"><circle :r="PR" /></clipPath>
    </defs>
    <g v-for="(l, i) in LETTERS" :key="l.key" class="layer" :style="{ '--z': l.z, '--i': i }">
      <!-- 轨道环的后半圈先画，被字碗挡住 -->
      <g v-if="l.planet" class="orbit" :transform="`rotate(${l.planet.tilt} ${l.planet.cx} 131)`" :style="{ color: l.planet.color }">
        <path :d="orbit(l.planet.cx)" pathLength="1" />
      </g>
      <!-- 行星放在 .ch 外：纹理带子很宽，算进包围盒会让刘看山的碰撞变大 -->
      <g v-if="l.planet" class="body" :transform="`translate(${l.planet.cx} 131)`" :style="{ color: l.planet.color }">
        <circle :r="PR" class="base" />
        <circle :r="PR" fill="currentColor" :fill-opacity="l.planet.base" />
        <g clip-path="url(#wm-ball)">
          <g class="tex" :style="{ '--spin': l.planet.spin + 's', '--tile': TILE + 'px' }" v-html="SKINS[l.key]" />
          <circle :r="PR" fill="url(#wm-night)" />
          <circle :r="PR" fill="url(#wm-hi)" />
        </g>
        <circle :r="PR + 1.4" class="atmo" />
      </g>
      <g class="ch">
        <path v-for="(d, j) in l.paths" :key="j" class="stroke" :d="d" pathLength="1" :style="{ '--j': j }" />
      </g>
      <g v-if="l.planet" class="moon" :transform="`rotate(${l.planet.tilt} ${l.planet.cx} 131)`" :style="{ color: l.planet.color }">
        <circle r="3.2">
          <animateMotion :dur="l.planet.dur + 's'" repeatCount="indefinite" :path="orbit(l.planet.cx)" />
        </circle>
      </g>
      <path v-if="l.key === 'x'" class="spark" :d="SPARK" transform="translate(655 131)" />
      <circle v-for="(s, j) in l.stars" :key="'s' + j" class="star" :cx="s[0]" :cy="s[1]" :r="s[2]" :style="{ '--j': j }" />
    </g>
  </svg>
</template>

<style scoped>
/* 自成一个合成层：星点闪烁和卫星每帧重绘时只重绘这块 SVG，不连带外层的星球（规格 05 §8） */
/* 行星的暗部与亮部：浅色主题下也保持"深色夜面、白色云"，不随底色反相 */
.wm { --pl-shade: rgb(var(--bg)); --pl-light: var(--ink); }
:root[data-theme="light"] .wm { --pl-shade: #1c2430; --pl-light: #fff; }
.wm { display: block; height: calc(clamp(60px, 10vw, 136px) * 1.08); width: auto; overflow: visible; will-change: transform; }
/* 深度视差：只动 transform，不带 filter */
.layer { transform: translate(calc(var(--px, 0) * -34px * var(--z)), calc(var(--py, 0) * -20px * var(--z)));
  transition: transform .6s cubic-bezier(.2, .7, .2, 1); }
.stroke { fill: none; stroke: var(--ink); stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round;
  stroke-dasharray: 1; stroke-dashoffset: 1; animation: draw 1.15s calc(.2s + var(--i) * 110ms + var(--j) * 160ms) cubic-bezier(.65, 0, .35, 1) forwards; }
@keyframes draw { to { stroke-dashoffset: 0; } }
.body { opacity: 0; animation: fade 1.2s calc(.7s + var(--i) * 110ms) ease-out forwards; }
.body .base { fill: var(--pl-shade); }
.body .atmo { fill: none; stroke: currentColor; stroke-opacity: .28; stroke-width: 1.8; }
/* 自转：纹理带子向右平移一个周期后无缝回到原位；只动 transform */
.tex { animation: spin var(--spin) linear infinite; }
@keyframes spin { to { transform: translateX(var(--tile)); } }
.orbit path { fill: none; stroke: currentColor; stroke-width: 1.1; stroke-opacity: .55; stroke-dasharray: 1; stroke-dashoffset: 1;
  animation: draw 1.6s calc(1.1s + var(--i) * 110ms) cubic-bezier(.65, 0, .35, 1) forwards; }
.moon { fill: currentColor; opacity: 0; animation: fade .6s calc(2s + var(--i) * 110ms) ease-out forwards; }
.star { fill: var(--ink); opacity: 0; transform-box: fill-box; transform-origin: center;
  animation: pop .5s calc(.9s + var(--i) * 110ms + var(--j) * 90ms) cubic-bezier(.34, 1.56, .64, 1) forwards,
             twinkle 3.6s calc(2.4s + var(--i) * .37s + var(--j) * .6s) ease-in-out infinite; }
.spark { fill: var(--ink); opacity: 0; transform-box: fill-box; transform-origin: center; scale: .2; rotate: -45deg;
  animation: spark-in .9s 1.6s cubic-bezier(.34, 1.56, .64, 1) forwards; }
@keyframes fade { to { opacity: 1; } }
@keyframes pop { from { opacity: 0; scale: 0; } to { opacity: 1; scale: 1; } }
@keyframes twinkle { 0%, 100% { opacity: 1; } 50% { opacity: .35; } }
/* 落定时四个尖横平竖直，和 x 的两条斜线错开 */
@keyframes spark-in { to { opacity: .9; scale: 1; rotate: 0deg; } }
@media (prefers-reduced-motion: reduce) {
  .stroke, .orbit path { animation: none; stroke-dashoffset: 0; }
  .body, .moon, .star, .spark { animation: none; opacity: 1; scale: 1; rotate: 0deg; }
  .moon { display: none; }
  .tex { animation: none; }
}
</style>
