import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { homePathFor, ROLES } from '@/constants/navigation'
import { api } from '@/services'

const KEY = 'vericite.role'

// 骨架阶段一律用中性占位，不写任何真实姓名
const DISPLAY_NAME = {
  author: '示例作者',
  reviewer: '示例核查员',
  editor: '示例终审编辑',
  admin: '示例管理员',
}

/**
 * 会话。骨架阶段只记角色，不做密码校验——登录页就是选身份。
 * 接后端时把 login() 换成 POST /api/auth/login，role 从 JWT 里解出来，
 * 其余页面一行都不用改。
 */
export const useSessionStore = defineStore('session', () => {
  const role = ref(localStorage.getItem(KEY) || '')

  const info = computed(() => ROLES[role.value] || null)
  const label = computed(() => info.value?.label || '')
  const menu = computed(() => info.value?.menu || [])
  const userName = computed(() => DISPLAY_NAME[role.value] || '')
  const isReady = computed(() => Boolean(info.value))
  const home = computed(() => homePathFor(role.value))

  async function login(code) {
    if (!ROLES[code]) return
    await api.login(code)
    role.value = code
    localStorage.setItem(KEY, code)
  }

  function logout() {
    role.value = ''
    localStorage.removeItem(KEY)
  }

  return { role, info, label, menu, userName, isReady, home, login, logout }
})
