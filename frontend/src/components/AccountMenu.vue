<script setup lang="ts">
// 页头右侧的登录 / 账户菜单（03 §3 顶栏、01 §7）。
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { account, activate, day, linkZhihu, logout, refreshMe } from '../lib/account'
import LoginForm from './LoginForm.vue'

const root = ref<HTMLElement>()
const me = computed(() => account.me)
const user = computed(() => me.value?.user ?? null)
const code = ref('')
const note = ref('')
const busy = ref(false)

function toggle() {
  account.panel = !account.panel
  if (account.panel) { refreshMe(); note.value = '' }
  else account.error = ''
}
function close() { account.panel = false; account.error = '' }
function onDoc(e: MouseEvent) { if (account.panel && root.value && !root.value.contains(e.target as Node)) close() }
function onKey(e: KeyboardEvent) { if (e.key === 'Escape' && account.panel) close() }
onMounted(() => { document.addEventListener('mousedown', onDoc); addEventListener('keydown', onKey) })
onBeforeUnmount(() => { document.removeEventListener('mousedown', onDoc); removeEventListener('keydown', onKey) })
// 刚登录成功（用户从无到有）时收起；打开菜单时刷新账户信息会换一个新对象，不能因此关掉
watch(() => user.value?.id, (id, old) => { if (id && !old && account.panel && !account.error) close() })

const left = (k: 'deep' | 'quick' | 'ask') => me.value ? Math.max(0, me.value.limits[k] - me.value.used[k]) : 0

async function redeem() {
  if (busy.value || !code.value.trim()) return
  busy.value = true; account.error = ''; note.value = ''
  try {
    const r = await activate(code.value)
    note.value = `特权已开通（${r.note}），到 ${day(r.privileged_until)}。`
    code.value = ''
  } catch (e) { account.error = (e as Error).message } finally { busy.value = false }
}
async function out() { await logout(); close() }
</script>

<template>
  <div ref="root" class="acct">
    <button type="button" class="trigger" :aria-label="user ? user.name + (user.privileged ? '，特权账户' : '，账户') : '登录'" :aria-expanded="account.panel" @click="toggle">
      <template v-if="user">
        <img v-if="user.avatar" :src="user.avatar" alt="" referrerpolicy="no-referrer">
        <span v-else class="ph">{{ user.name.slice(0, 1) }}</span>
        <span class="nm">{{ user.name }}</span>
        <svg v-if="user.privileged" class="vip" width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
          <title>特权账户</title>
          <path d="m12 2 3.1 6.5 7.1 1-5.15 5.05L18.3 22 12 18.5 5.7 22l1.25-7.45L1.8 9.5l7.1-1Z" />
        </svg>
      </template>
      <span v-else class="mono in">登录</span>
    </button>
    <Transition name="pop">
      <div v-if="account.panel" class="panel" role="dialog" aria-label="账户">
        <template v-if="user && me">
          <div class="who">
            <b>{{ user.name }}</b>
            <span class="mono tag" :class="{ priv: user.privileged }">
              {{ user.privileged ? `特权 · 到 ${day(user.privileged_until)}` : user.zhihu ? '知乎账号' : 'copylee.cn 账号' }}
            </span>
          </div>
          <div class="quota">
            <span class="mono lab">今天还能用</span>
            <div class="row"><span>深研</span><b>{{ left('deep') }}</b><i>/ {{ me.limits.deep }}</i></div>
            <div class="row"><span>快答</span><b>{{ left('quick') }}</b><i>/ {{ me.limits.quick }}</i></div>
            <div class="row"><span>追问</span><b>{{ left('ask') }}</b><i>/ {{ me.limits.ask }}</i></div>
          </div>
          <p v-if="account.error" class="err" role="alert">{{ account.error }}</p>
          <p v-if="note" class="ok">{{ note }}</p>
          <form class="code" @submit.prevent="redeem">
            <input v-model="code" placeholder="激活码 PX-XXXX-XXXX" autocomplete="off" spellcheck="false" aria-label="激活码">
            <button class="btn ghost" type="submit" :disabled="busy || !code.trim()">激活</button>
          </form>
          <div v-if="!user.zhihu" class="link">
            <button type="button" class="zhihu" @click="linkZhihu()"><span class="zh" aria-hidden="true">知</span>绑定知乎</button>
            <span>绑好后用知乎登录也进这个账户；之前用知乎登录建的账户会并进来。</span>
          </div>
          <button type="button" class="logout mono" @click="out">退出登录</button>
        </template>
        <template v-else>
          <p class="title">登录 Parallax</p>
          <p class="sub">登录后每天可以深研 10 次、快答 60 次、追问 80 次（未登录是 5、30、40 次）。</p>
          <LoginForm @done="close" />
        </template>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.acct { position: relative; display: flex; align-items: stretch; border-right: 1px solid var(--line); }
