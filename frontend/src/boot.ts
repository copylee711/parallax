// 入口最先执行的模块：离线演示版和线上存档在这里同步装好接口拦截，保证任何模块发请求之前就已生效。
// 线上版这里条件恒为假，install 与快照都会被摇树去掉。
import { install } from './offline'

if (import.meta.env.MODE === 'offline' || import.meta.env.MODE === 'archive') install()
