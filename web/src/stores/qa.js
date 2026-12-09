import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '@/services'
import { resolveEntry } from '@/domain/layers'
import { countStates } from '@/domain/states'
import { useManuscriptStore } from './manuscripts'

/**
 * 问答（读者线）。
 *
 * 与 manuscript store 的关系：问答结果**不进** bootstrap 那份全量数据。
 * 一次提问只活在这一条会话里，没必要塞进全局列表；但五态推导必须走同一套
 * `resolveEntry`，否则同一个条目在两个页面会显示成两种结论。
 *
 * 流程：ask() 立刻拿到答案与条目（此时全部「待核验」）→ 轮询 task →
 * 完成后 qaDetail() 取回带三层结论的完整结构，替换临时结构。
 */
export const useQaStore = defineStore('qa', () => {
  const msStore = useManuscriptStore()

  const asking = ref(false)
  const loadingDetail = ref(false)
  const error = ref('')
  const note = ref('')

  /** 当前会话：{ sessionId, question, manuscript, retrieved } */
  const current = ref(null)
  const history = ref([])
  const taskState = ref(null)

  let pollTimer = null

  const manuscript = computed(() => current.value?.manuscript || null)
  const paragraphs = computed(() => manuscript.value?.paragraphs || [])
  const citations = computed(() => manuscript.value?.citations || [])
  const retrieved = computed(() => current.value?.retrieved || [])

  /** 条目 + 三层推导后的生效结论 */
  const entries = computed(() => {
    if (!manuscript.value?.entries) return []
    return manuscript.value.entries.map((e) => ({
      ...e,
      ...resolveEntry(e, msStore.rule),
    }))
  })

  const summary = computed(() => countStates(entries.value.map((e) => ({ state: e.state }))))

  const verifying = computed(() => {
    const s = taskState.value?.state
    return s === 'queued' || s === 'running'
  })

  function stopPolling() {
    if (pollTimer) {
      clearTimeout(pollTimer)
      pollTimer = null
    }
  }

  /** 用 ask 的返回体拼一个临时稿件，让答案能立刻渲染出来（条目此时是「待核验」） */
  function tempManuscript(res) {
    return {
      id: res.manuscriptId,
      kind: 'qa',
      title: res.question,
      paragraphs: res.paragraphs || [],
      citations: (res.citations || []).map((c) => ({
        entryNo: c.no,
        paragraphSeq: c.paragraphSeq,
        charStart: c.charStart,
        charEnd: c.charEnd,
      })),
      entries: (res.citations || []).map((c) => ({
        no: c.no,
        raw: c.display,
        title: c.title || '',
        authors: '',
        year: '',
        venue: '',
        doi: '',
        arxivId: c.arxivId || '',
        abstract: '',
        parseStatus: 'ok',
        parseError: '',
        verified: false,
        layers: { existence: null, sourcesQueried: 0, support: null, trace: null },
        humanState: null,
        humanReason: '',
        reviewer: '',
        decidedAt: '',
        evidence: null,
      })),
      task: res.task || null,
    }
  }

  async function ask(question, topK = 5) {
    const q = String(question || '').trim()
    if (q.length < 2) {
      error.value = '问题太短，至少写两个字'
      return null
    }
    stopPolling()
    asking.value = true
    error.value = ''
    note.value = ''
    taskState.value = null

    try {
      const res = await api.ask({ question: q, topK })
      current.value = {
        sessionId: res.sessionId,
        question: res.question || q,
        retrieved: res.retrieved || [],
        manuscript: tempManuscript(res),
      }
      note.value = res.note || ''
      taskState.value = res.task || null

      if (res.task) {
        if (res.task.state === 'done') {
          await loadDetail(res.sessionId)
        } else {
          poll(res.task.taskId, res.sessionId)
        }
      }
      loadHistory()
      return res
    } catch (e) {
      error.value = e?.message || '提问失败'
      return null
    } finally {
      asking.value = false
    }
  }

  async function poll(taskId, sessionId) {
    try {
      const t = await api.task(taskId)
      taskState.value = t
      if (t.state === 'done' || t.state === 'failed') {
        if (t.state === 'failed') error.value = t.error || '核验任务失败'
        await loadDetail(sessionId)
        return
      }
      pollTimer = setTimeout(() => poll(taskId, sessionId), 1500)
    } catch (e) {
      error.value = e?.message || '核验进度获取失败'
    }
  }

  async function loadDetail(sessionId) {
    loadingDetail.value = true
    try {
      const res = await api.qaDetail(sessionId)
      if (res?.manuscript) {
        current.value = {
          ...(current.value || {}),
          sessionId,
          question: res.session?.question || current.value?.question || '',
          manuscript: res.manuscript,
        }
      }
    } catch (e) {
      error.value = e?.message || '详情加载失败'
    } finally {
      loadingDetail.value = false
    }
  }

  async function loadHistory(userId) {
    try {
      const res = await api.qaList(userId)
      history.value = res?.sessions || []
    } catch {
      /* 历史拉不到不影响提问 */
    }
  }

  async function openSession(sessionId) {
    stopPolling()
    error.value = ''
    current.value = { sessionId, question: '', manuscript: null, retrieved: [] }
    await loadDetail(sessionId)
  }

  function reset() {
    stopPolling()
    current.value = null
    taskState.value = null
    error.value = ''
    note.value = ''
  }

  return {
    asking,
    loadingDetail,
    error,
    note,
    current,
    history,
    taskState,
    manuscript,
    paragraphs,
    citations,
    retrieved,
    entries,
    summary,
    verifying,
    ask,
    loadDetail,
    loadHistory,
    openSession,
    reset,
    stopPolling,
  }
})