.trigger { all: unset; cursor: pointer; display: flex; align-items: center; gap: 8px; padding: 0 18px; color: var(--ink-2); max-width: 200px; }
.trigger:hover { color: var(--ink); }
.trigger:focus-visible { outline: 2px solid var(--sup); outline-offset: -2px; }
.trigger img, .ph { width: 24px; height: 24px; border-radius: 50%; flex: none; object-fit: cover; }
.ph { display: grid; place-items: center; font-size: 12px; background: rgba(var(--camp-a-rgb), .2); color: var(--ink); }
.nm { font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.in { font-size: 12px; }
.vip { flex: none; fill: var(--amber); stroke: var(--amber); stroke-linejoin: round; filter: drop-shadow(0 0 4px rgba(var(--amber-rgb), .3)); }
.panel { position: absolute; top: calc(100% + 8px); right: 8px; width: 300px; padding: 16px; border-radius: 8px; z-index: 60;
  background: rgba(var(--bg2), .985); border: 1px solid rgba(var(--fg), .16); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
  box-shadow: 0 12px 48px rgba(var(--shadow-rgb), .35); display: flex; flex-direction: column; gap: 12px; }
.pop-enter-active { transition: opacity .25s, transform .35s cubic-bezier(.16, 1, .3, 1); }
.pop-leave-active { transition: opacity .15s; }
.pop-enter-from { opacity: 0; transform: translateY(-6px); }
.pop-leave-to { opacity: 0; }
.title { margin: 0; font-size: 15px; color: var(--ink); }
.sub { margin: -6px 0 0; font-size: 12.5px; line-height: 1.6; color: var(--ink-3); }
.who { display: flex; flex-direction: column; gap: 4px; }
.who b { font-weight: 500; font-size: 15px; color: var(--ink); }
.tag { font-size: 11px; color: var(--ink-3); }
.tag.priv { color: var(--amber); }
.quota { display: flex; flex-direction: column; gap: 4px; padding: 10px 12px; border-radius: 6px; background: rgba(var(--hi), .03); border: 1px solid var(--line); }
.lab { font-size: 10.5px; color: var(--ink-3); margin-bottom: 2px; }
.row { display: flex; align-items: baseline; gap: 6px; font-size: 13px; color: var(--ink-2); }
.row span { flex: 1; }
.row b { font-weight: 500; color: var(--ink); font-variant-numeric: tabular-nums; }
.row i { font-style: normal; font-size: 11.5px; color: var(--ink-3); width: 44px; }
.code { display: flex; gap: 6px; }
.code input { flex: 1; min-width: 0; font: 12.5px var(--mono); padding: 8px 9px; border-radius: 6px; color: var(--ink);
  background: rgba(var(--hi), .04); border: 1px solid var(--line); text-transform: uppercase; }
.code input:focus { outline: none; border-color: var(--amber); }
.code .btn { padding: 6px 12px; }
.err { margin: 0; font-size: 12.5px; color: var(--opp-text); }
.ok { margin: 0; font-size: 12.5px; color: var(--sup-text); }
.link { display: flex; flex-direction: column; gap: 6px; font-size: 11.5px; line-height: 1.6; color: var(--ink-3); }
.link .zhihu { all: unset; box-sizing: border-box; cursor: pointer; display: flex; align-items: center; justify-content: center; gap: 8px;
  height: 34px; border-radius: 6px; font-size: 13px; font-weight: 500; color: #fff; background: #1772f6; transition: filter .2s; }
.link .zhihu:hover { filter: brightness(1.1); }
.link .zhihu:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
.link .zh { display: grid; place-items: center; width: 17px; height: 17px; border-radius: 3px; background: #fff; color: #1772f6; font-size: 11px; font-weight: 700; }
.logout { all: unset; cursor: pointer; align-self: flex-start; font-size: 11.5px; color: var(--ink-3); }
.logout:hover { color: var(--ink); }
@media (max-width: 640px) {
  .nm { display: none; }
  .trigger { gap: 6px; padding: 0 12px; }
  .panel { position: fixed; top: 64px; left: 8px; right: 8px; width: auto; }
}
</style>
