// v-reveal：元素滚进视口时才淡入上浮，一屏只出现正在看的那一块，避免结果页一次性铺满。
// 用法：v-reveal 或 v-reveal="120"（延迟毫秒，用来做同组卡片的错落）。减少动效时直接显示。
import type { Directive } from 'vue'

const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
const io = 'IntersectionObserver' in window
  ? new IntersectionObserver(entries => {
    for (const e of entries) {
      if (!e.isIntersecting) continue
      e.target.classList.add('in')
      io!.unobserve(e.target)
    }
  }, { rootMargin: '0px 0px -12% 0px', threshold: 0.08 })
  : null

export const reveal: Directive<HTMLElement, number | undefined> = {
  mounted(el, b) {
    if (reduced || !io) return
    el.classList.add('reveal')
    if (b.value) el.style.transitionDelay = b.value + 'ms'
    io.observe(el)
  },
  unmounted(el) { io?.unobserve(el) },
}
