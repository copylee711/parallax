// 你站哪边的出题规则（规格 03 §6，与后端 pipeline/quiz.py questions 一致）：
// 分歧里的命题按顺序取，最多 5 条；不足 3 条用表态人数最多的命题补齐。口碑、推荐、攻略透镜没有命题，不出题。
import type { Topic } from '../api'

const NO_QUIZ = new Set(['review', 'pick', 'guide'])

export function quizQuestions(t: Topic, limit = 5): string[] {
  if (t.lens && NO_QUIZ.has(t.lens)) return []
  // 没有真实分歧或未形成多阵营的议题不出“你站哪边”，避免全是共识题显得违和
  if (!t.cruxes.length || t.camps.length < 2) return []
  const ids = new Set(t.propositions.map(p => p.id))
  const out = t.cruxes.map(c => c.proposition).filter(id => ids.has(id)).slice(0, limit)
  if (out.length < 3) {
    const rest = t.propositions.filter(p => !out.includes(p.id) && p.support + p.oppose > 0)
      .sort((a, b) => (b.support + b.oppose) - (a.support + a.oppose))
    out.push(...rest.slice(0, 3 - out.length).map(p => p.id))
  }
  return out.length >= 2 ? out : []
}
