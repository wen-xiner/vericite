/**
 * 服务层门面。页面与 store 只 import 这里的 api，不直接碰 mock 或 fetch。
 *
 * 默认走假数据；后端就绪后在 web/.env 里加一行：
 *   VITE_API_MODE=http
 * 重新构建即可切换，业务代码零改动。
 */
import { mockApi } from './mock'
import { httpApi } from './http'

const mode = import.meta.env.VITE_API_MODE || 'mock'

export const api = mode === 'http' ? httpApi : mockApi

/** 供界面显示「当前数据来自假数据」之类的提示 */
export const apiMode = mode
export const isMockMode = mode !== 'http'
