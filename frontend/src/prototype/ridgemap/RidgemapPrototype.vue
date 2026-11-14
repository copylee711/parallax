<script setup lang="ts">
// PROTOTYPE — 三个 RidgeMap 变体，用 ?variant=A|B|C 切换。打开方式：npm run dev 后访问 /?proto=ridgemap
// 问题：「墨色等高线」在真实数据上是否好看、好懂？对照规格 03 原来的散点布局。
import { computed, ref } from 'vue'
import PrototypeSwitcher from '../PrototypeSwitcher.vue'
import VariantA from './VariantA.vue'
import VariantB from './VariantB.vue'
import VariantC from './VariantC.vue'
import { answers, campName, campSize, props, supportRate, opposeRate, topic, TYPE_LABEL, year } from './data'

const variants = [
  { key: 'A', name: '墨色等高线（俯视）' },
  { key: 'B', name: '远近山形（侧看，远=早年）' },
  { key: 'C', name: '规格原版（散点 + 命题节点）' },
]
const variant = ref(new URLSearchParams(location.search).get('variant') ?? 'A')
const selected = ref<string | null>(null)
const prop = computed(() => props.find(p => p.id === selected.value) ?? null)
const sup = computed(() => prop.value ? answers.filter(a => a.stances[prop.value!.id] === 's').sort((a, b) => b.votes - a.votes) : [])
const opp = computed(() => prop.value ? answers.filter(a => a.stances[prop.value!.id] === 'o').sort((a, b) => b.votes - a.votes) : [])
const pct = (x: number) => Math.round(x * 100) + '%'
const counts = computed(() => ({
  consensus: props.filter(p => p.kind === 'consensus').length,
  crux: props.filter(p => p.kind === 'crux').length,
}))
</script>

<template>
  <div class="proto">
    <header class="head">
      <div class="brand">横看成岭 <small>原型</small></div>
      <h1>{{ topic }}</h1>
      <p class="nums">{{ answers.length }} 个回答表了态 · 共识 {{ counts.consensus }} · 分歧 {{ counts.crux }}</p>
    </header>

    <main class="stage">
      <VariantA v-if="variant === 'A'" :selected="selected" @select="selected = $event" />
      <VariantB v-else-if="variant === 'B'" :selected="selected" @select="selected = $event" />
      <VariantC v-else :selected="selected" @select="selected = $event" />
    </main>

    <aside v-if="prop" class="drawer">
      <button class="close" @click="selected = null">×</button>
      <div class="tag">{{ prop.kind === 'consensus' ? '都看得见的' : prop.kind === 'crux' ? '分歧点' : '其他命题' }} · {{ TYPE_LABEL[prop.type] }}</div>
      <h2>{{ prop.text }}</h2>
      <table class="rates">
        <tr v-for="c in (['L', 'R'] as const)" :key="c">
          <th>{{ c === 'L' ? '这一方' : '那一方' }}<small>{{ campSize[c] }} 个回答 · 更认同「{{ campName[c] }}」</small></th>
          <td><span class="bar s" :style="{ width: pct(supportRate(prop, c)) }" />{{ pct(supportRate(prop, c)) }} 支持</td>
          <td><span class="bar o" :style="{ width: pct(opposeRate(prop, c)) }" />{{ pct(opposeRate(prop, c)) }} 反对</td>
        </tr>
      </table>
      <p v-if="prop.type === 'value'" class="note">这是取舍不同，不是谁对谁错。</p>
      <h3>支持（{{ sup.length }}）</h3>
      <a v-for="a in sup.slice(0, 5)" :key="a.id" class="ans" :href="a.url" target="_blank" rel="noopener">
        <b>{{ a.author || '匿名用户' }}</b> · {{ year(a.created_at) }} · 赞同 {{ a.votes }}<span>{{ a.excerpt }}</span>
      </a>
      <h3>反对（{{ opp.length }}）</h3>
      <a v-for="a in opp.slice(0, 5)" :key="a.id" class="ans" :href="a.url" target="_blank" rel="noopener">
        <b>{{ a.author || '匿名用户' }}</b> · {{ year(a.created_at) }} · 赞同 {{ a.votes }}<span>{{ a.excerpt }}</span>
      </a>
      <p v-if="!opp.length" class="muted">没有回答明确反对。</p>
    </aside>

    <p class="caveat">原型数据：单个模型粗判立场，未经双判官合议，仅用于看图。</p>
    <PrototypeSwitcher :variants="variants" :current="variant" @change="variant = $event; selected = null" />
  </div>
