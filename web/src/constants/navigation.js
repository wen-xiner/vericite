/**
 * 四类角色、各角色的导航与首页。
 * 左侧菜单由这里按角色生成，不在页面里硬编码 if (role === 'author')。
 */

export const ROLES = {
  reader: {
    code: 'reader',
    label: '读者 / 研究者',
    desc: '提问、读带引用的回答，逐条查看引用是否可信',
    home: '/ask',
    menu: [
      { label: '提问', to: '/ask' },
    ],
  },
  author: {
    code: 'author',
    label: '作者',
    desc: '上传稿件、查看核查报告、按报告修改后重新提交',
    home: '/manuscripts',
    menu: [
      { label: '我的稿件', to: '/manuscripts' },
      { label: '上传稿件', to: '/manuscripts/new' },
    ],
  },
  reviewer: {
    code: 'reviewer',
    label: '核查员',
    desc: '处理机器标记为需人工确认的条目，给出结论并填写依据',
    home: '/review',
    menu: [
      { label: '待办队列', to: '/review' },
      { label: '待补录清单', to: '/entries/unparsed' },
      { label: '稿件列表', to: '/manuscripts' },
    ],
  },
  editor: {
    code: 'editor',
    label: '终审编辑',
    desc: '审阅完整报告、签发结论、决定稿件是否进入外审',
    home: '/manuscripts',
    menu: [
      { label: '待签发稿件', to: '/manuscripts?status=reviewed' },
      { label: '全部稿件', to: '/manuscripts' },
    ],
  },
  admin: {
    code: 'admin',
    label: '系统管理员',
    desc: '维护核验规则与阈值、配置外部接口、查看审计日志',
    home: '/admin/stats',
    menu: [
      { label: '统计看板', to: '/admin/stats' },
      { label: '规则与阈值', to: '/admin/rules' },
      { label: '审计日志', to: '/admin/audit' },
      { label: '稿件列表', to: '/manuscripts' },
    ],
  },
}

export const ROLE_LIST = Object.values(ROLES)

export function homePathFor(role) {
  return ROLES[role]?.home || '/login'
}

/** 稿件流转状态。与五态是两件事，不要混用、也不要借用五态的颜色。 */
export const MANUSCRIPT_STATUS = {
  uploaded: { label: '待核验' },
  verifying: { label: '核验中' },
  reviewing: { label: '复核中' },
  reviewed: { label: '待签发' },
  issued: { label: '已签发' },
}
