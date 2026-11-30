/**
 * 假数据实现的服务层。
 *
 * 这里持有"服务端状态"（db），写操作改 db 并返回结果——跟真实后端的行为一致，
 * 所以页面和 store 都不需要知道现在是假数据还是真接口。
 * 接后端时把 services/index.js 的开关切到 http，这个文件就不参与了。
 */
import { MANUSCRIPTS } from '@/mock/manuscripts'
import { DEFAULT_RULE } from '@/domain/layers'

const clone = (v) => (typeof structuredClone === 'function' ? structuredClone(v) : JSON.parse(JSON.stringify(v)))

function stamp() {
  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

/** 模拟网络往返，让加载态在开发时也能被看到 */
const delay = (ms = 120) => new Promise((r) => setTimeout(r, ms))

const db = {
  manuscripts: clone(MANUSCRIPTS),
  rule: { ...DEFAULT_RULE },
}

function findMs(id) {
  return db.manuscripts.find((m) => m.id === id) || null
}

function findEntry(ms, no) {
  return ms?.entries?.find((e) => e.no === Number(no)) || null
}

// 与 server/build_db.py 的种子账号一一对应，方便两边对拍
const DEMO_USERS = {
  author: { userId: 1, name: '示例作者' },
  reviewer: { userId: 2, name: '示例核查员' },
  editor: { userId: 3, name: '示例终审编辑' },
  admin: { userId: 4, name: '示例管理员' },
}

export const mockApi = {
  /** 骨架阶段只记身份，不做密码校验 */
  async login(role) {
    await delay(80)
    const u = DEMO_USERS[role]
    if (!u) throw new Error(`没有角色为 ${role} 的账号`)
    return { role, ...u }
  },

  /**
   * 一次性拉取启动数据。单机部署、稿件量在几十篇量级，
   * 启动时全量拉一次比每页各自请求简单得多，页面上也不用到处写 loading。
   */
  async bootstrap() {
    await delay(160)
    return { manuscripts: clone(db.manuscripts), rule: { ...db.rule } }
  },

  /**
   * 假数据版上传：复制一份演示稿件，条目全部回到「未核验」。
   * 行为跟真后端一致（返回 { manuscript, parse }），前端不用分叉写逻辑。
   */
  async upload(file, { title = '', author = '' } = {}) {
    await delay(900) // 模拟解析耗时，让加载态看得见
    const src = db.manuscripts.find((m) => m.demo)
    if (!src) throw new Error('演示数据缺失')

    const seq = db.manuscripts.length + 142
    const ms = clone(src)
    ms.id = `A-${String(seq).padStart(4, '0')}`
    ms.title = title.trim() || (file?.name || '').replace(/\.\w+$/, '') || '未命名稿件'
    ms.authors = author.trim() ? [author.trim()] : ['示例作者']
    ms.ownerId = 1
    ms.status = 'uploaded'
    ms.currentVersion = 1
    ms.versions = [{ no: 1, uploadedAt: stamp(), entryCount: ms.entries.length }]
    ms.issued = null
    ms.returned = null
    ms.task = { state: 'idle', done: 0, total: 0, degraded: 0, startedAt: '', finishedAt: '' }
    // 保留 layers：假数据模式下"发起核验"就是把这些预置结论标记为生效，
    // 真后端会真的跑三层。前端看不到差别，但结论本身是编的。
    ms.entries = ms.entries.map((e) => ({
      ...e,
      humanState: null,
      humanReason: '',
      reviewer: '',
      decidedAt: '',
      verified: false,
    }))

    db.manuscripts.unshift(ms)

    const ok = ms.entries.filter((e) => e.parseStatus === 'ok')
    const failed = ms.entries.filter((e) => e.parseStatus !== 'ok')
    return {
      manuscript: clone(ms),
      parse: {
        total: ms.entries.length,
        ok: ok.length,
        failed: failed.length,
        paragraphs: (ms.paragraphs || []).length,
        citations: (ms.citations || []).length,
        warnings: ['假数据模式：解析结果由演示稿件复制，不代表真实文件的解析质量'],
        failedEntries: failed.map((e) => ({ no: e.no, reason: e.parseError })),
      },
    }
  },

  async decide(msId, no, { state, reason, reviewer }) {
    await delay(120)
    const ms = findMs(msId)
    const e = findEntry(ms, no)
    if (!e) throw new Error('条目不存在')
    const at = stamp()
    // 机器初判原样保留，人工结论单独落字段
    e.humanState = state
    e.humanReason = reason
    e.reviewer = reviewer
    e.decidedAt = at
    e.log = [...(e.log || []), { state, reason, reviewer, at }]
    return { entry: clone(e), decidedAt: at }
  },

  async refill(msId, no, patch) {
    await delay(120)
    const ms = findMs(msId)
    const e = findEntry(ms, no)
    if (!e) throw new Error('条目不存在')
    Object.assign(e, patch, { parseStatus: 'ok', parseError: '' })
    // 补录后三层要重跑，先清空结论，避免界面上凭空出现结论
    e.layers = { existence: null, sourcesQueried: 0, support: null, trace: null }
    e.humanState = null
    e.humanReason = ''
    e.reviewer = ''
    e.decidedAt = ''
    return { entry: clone(e) }
  },

  async issue(msId, { action, opinion, by }) {
    await delay(120)
    const ms = findMs(msId)
    if (!ms) throw new Error('稿件不存在')
    const at = stamp()
    const record = { by, at, opinion: opinion || '', action }
    if (action === 'pass') {
      ms.issued = { by, at, conclusion: '同意送外审', opinion: record.opinion }
      ms.status = 'issued'
    } else {
      ms.issued = null
      ms.returned = { by, at, opinion: record.opinion }
      ms.status = 'reviewing'
    }
    ms.signLog = [...(ms.signLog || []), record]
    return { record, status: ms.status, issued: ms.issued ? clone(ms.issued) : null, returned: ms.returned ? clone(ms.returned) : null }
  },

  async updateRule(patch) {
    await delay(80)
    Object.assign(db.rule, patch)
    return { rule: { ...db.rule } }
  },

  /**
   * 假数据版核验：不走 LLM，直接把演示稿件里预置的三层结论"生效"。
   * 前端看到的进度、结论、状态流转与真后端一致，但结论内容是编的——
   * 所以界面上有「骨架·假数据」标签，别把它当成真实核验结果。
   */
  async verify(msId, opts = {}) {
    await delay(700)
    const ms = findMs(msId)
    if (!ms) throw new Error('稿件不存在')
    const total = (ms.entries || []).filter((e) => e.parseStatus === 'ok').length
    ms.entries.forEach((e) => {
      if (e.parseStatus === 'ok') e.verified = true
    })
    ms.status = 'reviewing'
    ms.task = {
      state: 'done',
      done: total,
      total,
      degraded: ms.entries.filter((e) => e.layers?.existence === 'unverified').length,
      startedAt: stamp(),
      finishedAt: stamp(),
    }
    return { taskId: 1, state: 'done', done: total, total, degraded: ms.task.degraded, reused: false }
  },

  async task() {
    await delay(60)
    const ms = db.manuscripts.find((m) => m.task && m.task.state === 'done') || db.manuscripts[0]
    const t = ms.task || { state: 'idle', done: 0, total: 0, degraded: 0 }
    return { taskId: 1, ...t, startedAt: t.startedAt || '', finishedAt: t.finishedAt || '', error: '' }
  },

  async tasks(msId) {
    await delay(60)
    const ms = findMs(msId)
    const t = ms?.task || { state: 'idle', done: 0, total: 0, degraded: 0 }
    return { tasks: [{ taskId: 1, ...t, startedAt: '', finishedAt: '', error: '' }] }
  },
}
