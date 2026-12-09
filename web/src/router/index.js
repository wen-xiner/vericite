import { createRouter, createWebHashHistory } from 'vue-router'
import AppShell from '@/layouts/AppShell.vue'
import { homePathFor } from '@/constants/navigation'

/**
 * 骨架阶段用 hash 路由：dist 丢到任意静态服务、甚至直接打开都能跑，
 * 不需要服务端配 history fallback。
 * 等前端交给 FastAPI 托管（或改用 Nginx）时，把这里换成 createWebHistory，
 * 同时给后端加一条 /* -> index.html 的兜底即可。
 *
 * meta.roles 是路由层的第一道闸；接口层还要再判一次（见方案说明「权限校验在
 * 路由层与数据层同时进行」）。
 */
const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { public: true, title: '登录' },
  },
  {
    path: '/register',
    name: 'register',
    component: () => import('@/views/RegisterView.vue'),
    meta: { public: true, title: '注册' },
  },
  {
    path: '/',
    component: AppShell,
    children: [
      {
        path: '',
        name: 'home',
        redirect: () => homePathFor(localStorage.getItem('vericite.role')),
      },
      {
        path: 'ask',
        name: 'ask',
        component: () => import('@/views/AskView.vue'),
        meta: { title: '提问', roles: ['reader'] },
      },
      {
        path: 'manuscripts',
        name: 'manuscripts',
        component: () => import('@/views/ManuscriptListView.vue'),
        meta: { title: '稿件' },
      },
      {
        path: 'manuscripts/new',
        name: 'upload',
        component: () => import('@/views/UploadView.vue'),
        meta: { title: '上传稿件', roles: ['author', 'reviewer'] },
      },
      {
        path: 'manuscripts/:id',
        name: 'manuscript',
        component: () => import('@/views/ManuscriptDetailView.vue'),
        meta: { title: '稿件详情' },
      },
      {
        path: 'manuscripts/:id/task',
        name: 'task',
        component: () => import('@/views/TaskProgressView.vue'),
        meta: { title: '核验进度' },
      },
      {
        path: 'manuscripts/:id/report',
        name: 'report',
        component: () => import('@/views/ReportView.vue'),
        meta: { title: '核查报告' },
      },
      {
        path: 'review',
        name: 'review',
        component: () => import('@/views/ReviewQueueView.vue'),
        meta: { title: '待办队列', roles: ['reviewer'] },
      },
      {
        // 工作台是逐条推进的，路由带上条目号，刷新能回到同一条
        path: 'review/:msId/:no',
        name: 'workbench',
        component: () => import('@/views/ReviewWorkbenchView.vue'),
        meta: { title: '复核工作台', roles: ['reviewer'] },
      },
      {
        path: 'entries/unparsed',
        name: 'unparsed',
        component: () => import('@/views/UnparsedEntriesView.vue'),
        meta: { title: '待补录清单', roles: ['reviewer'] },
      },
      {
        path: 'admin/stats',
        name: 'stats',
        component: () => import('@/views/admin/StatsView.vue'),
        meta: { title: '统计看板', roles: ['admin'] },
      },
      {
        path: 'admin/rules',
        name: 'rules',
        component: () => import('@/views/admin/RulesView.vue'),
        meta: { title: '规则与阈值', roles: ['admin'] },
      },
      {
        path: 'admin/audit',
        name: 'audit',
        component: () => import('@/views/admin/AuditView.vue'),
        meta: { title: '审计日志', roles: ['admin'] },
      },
      {
        path: ':pathMatch(.*)*',
        name: 'not-found',
        component: () => import('@/views/NotFoundView.vue'),
        meta: { title: '页面不存在' },
      },
    ],
  },
]

const router = createRouter({
  history: createWebHashHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach((to) => {
  const role = localStorage.getItem('vericite.role')
  if (to.meta.public) {
    // 已登录还去登录/注册页，直接回首页
    const home = role ? homePathFor(role) : null
    return role && (to.name === 'login' || to.name === 'register') ? home : true
  }
  if (!role) return { name: 'login', query: { redirect: to.fullPath } }

  const allow = to.meta.roles
  if (allow && !allow.includes(role)) {
    // 越权访问不提示「无权限」，直接送回本角色首页，避免暴露页面存在性
    return homePathFor(role)
  }
  return true
})

export default router
