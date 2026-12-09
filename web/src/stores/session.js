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
 * 会话。骨架阶段只记身份，不做密码校验——登录页就是选身份。
 *
 * 存 role / name / userId 三项：页面判断"这篇稿件是不是我的"要用 userId，
 * 不能拿显示名比，更不能写死某个 ID。
 * 接后端后 login() 换成带密码的接口，token 也在这里落地，其余代码不用动。
 */
export const useSessionStore = defineStore('session', () => {
  const saved = loadSession()
  const role = ref(saved?.role || localStorage.getItem(KEY_ROLE) || '')
  const userId = ref(saved?.userId || 0)
  // 老会话（只存过 role）没有 name，用占位名兜底，避免顶栏空一块
  const userName = ref(saved?.name || FALLBACK_NAME[role.value] || '')

  const info = computed(() => ROLES[role.value] || null)
  const label = computed(() => info.value?.label || '')
  const menu = computed(() => info.value?.menu || [])
  const isReady = computed(() => Boolean(info.value))
  const home = computed(() => homePathFor(role.value))

  async function login(code) {
    if (!ROLES[code]) return
    const res = await api.login(code)
    role.value = code
    userId.value = res?.userId || 0
    userName.value = res?.name || FALLBACK_NAME[code] || ''
    localStorage.setItem(KEY_ROLE, code)
    localStorage.setItem(
      KEY_SESSION,
      JSON.stringify({ role: code, userId: userId.value, name: userName.value })
    )
  }

  function logout() {
    role.value = ''
    userId.value = 0
    userName.value = ''
    localStorage.removeItem(KEY_ROLE)
    localStorage.removeItem(KEY_SESSION)
  }

  return { role, userId, userName, info, label, menu, isReady, home, login, logout }
})
