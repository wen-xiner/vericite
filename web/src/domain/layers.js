/**
 * 三层核验的子状态表，以及「三层结论 → 五态」的推导规则。
 *
 * 关键约定（写进论文第七节的那两条）：
 *  1. 层内的「确认不存在」≠ 报告里的「疑似不存在」。前者只表示本次数据源内没查到。
 *  2. 检索不到不等于不存在：只有两个及以上数据源均无命中、且标题没有可解释的写法偏差，
 *     才允许落「疑似不存在」；任一数据源不可用即落「无法核验」。
 */

/** 第一层：存在性。程序化判定，不依赖模型。 */
export const EXISTENCE_STATES = {
  confirmed: { code: 'confirmed', label: '确认存在', tone: 'verified' },
  exists_variant: { code: 'exists_variant', label: '疑似存在但写法有偏差', tone: 'unsupported' },
  not_found: { code: 'not_found', label: '本次数据源内无命中', tone: 'notfound' },
  unverified: { code: 'unverified', label: '数据源不可用', tone: 'unverifiable' },
}

/** 第二层：支持度。模型初判，必须可追溯到摘要原文。 */
export const SUPPORT_STATES = {
  support: { code: 'support', label: '支持', tone: 'verified' },
  partial: { code: 'partial', label: '部分支持', tone: 'unsupported' },
  unsupported: { code: 'unsupported', label: '不支持', tone: 'notfound' },
  unknown: { code: 'unknown', label: '无法判断', tone: 'unverifiable' },
}

/** 第三层：溯源。模型给线索，人来定论。 */
export const TRACE_STATES = {
  aligned: { code: 'aligned', label: '归属一致', tone: 'verified' },
  misattributed: { code: 'misattributed', label: '疑似错位', tone: 'misattributed' },
  unknown: { code: 'unknown', label: '无法判断', tone: 'unverifiable' },
}

/**
 * 规则参数。管理员端「规则与阈值」页改的就是这几个数，
 * 报告里必须记录当次使用的规则版本号（可重放性的前提）。
 */
export const DEFAULT_RULE = {
  version: 'v3',
  /** 支持度初判置信度达到多少才允许自动通过 */
  autoPassSupportConfidence: 0.8,
  /** 溯源初判置信度达到多少才允许自动通过 */
  autoPassTraceConfidence: 0.75,
  /** 落「疑似不存在」至少需要几个数据源均无命中 */
  minSourcesForNotFound: 2,
}

/**
 * 三层结论 → 五态。
 * @param {{ existence?: string, support?: { verdict: string, confidence: number }, trace?: { verdict: string, confidence: number }, sourcesQueried?: number }} layers
 * @param {typeof DEFAULT_RULE} rule
 * @returns {{ state: string|null, needsHuman: boolean, reason: string }}
 *          state 为 null 表示机器给不出可靠结论，必须人判（界面渲染为「待人工确认」）
 */
export function deriveFinalState(layers = {}, rule = DEFAULT_RULE) {
  const { existence, support, trace, sourcesQueried = 2 } = layers

  // —— 第一层：存在性优先，它是否定结论的唯一来源 ——
  if (existence === 'unverified') {
    return { state: 'unverifiable', needsHuman: false, reason: '可访问的数据源本次均不可用，降级为无法核验。' }
  }
  if (existence === 'not_found') {
    if (sourcesQueried < rule.minSourcesForNotFound) {
      return { state: 'unverifiable', needsHuman: false, reason: `仅查询了 ${sourcesQueried} 个数据源，不足以判定不存在。` }
    }
    return { state: 'not_found', needsHuman: false, reason: '多个数据源精确检索均无命中，标题无写法偏差。' }
  }
  if (existence === 'exists_variant') {
    return { state: null, needsHuman: true, reason: '库中存在近似标题，需人工比对是否为同一篇。' }
  }
  if (existence !== 'confirmed') {
    return { state: null, needsHuman: true, reason: '存在性结论缺失，需人工处理。' }
  }

  // —— 第二层：支持度。模型初判一律先标「机器初判」——
  const sv = support?.verdict
  const sc = support?.confidence ?? 0
  if (sv === 'unknown' || !sv) {
    return { state: null, needsHuman: true, reason: '模型无法判断文献是否支持该论断。' }
  }
  if (sv === 'unsupported' || sv === 'partial') {
    return {
      state: 'unsupported',
      needsHuman: true,
      reason: `支持度初判为${SUPPORT_STATES[sv].label}，需人工确认后方可进入报告。`,
    }
  }

  // —— 第三层：溯源 ——
  const tv = trace?.verdict
  const tc = trace?.confidence ?? 0
  if (tv === 'misattributed') {
    return { state: 'misattributed', needsHuman: true, reason: '论断关键词与所引文献主题不符，疑为张冠李戴。' }
  }
  if (tv === 'unknown' || !tv) {
    return { state: null, needsHuman: true, reason: '溯源无法判断，需人工核对归属。' }
  }

  // 三层都说没问题，但只有置信度都过阈值才允许自动通过，否则照样转人工
  if (sc >= rule.autoPassSupportConfidence && tc >= rule.autoPassTraceConfidence) {
    return { state: 'verified', needsHuman: false, reason: '三层均通过，且置信度达到自动通过阈值。' }
  }
  return { state: 'verified', needsHuman: true, reason: '三层均通过但置信度不足，转人工抽查。' }
}

/**
 * 把「机器初判」与「人工结论」合成界面与报告用的视图对象。
 * 两者物理分离：各自的时间、责任人、理由都留在数据里，不互相覆盖。
 *
 * @param {object} entry 条目。约定字段：
 *   layers      三层输出
 *   humanState  人工结论（未处理为 null）
 *   humanReason 人工理由
 *   reviewer    处理人
 *   decidedAt   处理时间
 */
export function resolveEntry(entry, rule = DEFAULT_RULE) {
  // 还没跑过机器核验：不产生任何结论，也不进复核队列。
  // 这一步必须在推导之前拦，否则会按"存在性结论缺失"判成待人工确认，把队列塞满。
  if (entry.verified === false) {
    return {
      machine: { state: null, needsHuman: false, reason: '该条目尚未执行核验。' },
      human: null,
      state: 'unverified',
      origin: null,
      needsHuman: false,
      changed: false,
      humanResolvedPending: false,
      pendingVerify: true,
    }
  }

  const machine = deriveFinalState(entry.layers, rule)
  const human = entry.humanState
    ? {
        state: entry.humanState,
        reason: entry.humanReason || '',
        reviewer: entry.reviewer || '',
        at: entry.decidedAt || '',
      }
    : null

  const state = human ? human.state : machine.state

  return {
    machine,
    human,
    /** 当前生效结论（人工优先）；null = 待人工确认 */
    state,
    /** 谁定的：machine / human / null */
    origin: human ? 'human' : machine.state ? 'machine' : null,
    /** 还未处理且机器要求人工 → 进复核队列 */
    needsHuman: !human && machine.needsHuman,
    /** 人判与机器初判不一致 → 计入改判统计 */
    changed: Boolean(human && machine.state && human.state !== machine.state),
    /** 人工把机器也判不了的条目定下来了 */
    humanResolvedPending: Boolean(human && !machine.state),
  }
}
