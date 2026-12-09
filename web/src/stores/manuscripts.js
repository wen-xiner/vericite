import { computed, reactive, ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '@/services'
import { DEFAULT_RULE, resolveEntry } from '@/domain/layers'
import { countStates } from '@/domain/states'
import { useSessionStore } from './session'

/**
 * 稿件与条目。
 *
 * 数据来源已收到 services 层（见 src/services/index.js），本层只负责：
 *   1. 启动时一次性拉数据（bootstrap）；
 *   2. 跑纯计算——三层推导、五态汇总、队列排序；
 *   3. 把写操作转给 api，再把返回结果合并进本地状态。
 *
 * 页面只依赖这里暴露的方法，所以接后端时页面一行都不用改。
 */
export const useManuscriptStore = defineStore('manuscripts', () => {
  const session = useSessionStore()
  const items = ref([])
  const rule = reactive({ ...DEFAULT_RULE })

  const ready = ref(false)
  const loading = ref(false)
  const error = ref('')

  /**
   * 启动数据。可见范围由角色决定：后端按 role/userId 过滤，不是把全量数据
   * 下发再让前端藏起来。稿件量几十篇，一次全量拉完比每页各自请求简单。
   */
  async function bootstrap(force = false) {
    if (ready.value && !force) return
    loading.value = true
    error.value = ''
    try {
      const data = await api.bootstrap({ role: session.role, userId: session.userId })
      items.value = data?.manuscripts || []
      Object.assign(rule, data?.rule || {})
      ready.value = true
    } catch (e) {
      error.value = e?.message || '数据加载失败'
    } finally {
      loading.value = false
    }
  }

  function byId(id) {
    return items.value.find((m) => m.id === id) || null
  }

  function rawEntry(msId, no) {
    const ms = byId(msId)
    return ms?.entries?.find((x) => x.no === Number(no)) || null
  }

  /** 条目 + 机器初判 + 人工结论 + 生效状态 */
  function entryViews(ms) {
    if (!ms?.entries) return []
    return ms.entries.map((e) => ({ ...e, ...resolveEntry(e, rule) }))
  }

  /** 可核验的条目（解析成功的） */
  function verifiable(ms) {
    return entryViews(ms).filter((e) => e.parseStatus === 'ok')
  }

  /** 复核队列：机器要求人工且尚未处理的条目 */
  function reviewQueue(ms) {
    return verifiable(ms)
      .filter((e) => e.needsHuman)
      .sort((a, b) => {
        const ra = a.machine.state ? 0 : -1
        const rb = b.machine.state ? 0 : -1
        return ra - rb || a.no - b.no
      })
  }

  /** 稿件级的五态汇总（待人工确认计入 pending） */
  function summary(ms) {
    return countStates(verifiable(ms).map((e) => ({ state: e.state })))
  }

  /** 待补录：解析失败的条目 */
  function unparsed(ms) {
    return entryViews(ms).filter((e) => e.parseStatus === 'failed')
  }

  function findEntry(msId, no) {
    const e = rawEntry(msId, no)
    if (!e) return null
    return { ...e, ...resolveEntry(e, rule) }
  }

  /**
   * 人工结论。机器初判原样保留，人工结论单独落字段——
   * 这是方案说明第八节（三）「机器初判与人工结论物理分离」在数据层的落点。
   */
  async function decide(msId, no, { state, reason, reviewer }) {
    const res = await api.decide(msId, no, { state, reason, reviewer })
    const e = rawEntry(msId, no)
    if (e && res?.entry) Object.assign(e, res.entry)
    refreshStatus(byId(msId))
    return e
  }

  /** 补录字段后重新入队 */
  async function refillEntry(msId, no, patch) {
    const res = await api.refill(msId, no, patch)
    const e = rawEntry(msId, no)
    if (e && res?.entry) Object.assign(e, res.entry)
    refreshStatus(byId(msId))
    return e
  }

  /**
   * 终审签发。只改稿件流转状态与签发记录，不动任何条目结论——
   * 「不提供修改已出具报告内容的功能」这条约束在数据层就守住。
   */
  async function issue(msId, { action, opinion, by }) {
    const res = await api.issue(msId, { action, opinion, by })
    const ms = byId(msId)
    if (ms) {
      ms.issued = res?.issued ?? null
      ms.returned = res?.returned ?? null
      ms.status = res?.status || ms.status
      if (res?.record) ms.signLog = [...(ms.signLog || []), res.record]
    }
    return res?.record || null
  }

  /** 全部复核队列（跨稿件），工作台与队列页共用。问答线不进复核队列。 */
  const globalQueue = computed(() =>
    items.value
      .filter((m) => m.demo && m.kind !== 'qa')
      .flatMap((m) =>
        reviewQueue(m).map((e) => ({
          ...e,
          msId: m.id,
          msTitle: m.title,
          queueRank: e.machine.state ? 0 : -1,
        }))
      )
      .sort((a, b) => a.queueRank - b.queueRank || a.msId.localeCompare(b.msId) || a.no - b.no)
  )

  const unreviewedCount = computed(
    () => globalQueue.value.filter((e) => e.machine.state).length
  )

  /** 稿件状态随复核进度自动流转 */
  function refreshStatus(ms) {
    if (!ms) return
    if (ms.issued) {
      ms.status = 'issued'
      return
    }
    const vs = verifiable(ms)
    if (!vs.length) return
    const open = vs.filter((e) => e.needsHuman || !e.state).length
    ms.status = open > 0 ? 'reviewing' : 'reviewed'
  }

  async function updateRule(patch) {
    const res = await api.updateRule(patch)
    if (res?.rule) Object.assign(rule, res.rule)
    return rule
  }

  /** 上传并解析。返回 { manuscript, parse }，页面直接用结果做展示。 */
  async function upload(file, meta = {}) {
    const res = await api.upload(file, meta)
    if (res?.manuscript) items.value = [res.manuscript, ...items.value]
    return res
  }

  /** 发起核验，返回 { taskId, state, done, total } */
  function verify(msId, opts = {}) {
    return api.verify(msId, opts)
  }

  function task(taskId) {
    return api.task(taskId)
  }

  function tasks(msId) {
    return api.tasks(msId)
  }

  return {
    items,
    rule,
    ready,
    loading,
    error,
    bootstrap,
    byId,
    entryViews,
    verifiable,
    reviewQueue,
    summary,
    unparsed,
    findEntry,
    decide,
    refillEntry,
    issue,
    globalQueue,
    unreviewedCount,
    updateRule,
    upload,
    verify,
    task,
    tasks,
  }
})
