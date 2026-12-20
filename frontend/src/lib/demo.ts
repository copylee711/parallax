import snapshot from 'virtual:offline-data'

// 只读取离线构建内嵌的目录。线上虚拟模块导出 null。
const data = snapshot as null | {
  topics: Record<string, { id: string; question: string }>
  quickByQuestion: Record<string, string>
}
/** 赛后线上存档：数据是静态的，不能分析新问题、追问、登录 */
export const archive = import.meta.env.MODE === 'archive'
/** 离线演示版或线上存档：接口都由 offline.ts 用快照应答 */
export const offline = import.meta.env.MODE === 'offline' || archive
export const normalizeQuestion = (s: string) => s.replace(/[\s\p{P}]/gu, '').toLowerCase()
export const catalog = {
  quick: Object.keys(data?.quickByQuestion ?? {}),
  deep: Object.values(data?.topics ?? {}).map(t => t.question),
}
export const demo = data?.topics.t_6561db4591 ?? Object.values(data?.topics ?? {})[0]
  ?? { id: 't_6561db4591', question: 'AI 会让程序员失业吗？' }
export const demoPath = '/t/' + demo.id + '?preview=1'

/** 在收录的问题里找：先精确，再互相包含（存档里输入一半也能找到），取最短的那个 */
export function findArchived(kind: 'quick' | 'deep', text: string): string | null {
  const q = normalizeQuestion(text)
  if (!q) return null
  const list = catalog[kind]
  const exact = list.find(item => normalizeQuestion(item) === q)
  if (exact || !archive || q.length < 2) return exact ?? null
  const near = list.filter(item => { const n = normalizeQuestion(item); return n.includes(q) || q.includes(n) })
  return near.sort((a, b) => a.length - b.length)[0] ?? null
}
