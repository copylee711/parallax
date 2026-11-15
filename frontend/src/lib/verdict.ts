// 一句话结论的拆分。模型按"共识是……；真正吵的是……"的句式写 one_liner（规格 02 compose）。
// 界面上把固定的句式词换成等宽标签（共识 / 核心分歧），只把内容当正文，读起来更像结论而不是一句话。
// 拆不出来就整句原样显示。
export interface VerdictPart { key: 'consensus' | 'dispute' | 'note'; tag: string; text: string }

const RULES: [RegExp, VerdictPart['key'], string][] = [
  [/^(?:双方|大家|各方)?(?:的)?共识(?:是|在于|：|:)\s*/, 'consensus', '共识'],
  [/^(?:真正|主要|核心)?(?:吵的|争的|分歧|争议)(?:是|在于|：|:)\s*/, 'dispute', '核心分歧'],
]

export function splitVerdict(s: string | null | undefined): VerdictPart[] | null {
  if (!s) return null
  // 有时模型用逗号连接两半句：在句式词前面补一个分号再拆
  const segs = s.replace(/[，,]\s*(?=(?:真正|主要|核心)?(?:吵的|争的|分歧|争议)(?:是|在于))/g, '；').split(/[；;]/).map(x => x.trim().replace(/[。.]$/, '')).filter(Boolean)
  const out: VerdictPart[] = []
  for (const seg of segs) {
    const hit = RULES.find(([re]) => re.test(seg))
    if (hit) out.push({ key: hit[1], tag: hit[2], text: seg.replace(hit[0], '') })
    else out.push({ key: 'note', tag: '', text: seg })
  }
  return out.some(p => p.key !== 'note') ? out : null
}
