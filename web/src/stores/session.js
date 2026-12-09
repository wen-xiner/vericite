import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { homePathFor, ROLES } from '@/constants/navigation'
import { api } from '@/services'

const KEY_ROLE = 'vericite.role' // 路由守卫读这个，保持独立
const KEY_SESSION = 'vericite.session'

// 骨架阶段一律用中性占位，不写任何真实姓名
const FALLBACK_NAME = {
  reader: '示例读者',
  author: '示例作者',
  reviewer: '示例核查员',
  editor: '示例终审编辑',
  admin: '示例管理员',
}

function loadSession() {
  try {
    return JSON.parse(localStorage.getItem(KEY_SESSION) || 'null')
  } catch {
    return null
  }
}

/**
 * 会话。
 *
 * 登录是真校验账号密码的（后端 pbkdf2 比对），但**不签发 token**：
 * 本地只记 userId / role / name，接口不校验凭证。密码绝不落 localStorage。
 * 这条边界在 README「已知边界」里写清楚了，别在论文里写成「已实现鉴权」。
 */
export const useSessionStore = defineStore('session', () => {
  const saved = loadSession()
  const role = ref(saved?.role || localStorage.getItem(KEY_ROLE) || '')
  const roles = ref(saved?.roles || (saved?.role ? [saved.role] : []))
  const userId = ref(saved?.userId || 0)
  // 老会话（只存过 role）没有 name，用占位名兜底，避免顶栏空一块
  const userName = ref(saved?.name || FALLBACK_NAME[role.value] || '')

  const info = computed(() => ROLES[role.value] || null)
  const label = computed(() => info.value?.label || '')
  const menu = computed(() => info.value?.menu || [])
  const isReady = computed(() => Boolean(info.value))
  const home = computed(() => homePathFor(role.value))

  /** 登录/注册成功后的统一落点：会话、localStorage、路由守卫键一次写完 */
  function applySession(res) {
    if (!ROLES[res.role]) throw new Error(`账号角色「${res.role}」未在系统中定义`)
    role.value = res.role
    roles.value = res.roles || [res.role]
    userId.value = res.userId || 0
    userName.value = res.name || FALLBACK_NAME[res.role] || ''
    localStorage.setItem(KEY_ROLE, res.role)
    localStorage.setItem(
      KEY_SESSION,
      JSON.stringify({
        role: res.role,
        roles: roles.value,
        userId: userId.value,
        name: userName.value,
      })
    )
    return res
  }

  async function login({ username, password }) {
    const res = await api.login({ username, password })
    return applySession(res)
  }

  /** 注册成功直接进系统，省掉「注册完再登录一次」 */
  async function register(payload) {
    const res = await api.register(payload)
    return applySession(res)
  }

  function logout() {
    role.value = ''
    roles.value = []
    userId.value = 0
    userName.value = ''
    localStorage.removeItem(KEY_ROLE)
    localStorage.removeItem(KEY_SESSION)
  }

  return {
    role,
    roles,
    userId,
    userName,
    info,
    label,
    menu,
    isReady,
    home,
    login,
    register,
    logout,
  }
})
