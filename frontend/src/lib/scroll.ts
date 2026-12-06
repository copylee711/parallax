// 滚动位置与页面可滚动高度的缓存（规格 05 §8）。
// 在帧回调里读 scrollY / scrollHeight 时，如果同一帧前面有人改过样式，浏览器要先同步重算样式和布局（强制回流），
// 首页滚动时这曾占掉一半以上的主线程。这里只在 scroll 事件里读一次 scrollY（那时布局是干净的），
// 页面高度用 ResizeObserver 记下；各处帧回调只读这两个数，不碰布局。
export const page = { y: scrollY, max: 0 }

function measure() { page.max = Math.max(0, document.documentElement.scrollHeight - innerHeight) }

addEventListener('scroll', () => { page.y = scrollY }, { passive: true, capture: true })
addEventListener('resize', measure)
if ('ResizeObserver' in window) new ResizeObserver(measure).observe(document.documentElement)
measure()
