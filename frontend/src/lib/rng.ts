// 可复现的随机数：同一个种子（通常是回答 id）永远得到同一串数，星的位置因此在每次打开、每个页面都一样。
// 单独成文件，首页的迷你星图用得到它，又不必把 three.js 拉进首屏。
export function rand(seed: string) {
  let h = 2166136261
  for (let i = 0; i < seed.length; i++) h = Math.imul(h ^ seed.charCodeAt(i), 16777619)
  return () => {
    h = Math.imul(h ^ (h >>> 15), 2246822507)
    h = Math.imul(h ^ (h >>> 13), 3266489909)
    return ((h ^= h >>> 16) >>> 0) / 4294967296
  }
}
export function gauss(r: () => number) {
  return Math.sqrt(-2 * Math.log(r() + 1e-9)) * Math.cos(2 * Math.PI * r())
}

/** 星球半径：按这一方回答获得的赞同总数占比（声量）开方，结果星图和首页迷你星图共用 */
export function planetRadii(camps: { id: string }[], answers: { camp: string | null; votes: number }[]) {
  const votes = camps.map(c => answers.filter(a => a.camp === c.id).reduce((s, a) => s + a.votes, 0))
  const total = votes.reduce((s, v) => s + v, 0) || 1
  return votes.map(v => 0.45 + 1.25 * Math.sqrt(v / total))
}

/** 赞同数写短：12345 → 1.2万 */
export function shortVotes(v: number) { return v >= 10000 ? (v / 10000).toFixed(1).replace(/\.0$/, '') + '万' : String(v) }

export const BAND_KEYS = ['2012-2015', '2016-2018', '2019-2020', '2021-2022', '2023-2024', 'recent']

/** 巡星最后"分阵营"那一刻每颗星的位置（lib/voyage.ts 的算法），结果星图从这里接着动，两段画面才连得上 */
export function voyageCluster(id: string): [number, number, number] {
  const r = rand(id)
  r(); gauss(r); gauss(r)   // 跳过按年份排开时用掉的那几个数
  return [(r() < 0.5 ? -3 : 3) + gauss(r) * 0.75, gauss(r) * 0.6, gauss(r) * 0.75]
}