</template>

<style>
.proto {
  --paper: #f3eee4; --paper-2: #ebe4d6; --ink: #1d1b18; --ink-2: #5b554c; --ink-3: #9a9285;
  --sup: #2e6b67; --opp: #b0432c;
  min-height: 100vh; background: var(--paper); color: var(--ink);
  font-family: "Noto Serif SC", "Source Han Serif SC", "Songti SC", "STSong", serif;
  background-image: radial-gradient(rgba(0,0,0,.025) 1px, transparent 1px); background-size: 3px 3px;
}
.proto .head { max-width: 1100px; margin: 0 auto; padding: 28px 24px 0; }
.proto .brand { letter-spacing: .3em; font-size: 14px; color: var(--ink-2); }
.proto .brand small { letter-spacing: 0; margin-left: 8px; padding: 1px 6px; border: 1px solid var(--ink-3); border-radius: 3px; font-size: 11px; }
.proto h1 { font-size: 30px; font-weight: 600; margin: 10px 0 4px; }
.proto .nums { color: var(--ink-2); margin: 0; font-size: 14px; }
.proto .stage { max-width: 1100px; margin: 0 auto; padding: 8px 24px 80px; }
.proto .caveat { position: fixed; left: 16px; bottom: 16px; font: 12px system-ui; color: var(--ink-3); margin: 0; }
.proto .drawer {
  position: fixed; top: 0; right: 0; bottom: 0; width: min(420px, 92vw); overflow: auto; z-index: 50;
  background: #fbf8f2; border-left: 1px solid var(--paper-2); padding: 24px 22px 80px;
  box-shadow: -12px 0 40px rgba(40,30,10,.08); animation: slide .25s ease-out;
}
@keyframes slide { from { transform: translateX(30px); opacity: 0 } }
.proto .drawer h2 { font-size: 20px; line-height: 1.5; margin: 8px 0 14px; }
.proto .drawer h3 { font-size: 14px; color: var(--ink-2); margin: 18px 0 6px; font-weight: 600; }
.proto .tag { font: 12px system-ui; color: var(--ink-2); letter-spacing: .1em; }
.proto .close { all: unset; position: absolute; right: 14px; top: 10px; font-size: 24px; cursor: pointer; color: var(--ink-3); }
.proto .rates { width: 100%; border-collapse: collapse; font: 12px system-ui; }
.proto .rates th { text-align: left; font-weight: 600; padding: 6px 0; width: 42%; }
.proto .rates th small { display: block; font-weight: 400; color: var(--ink-3); line-height: 1.4; }
.proto .rates td { padding: 6px 4px; color: var(--ink-2); white-space: nowrap; }
.proto .bar { display: inline-block; height: 6px; margin-right: 4px; vertical-align: middle; min-width: 1px; max-width: 60px; }
.proto .bar.s { background: var(--sup); } .proto .bar.o { background: var(--opp); }
.proto .note { font-size: 13px; color: var(--ink-2); border-left: 2px solid var(--ink-3); padding-left: 8px; }
.proto .ans { display: block; text-decoration: none; color: var(--ink); font-size: 13px; padding: 8px 0; border-bottom: 1px dashed var(--paper-2); }
.proto .ans span { display: block; color: var(--ink-2); font-size: 12px; line-height: 1.6; margin-top: 2px; }
.proto .ans:hover b { text-decoration: underline; }
.proto .muted { color: var(--ink-3); font-size: 13px; }
@media (prefers-reduced-motion: reduce) { .proto * { animation: none !important; transition: none !important; } }
</style>
