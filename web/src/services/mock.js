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
  qaSessions: [],
}

function findMs(id) {
  return db.manuscripts.find((m) => m.id === id) || null
}

function findEntry(ms, no) {
  return ms?.entries?.find((e) => e.no === Number(no)) || null
}

// 与 server/build_db.py 的种子账号一一对应，方便两边对拍
const MOCK_USERS = [
  { userId: 1, username: 'example_author', password: 'demo1234', name: '示例作者', role: 'author' },
  { userId: 2, username: 'example_reviewer', password: 'demo1234', name: '示例核查员', role: 'reviewer' },
  { userId: 3, username: 'example_editor', password: 'demo1234', name: '示例终审编辑', role: 'editor' },
  { userId: 4, username: 'example_admin', password: 'demo1234', name: '示例管理员', role: 'admin' },
  { userId: 5, username: 'example_reader', password: 'demo1234', name: '示例读者', role: 'reader' },
]

/**
 * 假数据版问答。答案里刻意放了一篇编造的文献（2409.99999），
 * 用来演示「疑似不存在」这条结论长什么样 —— 真后端不会给你准备这种数据。
 */
function mockAnswer(question) {
  const p1 =
    '检索增强生成（RAG）的核心思路是在生成前从外部语料库检索相关内容，让模型基于材料而不是参数记忆作答，从而减少编造。RETA-LLM 把检索、生成与验证串成工具链，可以显著降低无依据陈述（arXiv:2306.05212）。'
  const p2 =
    '另一条路线是在推理链上做自检，例如用自然语言推理判断回答是否真的被材料支持（arXiv:2310.03951）。不过有研究指出，当召回结果本身与问题无关时，模型仍可能给出错误结论（arXiv:2409.99999）。'
  const paragraphs = [
    { seq: 1, heading: '', text: p1 },
    { seq: 2, heading: '', text: p2 },
  ]

  const raw = [
    { no: 1, aid: '2306.05212', title: 'RETA-LLM: A Retrieval-Augmented Large Language Model Toolkit',
      authors: 'Jiongnan Liu, Jiajie Jin, Zihan Wang', year: '2023',
      existence: 'confirmed', support: 'support', trace: 'aligned', conf: 0.91 },
    { no: 2, aid: '2310.03951', title: 'Chain of Natural Language Inference for Reducing Large Language Model',
      authors: 'Hangfeng He, Hongming Zhang, Dan Roth', year: '2023',
      existence: 'confirmed', support: 'support', trace: 'aligned', conf: 0.86 },
    { no: 3, aid: '2409.99999', title: 'Retrieval Hallucination in Long-Context Question Answering',
      authors: '', year: '', existence: 'not_found', support: 'unknown', trace: 'unknown', conf: 0 },
  ]

  const entries = raw.map((r) => ({
    no: r.no,
    raw: r.aid ? `arXiv:${r.aid}` : '',
    title: r.title,
    authors: r.authors,
    year: r.year,
    venue: r.aid ? 'arXiv' : '',
    doi: '',
    arxivId: r.aid,
    abstract: r.aid ? '（假数据模式，摘要未接入）' : '',
    parseStatus: 'ok',
    parseError: '',
    verified: true,
    layers: {
      existence: r.existence,
      sourcesQueried: r.existence === 'not_found' ? 2 : 1,
      support: { verdict: r.support, confidence: r.conf, reason: '假数据：预置结论' },
      trace: { verdict: r.trace, confidence: r.conf, reason: '假数据：预置结论' },
    },
    humanState: null,
    humanReason: '',
    reviewer: '',
    decidedAt: '',
    evidence: null,
  }))

  // 角标位置按「哪一段里真的出现了这串 ID」来定，不要按条目号猜段落，
  // 否则 indexOf 落空会退化成段首零宽插入，角标就跑到段首去了。
  const citations = raw.map((r) => {
    const needle = `arXiv:${r.aid}`
    for (const p of paragraphs) {
      const at = p.text.indexOf(needle)
      if (at >= 0) {
        return {
          entryNo: r.no,
          paragraphSeq: p.seq,
          charStart: at,
          charEnd: at + needle.length,
        }
      }
    }
    return { entryNo: r.no, paragraphSeq: 1, charStart: 0, charEnd: 0 }
  })

  return { question, paragraphs, citations, entries }
}


