// 账户状态（规格 01 §7、03 §3 顶栏）：账户在主站 copylee.cn，Parallax 只管会话与额度。
// 登录全程不出现主站页面：知乎登录是几次跳转，邮箱登录在本站登录框里完成。
import { reactive } from 'vue'

export interface Me {
  user: null | { id: string; name: string; avatar: string; zhihu: boolean; privileged: boolean; privileged_until: number | null }
  tier: 'guest' | 'user' | 'privileged'
  limits: { deep: number; quick: number; ask: number }
  used: { deep: number; quick: number; ask: number }
  login: boolean
}

export const account = reactive<{ me: Me | null; panel: boolean; error: string }>({ me: null, panel: false, error: '' })

async function post<T>(path: string, body: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  } catch { throw new Error('连不上服务器，检查一下网络再试。') }
  const data = await res.json().catch(() => null)
  if (!data?.ok) throw new Error(data?.error?.message ?? '出了点问题，请稍后再试。')
  return data.data as T
}

export async function refreshMe() {
  try {
    const res = await fetch('/api/me', { cache: 'no-store' })
    const data = await res.json()
    if (data?.ok) account.me = data.data
  } catch { /* 账户信息拿不到不影响浏览 */ }
}

/** 知乎一键登录：整页跳转，回来时停在 next（默认当前页）。 */
export function loginZhihu(next = location.pathname + location.search) {
  location.href = '/auth/login?provider=zhihu&next=' + encodeURIComponent(next)
}

/** 已登录账户绑定知乎（01 §7.5）；原先知乎登录自动建的账户会并进来。 */
export function linkZhihu(next = location.pathname + location.search) {
  location.href = '/auth/link?next=' + encodeURIComponent(next)
}

export async function loginPassword(email: string, password: string, otp: string) {
  await post('/api/auth/password', { email, password, otp })
  await refreshMe()
}

export async function logout() {
  await post('/api/auth/logout', {})
  await refreshMe()
}

export async function activate(code: string) {
  const r = await post<{ privileged_until: number; note: string }>('/api/activate', { code })
  await refreshMe()
  return r
}

export const day = (ts: number | null | undefined) =>
  ts ? new Date(ts * 1000).toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric' }) : ''

// 登录失败时后端把原因放在 ?login_error= 里送回原页面：读出来、从地址栏去掉、打开登录框显示
{
  const params = new URLSearchParams(location.search)
  const err = params.get('login_error')
  if (err) {
    params.delete('login_error')
    const qs = params.toString()
    history.replaceState(history.state, '', location.pathname + (qs ? '?' + qs : '') + location.hash)
    account.error = err
    account.panel = true
  }
}
refreshMe()
