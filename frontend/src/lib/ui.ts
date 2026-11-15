// 全局界面状态。immersive：议题页的星图视图与分析中，页头收成左上角一枚悬浮小标，页脚隐藏，画面铺满整屏。
import { reactive, watch } from 'vue'

export const ui = reactive({ immersive: false })

watch(() => ui.immersive, on => {
  document.documentElement.style.setProperty('--top-h', on ? '0px' : '57px')
  document.documentElement.classList.toggle('immersive', on)
}, { immediate: true })

/** 结果页默认用星图视图；选过阅读视图的人下次还是阅读视图 */
export function savedView(): 'map' | 'read' {
  try { return localStorage.getItem('parallax.view') === 'read' ? 'read' : 'map' } catch { return 'map' }
}
export function saveView(v: 'map' | 'read') {
  try { localStorage.setItem('parallax.view', v) } catch { /* 存不了就算了 */ }
}