export const mockApi = {
  /** 假数据版登录：在内存账号表里比对账号密码，行为与真后端一致（不签发 token） */
  async login({ username = '', password = '' } = {}) {
    await delay(220)
    const u = MOCK_USERS.find((x) => x.username === username.trim() && x.password === password)
    if (!u) throw new Error('账号或密码不正确')
    return { userId: u.userId, name: u.name, role: u.role, roles: [u.role] }
  },

  /** 假数据版注册：写进内存账号表，注册完可直接登录 */
  async register({ username = '', password = '', displayName = '', role = 'author' } = {}) {
    await delay(260)
    const name = username.trim()
    if (!/^[A-Za-z0-9_]{3,32}$/.test(name)) {
      throw new Error('用户名只能包含字母、数字、下划线，长度 3–32 位')
    }
    if (password.length < 6) throw new Error('密码至少 6 位')
    if (MOCK_USERS.some((x) => x.username === name)) throw new Error('用户名已被占用')
    const u = {
      userId: Math.max(...MOCK_USERS.map((x) => x.userId)) + 1,
      username: name,
      password,
      name: displayName.trim() || name,
      role,
    }
    MOCK_USERS.push(u)
    return { userId: u.userId, name: u.name, role: u.role, roles: [u.role] }
  },

  /**
   * 一次性拉取启动数据。单机部署、稿件量在几十篇量级，
   * 启动时全量拉一次比每页各自请求简单得多，页面上也不用到处写 loading。
   */
  /**
   * 一次性拉取启动数据。可见范围按角色收口，与后端 bootstrap 的参数语义一致：
   * 读者只看问答，作者只看自己的投稿，编辑部看全部投稿，管理员看全量。
   */
  async bootstrap({ role = '', userId = 0 } = {}) {
    await delay(160)
    let list = db.manuscripts
    if (role === 'reader') {
      list = db.qaSessions.map((x) => x.manuscript).filter((m) => !userId || m.ownerId === userId)
    } else if (role === 'author') {
      list = list.filter((m) => m.kind !== 'qa' && (!userId || m.ownerId === userId))
    } else if (role === 'reviewer' || role === 'editor') {
      list = list.filter((m) => m.kind !== 'qa')
    }
    return { manuscripts: clone(list), rule: { ...db.rule } }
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

  /** 假数据版问答：直接返回预置答案与结论，不走检索也不调模型。 */
  async ask({ question, topK = 5 } = {}) {
    await delay(900)
    const q = String(question || '').trim()
    if (q.length < 2) throw new Error('问题太短')

    const built = mockAnswer(q)
    const seq = db.qaSessions.length + 1
    const sessionId = seq
    const manuscriptId = `Q-${String(seq).padStart(4, '0')}`
    const at = stamp()
    const citations = built.citations.map((c, i) => ({
      no: c.entryNo,
      kind: 'arxiv_id',
      source: 'explicit_id',
      display: `arXiv:${built.entries[i].arxivId}`,
      arxivId: built.entries[i].arxivId,
      title: built.entries[i].title,
      paragraphSeq: c.paragraphSeq,
      charStart: c.charStart,
      charEnd: c.charEnd,
    }))

    const manuscript = {
      id: manuscriptId,
      kind: 'qa',
      title: q.slice(0, 60),
      authors: ['读者提问'],
      ownerId: 5,
      demo: true,
      status: 'reviewing',
      ruleVersion: db.rule.version,
      currentVersion: 1,
      versions: [{ no: 1, uploadedAt: at, entryCount: built.entries.length }],
      issued: null,
      returned: null,
      task: { state: 'done', done: built.entries.length, total: built.entries.length, degraded: 0, startedAt: at, finishedAt: at },
      paragraphs: built.paragraphs,
      citations: built.citations,
      entries: built.entries,
    }

    db.qaSessions.unshift({
      session: {
        sessionId, manuscriptId, question: q, topK,
        granularity: 'doc', indexTag: 'mock', createdAt: at,
      },
      manuscript,
    })

    return {
      sessionId,
      manuscriptId,
      question: q,
      answer: built.paragraphs.map((p) => p.text).join('\n\n'),
      paragraphs: built.paragraphs,
      retrieved: built.entries.map((e, i) => ({
        rank: i + 1,
        arxivId: e.arxivId,
        title: e.title,
        score: Number((0.62 - i * 0.01).toFixed(3)),
      })),
      citations,
      citationCount: citations.length,
      task: { taskId: seq, state: 'done', done: citations.length, total: citations.length, degraded: 0, reused: false },
      note: '',
    }
  },

  async qaWarm() {
    await delay(80)
    return { ready: true, index: 'mock', granularity: 'doc', docs: 143, loadSeconds: 0, waitSeconds: 0 }
  },

  async qaList() {
    await delay(80)
    return { sessions: db.qaSessions.map((x) => clone(x.session)) }
  },

  async qaDetail(sessionId) {
    await delay(80)
    const hit = db.qaSessions.find((x) => x.session.sessionId === Number(sessionId))
    if (!hit) throw new Error('问答记录不存在')
    return { session: clone(hit.session), manuscript: clone(hit.manuscript) }
  },

  /** 假数据版审计日志：把条目上的判定记录和问答记录拼起来，字段与后端一致。 */
  async audit({ limit = 200, action = '' } = {}) {
    await delay(80)
    const out = []
    let id = 1
    for (const m of db.manuscripts) {
      for (const e of m.entries || []) {
        for (const log of e.log || []) {
          out.push({
            id: id++,
            at: log.at,
            action: 'decide',
            actionLabel: '人工判定',
            user: log.reviewer || '—',
            targetType: 'entry',
            targetId: `${m.id}#${e.no}`,
            detail: `条目 #${e.no} · 结论 ${log.state}${log.reason ? ' · ' + log.reason : ''}`,
            ip: '127.0.0.1',
          })
        }
      }
    }
    for (const q of db.qaSessions) {
      out.push({
        id: id++,
        at: q.session.createdAt,
        action: 'ask',
        actionLabel: '提问',
        user: '示例读者',
        targetType: 'manuscript',
        targetId: q.session.manuscriptId,
        detail: `${q.session.question}（引用 ${q.manuscript.entries.length} 条）`,
        ip: '127.0.0.1',
      })
    }
    out.sort((a, b) => (a.at < b.at ? 1 : a.at > b.at ? -1 : 0))
    const list = action ? out.filter((x) => x.action === action) : out
    return { logs: list.slice(0, limit) }
  },
}
