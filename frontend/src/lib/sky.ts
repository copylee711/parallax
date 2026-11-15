// 全站星空背景的“遥控器”（规格 05 §7）：页面上的动作通过这里告诉背景该做什么动画。
// 背景组件 SpaceBackdrop 每帧读取这里的状态；页面只调用下面几个函数，不碰画布。
//   skyFocus(el)   输入框获得焦点：周围的星被慢慢吸过去，外面转一圈虚线轨道（el 为 null 时松开）
//   skyPulse(x, y) 打字、点击：在那个位置迸出几颗火花
//   skyWarp()      起航：所有星拉成光线，像跃迁
export interface FocusRect { x: number; y: number; w: number; h: number }
export interface Pulse { x: number; y: number; t: number; n: number; ring: boolean }

export const skyState = {
  focus: null as HTMLElement | null,
  pulses: [] as Pulse[],
  warpAt: -1e9,
}

export function skyFocus(el: HTMLElement | null) { skyState.focus = el }

export function skyPulse(x: number, y: number, n = 4, ring = false) {
  if (skyState.pulses.length > 40) skyState.pulses.shift()
  skyState.pulses.push({ x, y, t: performance.now(), n, ring })
}

export function skyWarp() { skyState.warpAt = performance.now() }

export const WARP_MS = 1600
