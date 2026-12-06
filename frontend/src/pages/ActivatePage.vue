<script setup lang="ts">
// 特权激活（03 §2、01 §7.4）：/activate?code=PX-…。已登录直接激活；未登录先登录（知乎一键即注册），
// 登录回来还是这个地址，自动激活，不用再输一遍。
import { computed, ref, watch } from 'vue'
import { account, activate, day } from '../lib/account'
import { linkClick } from '../router'
import LoginForm from '../components/LoginForm.vue'

const code = new URLSearchParams(location.search).get('code') ?? ''
const here = location.pathname + location.search
const state = ref<'idle' | 'working' | 'done' | 'error'>('idle')
const message = ref('')
const user = computed(() => account.me?.user ?? null)

async function run() {
  if (!code || state.value !== 'idle') return
  state.value = 'working'
  try {
    const r = await activate(code)
    message.value = `特权已开通（${r.note}），有效到 ${day(r.privileged_until)}。每天可以深研 50 次、快答 300 次、追问 300 次。`
    state.value = 'done'
  } catch (e) {
    message.value = (e as Error).message
    state.value = 'error'
  }
}
watch(user, (u) => { if (u) run() }, { immediate: true })
</script>

<template>
  <section class="wrap act">
    <div class="label">activate · 特权激活</div>
    <h1>{{ state === 'done' ? '已开通特权' : '开通 Parallax 特权' }}</h1>
    <p v-if="!code" class="lead">链接里没有激活码。可以登录后在右上角的账户菜单里输入。</p>
    <template v-else-if="!account.me">
      <p class="lead mono dim">正在读取登录状态…</p>
    </template>
    <template v-else-if="!user">
      <p class="lead">激活码 <code>{{ code.toUpperCase() }}</code>。登录后会自动开通，第一次用知乎登录会自动建好账号。</p>
      <div class="box"><LoginForm :next="here" /></div>
    </template>
    <template v-else>
      <p class="lead" :class="{ bad: state === 'error' }">
        {{ state === 'working' || state === 'idle' ? '正在开通…' : message }}
      </p>
      <a class="btn" href="/" @click="linkClick($event, '/')">去首页</a>
    </template>
  </section>
</template>

<style scoped>
.act { padding: 16vh 24px 20vh; max-width: 560px; }
h1 { font-size: 34px; margin: 10px 0 16px; }
.lead { font-size: 15px; line-height: 1.8; color: var(--ink-2); margin: 0 0 22px; }
.lead.bad { color: var(--opp-text); }
.dim { color: var(--ink-3); font-size: 12px; }
code { font: 13px var(--mono); padding: 1px 6px; border-radius: 4px; color: var(--amber); border: 1px solid rgba(var(--amber-rgb), .4); }
.box { max-width: 340px; padding: 18px; border-radius: 8px; background: rgba(var(--bg2), .7); border: 1px solid var(--line); }
</style>
