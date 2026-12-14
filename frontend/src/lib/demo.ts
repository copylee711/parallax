import snapshot from 'virtual:offline-data'

// 只读取离线构建内嵌的目录。线上虚拟模块导出 null。
const data = snapshot as null | {
  topics: Record<string, { id: string; question: string }>
  quickByQuestion: Record<string, string>
}
export const offline = import.meta.env.MODE === 'offline'
export const normalizeQuestion = (s: string) => s.replace(/[\s\p{P}]/gu, '').toLowerCase()
export const catalog = {
  quick: Object.keys(data?.quickByQuestion ?? {}),
  deep: Object.values(data?.topics ?? {}).map(t => t.question),
}
export const demo = data?.topics.t_6561db4591 ?? Object.values(data?.topics ?? {})[0]
  ?? { id: 't_6561db4591', question: 'AI 会让程序员失业吗？' }
export const demoPath = '/t/' + demo.id + '?preview=1'
