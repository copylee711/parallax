<script setup lang="ts">
// 星图的文字等价物（03 §5.2 / §8 "以列表查看"）：共识、断层两侧的支持率对照条、其他说法三段。
// 没有清晰阵营时，所有命题按"支持数 − 反对数"排序的横向条形展示。
import { computed } from 'vue'
import type { Proposition, Topic } from '../api'
import { pct, TYPE_LABEL } from '../api'
import { campRate, hasCamps, orderedCamps, shape } from '../lib/geo'

const props = defineProps<{ topic: Topic; selected: string | null }>()
const emit = defineEmits<{ select: [id: string] }>()

const split = computed(() => hasCamps(props.topic))
const camps = computed(() => orderedCamps(props.topic))
const L = computed(() => camps.value[0])
const R = computed(() => camps.value[camps.value.length - 1])
const byId = computed(() => Object.fromEntries(props.topic.propositions.map(p => [p.id, p])))
const cons = computed(() => props.topic.consensus.map(id => byId.value[id]).filter(Boolean) as Proposition[])
const crux = computed(() => props.topic.cruxes.map(c => byId.value[c.proposition]).filter(Boolean) as Proposition[])
const net = computed(() => [...props.topic.propositions].sort((a, b) => (b.support - b.oppose) - (a.support - a.oppose)))
const maxStated = computed(() => Math.max(1, ...props.topic.propositions.map(p => p.stated_by)))
</script>

<template>
  <div class="list">
    <template v-if="split">
      <h3>两颗星球都认的 <small class="mono faint">common ground</small></h3>
      <p v-if="!cons.length" class="muted small">这个问题上，暂时没找到双方都认的说法。</p>
      <button v-for="p in cons" :key="p.id" class="item" :class="{ on: selected === p.id }" @click="emit('select', p.id)">
        <svg width="14" height="14" aria-hidden="true"><path :d="shape(p.type, 7, 7, 4.5)" class="solid" /></svg>
        <span>{{ p.text }}<small class="sans">{{ TYPE_LABEL[p.type] }} · {{ p.support }} 个回答这么说</small></span>
      </button>

      <h3>断层两侧 <small class="mono faint">fault lines</small></h3>
      <p class="legend sans faint">每条分歧，两颗星球各自的认同率：左「{{ L.label }}」，右「{{ R.label }}」</p>
      <button v-for="p in crux" :key="p.id" class="item crux" :class="{ on: selected === p.id }" @click="emit('select', p.id)">
        <span class="t">{{ p.text }}</span>
        <span class="fly sans">
          <span class="v">{{ pct(campRate(p, L.id)) }}</span>
          <span class="half l"><i :style="{ width: pct(campRate(p, L.id) ?? 0) }" /></span>
          <span class="half r"><i :style="{ width: pct(campRate(p, R.id) ?? 0) }" /></span>
          <span class="v">{{ pct(campRate(p, R.id)) }}</span>
        </span>
      </button>
    </template>

    <template v-else>
      <h3>各种说法的认同情况</h3>
      <p class="legend sans faint">回答没有分出清晰的两拨，按支持比反对多多少排序。条长 = 表态的回答数。</p>
      <button v-for="p in net" :key="p.id" class="item crux" :class="{ on: selected === p.id }" @click="emit('select', p.id)">
        <span class="t">{{ p.text }}</span>
        <span class="stack sans" :style="{ width: (p.stated_by / maxStated) * 100 + '%' }">
          <i class="s" :style="{ flex: p.support }" /><i class="o" :style="{ flex: p.oppose }" />
        </span>
        <small class="sans faint">{{ p.support }} 支持 · {{ p.oppose }} 反对</small>
      </button>
    </template>
  </div>
</template>

<style scoped>
h3 { font-size: 16px; letter-spacing: .25em; margin: 28px 0 8px; }
h3:first-child { margin-top: 4px; }
.small { font-size: 13px; }
.legend { font-size: 12px; margin: -4px 0 8px; }
.item { all: unset; box-sizing: border-box; cursor: pointer; display: flex; gap: 10px; width: 100%; padding: 10px 8px; border-bottom: 1px dashed var(--paper-2); line-height: 1.6; }
.item:hover, .item.on { background: color-mix(in srgb, var(--paper-2) 45%, transparent); }
.item:focus-visible { outline: 2px solid var(--sup); }
.item svg { flex: none; margin-top: 6px; }
.solid { fill: var(--ink); }
.item small { display: block; font-size: 11px; color: var(--ink-3); }
.crux { flex-direction: column; gap: 6px; }
.fly { display: grid; grid-template-columns: 3em 1fr 1fr 3em; align-items: center; gap: 4px; font-size: 12px; color: var(--ink-2); }
.fly .v:last-child { text-align: right; }
.half { height: 7px; background: var(--paper-2); display: flex; }
.half.l { justify-content: flex-end; border-right: 1px solid var(--ink); }
.half i { display: block; height: 100%; background: var(--sup); }
.stack { display: flex; height: 7px; min-width: 4px; }
.stack .s { background: var(--sup); } .stack .o { background: var(--opp); }
</style>
