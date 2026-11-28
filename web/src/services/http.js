/**
 * 真实后端实现。后端尚未编写，这里先把接口契约定下来，
 * FastAPI 照着这几个路由实现即可，前端一行都不用改。
 *
 * 切换方式：web/.env 里写 VITE_API_MODE=http（见 services/index.js）。
 *
 * 约定：
 *   - 错误响应按 FastAPI 的 {"detail": "..."} 取消息；
 *   - 204 视为无返回体；
 *   - 时间统一由服务端生成并回传，前端不本地造时间戳（否则多端不同步）。
 */
const BASE = import.meta.env.VITE_API_BASE || ''

async function request(path, { method = 'GET', body } = {}) {
  const res = await fetch(BASE + path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })

  if (!res.ok) {
    let detail = ''
    try {
      const data = await res.json()
      detail = data?.detail || ''
    } catch {
      /* 响应不是 JSON，忽略 */
    }
    throw new Error(detail || `请求失败（${res.status}）`)
  }

  if (res.status === 204) return null
  return res.json()
}

export const httpApi = {
  login: (role) => request('/api/auth/login', { method: 'POST', body: { role } }),

  bootstrap: () => request('/api/bootstrap'),

  decide: (msId, no, payload) =>
    request(`/api/manuscripts/${msId}/entries/${no}/decide`, { method: 'POST', body: payload }),

  refill: (msId, no, patch) =>
    request(`/api/manuscripts/${msId}/entries/${no}/refill`, { method: 'POST', body: { patch } }),

  issue: (msId, payload) =>
    request(`/api/manuscripts/${msId}/issue`, { method: 'POST', body: payload }),

  updateRule: (patch) => request('/api/rules', { method: 'PATCH', body: patch }),
}
