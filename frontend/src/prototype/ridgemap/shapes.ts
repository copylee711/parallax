// PROTOTYPE — 命题类型的外形编码（事实圆、价值菱形、定义方、预测三角），颜色之外的第二种编码。
import type { Prop } from './data'

export function shape(type: Prop['type'], cx: number, cy: number, r: number): string {
  switch (type) {
    case 'fact':
      return `M${cx - r},${cy}a${r},${r} 0 1,0 ${2 * r},0a${r},${r} 0 1,0 ${-2 * r},0`
    case 'value':
      return `M${cx},${cy - r * 1.25}L${cx + r * 1.25},${cy}L${cx},${cy + r * 1.25}L${cx - r * 1.25},${cy}Z`
    case 'definition':
      return `M${cx - r},${cy - r}h${2 * r}v${2 * r}h${-2 * r}Z`
    case 'prediction':
      return `M${cx},${cy - r * 1.3}L${cx + r * 1.2},${cy + r * 0.8}L${cx - r * 1.2},${cy + r * 0.8}Z`
  }
}

export const nodeR = (p: Prop) => 4 + Math.sqrt(p.mentions) * 1.3
