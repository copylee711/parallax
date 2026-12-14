/// <reference types="vite/client" />

// 离线演示版的数据快照（vite.config.ts 里的插件提供；没有快照时为 null）
declare module 'virtual:offline-data' {
  const data: unknown
  export default data
}
