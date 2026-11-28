import { computed, reactive } from 'vue'
import { defineStore } from 'pinia'
import { MANUSCRIPTS } from '@/mock/manuscripts'
import { DEFAULT_RULE, resolveEntry } from '@/domain/layers'
import { countStates } from '@/domain/states'

function stamp() {
  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

/**
 * 稿件与条目。骨架阶段全在内存里，刷新即还原。
 * 接后端时这层换成 service 调用即可，视图只依赖这里暴露的方法名。
 */
export const useManuscriptStore = defineStore('manuscripts', () => {
  const items = reactive(structuredClone(MANUSCRIPTS))
  const rule = reactive({ ...DEFAULT_RULE })

  function byId(id) {
    return items.find((m) => m.id === id) || null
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
    const ms = byId(msId)
    const e = ms?.entries?.find((x) => x.no === Number(no))
    if (!e) return null
    return { ...e, ...resolveEntry(e, rule) }
  }

  /**
   * 人工结论。机器初判原样保留，人工结论单独落字段——
   * 这是方案说明第八节（三）「机器初判与人工结论物理分离」在数据层的落点。
   */
  function decide(msId, no, { state, reason, reviewer }) {
    const ms = byId(msId)
    const e = ms?.entries?.find((x) => x.no === Number(no))
    if (!e) return null
    const at = stamp()
    e.humanState = state
    e.humanReason = reason
    e.reviewer = reviewer
    e.decidedAt = at
    e.log = [...(e.log || []), { state, reason, reviewer, at }]
    refreshStatus(ms)
    return e
  }

  /** 补录字段后重新入队 */
  function refillEntry(msId, no, patch) {
    const ms = byId(msId)
    const e = ms?.entries?.find((x) => x.no === Number(no))
    if (!e) return null
    Object.assign(e, patch, { parseStatus: 'ok', parseError: '' })
    // 补录后三层要重跑，这里先给个「待核验」的空结论，避免界面上凭空出现结论
    e.layers = { existence: null, sourcesQueried: 0, support: null, trace: null }
    e.humanState = null
    e.humanReason = ''
    refreshStatus(ms)
    return e
  }

  /** 全部复核队列（跨稿件），工作台与队列页共用 */
  const globalQueue = computed(() =>
    items
      .filter((m) => m.demo)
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
    if (ms.issued) {
      ms.status = 'issued'
      return
    }
    const vs = verifiable(ms)
    if (!vs.length) return
    const open = vs.filter((e) => e.needsHuman || !e.state).length
    if (open > 0 && vs.some((e) => e.origin === 'human')) ms.status = 'reviewing'
    else if (open > 0) ms.status = 'reviewing'
    else ms.status = 'reviewed'
  }

  function updateRule(patch) {
    Object.assign(rule, patch)
  }

  return {
    items,
    rule,
    byId,
    entryViews,
    verifiable,
    reviewQueue,
    summary,
    unparsed,
    findEntry,
    decide,
    refillEntry,
    globalQueue,
    unreviewedCount,
    updateRule,
  }
})
