<script setup lang="ts">
// 登录框（03 §3 顶栏）：主按钮知乎一键登录（首次即注册）；已有 copylee.cn 账号的人展开邮箱登录。
// next：登录完成后回到哪里，默认当前页。
import { nextTick, ref } from 'vue'
import { account, loginPassword, loginZhihu } from '../lib/account'

const props = defineProps<{ next?: string }>()
const emit = defineEmits<{ done: [] }>()

const mail = ref(false)
const email = ref('')
const password = ref('')
const otp = ref('')
const needOtp = ref(false)
const busy = ref(false)
const otpBox = ref<HTMLInputElement>()

async function submit() {
  if (busy.value) return
  busy.value = true
  account.error = ''
  try {
    await loginPassword(email.value.trim(), password.value, otp.value.trim())
    password.value = otp.value = ''
    emit('done')
  } catch (e) {
    const msg = (e as Error).message
    if (msg.includes('两步验证码') && !needOtp.value) {
      needOtp.value = true
      nextTick(() => otpBox.value?.focus())
    } else account.error = msg
  } finally { busy.value = false }
}
</script>

<template>
  <div class="login">
    <p v-if="account.error" class="err" role="alert">{{ account.error }}</p>
    <button type="button" class="zhihu" @click="loginZhihu(props.next)">
      <span class="zh" aria-hidden="true">知</span>知乎一键登录
    </button>
    <p class="hint">第一次用知乎登录会自动建好账号。</p>
    <button v-if="!mail" type="button" class="more mono" @click="mail = true">用 copylee.cn 邮箱登录 ›</button>
    <form v-else class="mail" @submit.prevent="submit">
      <input v-model="email" type="email" autocomplete="username" placeholder="邮箱" required>
      <input v-model="password" type="password" autocomplete="current-password" placeholder="密码" required>
      <input v-if="needOtp" ref="otpBox" v-model="otp" inputmode="numeric" autocomplete="one-time-code" placeholder="两步验证码或恢复码" required>
      <button class="btn" type="submit" :disabled="busy">{{ busy ? '登录中…' : '登录' }}</button>
    </form>
  </div>
</template>

<style scoped>
.login { display: flex; flex-direction: column; gap: 10px; }
.err { margin: 0; padding: 8px 10px; border-radius: 6px; font-size: 13px; line-height: 1.6; color: var(--opp-text);
  background: rgba(var(--opp-rgb), .1); border: 1px solid rgba(var(--opp-rgb), .3); }
.zhihu { all: unset; box-sizing: border-box; cursor: pointer; display: flex; align-items: center; justify-content: center; gap: 10px;
  height: 42px; border-radius: 6px; font-size: 14.5px; font-weight: 500; color: #fff; background: #1772f6; transition: filter .2s, transform .2s; }
.zhihu:hover { filter: brightness(1.1); transform: translateY(-1px); }
.zhihu:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
.zh { display: grid; place-items: center; width: 20px; height: 20px; border-radius: 4px; background: #fff; color: #1772f6; font-size: 13px; font-weight: 700; }
.hint { margin: -2px 0 2px; font-size: 12px; color: var(--ink-3); text-align: center; }
.more { all: unset; cursor: pointer; align-self: center; font-size: 11.5px; color: var(--ink-2); }
.more:hover { color: var(--ink); }
.mail { display: flex; flex-direction: column; gap: 8px; padding-top: 10px; border-top: 1px solid var(--line); }
.mail input { font: inherit; font-size: 14px; padding: 9px 10px; border-radius: 6px; color: var(--ink);
  background: rgba(var(--hi), .04); border: 1px solid var(--line); }
.mail input:focus { outline: none; border-color: var(--camp-a); }
.mail .btn { justify-content: center; }
</style>
