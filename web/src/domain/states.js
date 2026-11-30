/**
 * 五态映射表 —— 全系统唯一的结论文案、配色、排序与统计口径来源。
 *
 * 界面、复核工作台、报告页、导出文件全部读这一张表。要改文案、改颜色、
 * 改队列顺序，只改这里，不要在各个页面里散写字符串。
 *
 * 数据模型约定：数据库里存 code（verified / unsupported / ...），不存中文。
 */

/**
 * @typedef {Object} CitationState
 * @property {string} code        存库用的英文码，永不改
 * @property {string} label       报告与界面上的正式文案
 * @property {string} short       窄栏位（条目列表、角标提示）用的简写
 * @property {string} glyph       字形标记，用于与颜色双重编码（色弱、黑白打印）
 * @property {string} tone        CSS 令牌后缀，对应 tokens.css 的 --state-{tone}-*
 * @property {number} displayOrder  展示顺序（与方案说明第七节列举顺序一致）
 * @property {number} queueRank   复核队列排序，数值越小越靠前
 * @property {'ok'|'problem'|'pending'} bucket  统计口径分桶
 * @property {boolean} authorVisible  是否需要在作者端解释「该改什么」
 * @property {string} description 一句话定义，用于悬停提示与报告附注
 * @property {string} authorAction 告诉作者该怎么改；无需修改时写「无需修改」
 */

/** @type {Record<string, CitationState>} */
export const CITATION_STATES = {
  verified: {
    code: 'verified',
    label: '核实无误',
    short: '无误',
    glyph: '✓',
    tone: 'verified',
    displayOrder: 1,
    queueRank: 90,
    bucket: 'ok',
    authorVisible: false,
    description: '文献真实存在，文献内容支持所引论断，论断归属正确。',
    authorAction: '无需修改。',
  },

  unsupported: {
    code: 'unsupported',
    label: '存在但不支持',
    short: '不支持',
    glyph: '!',
    tone: 'unsupported',
    displayOrder: 2,
    queueRank: 20,
    bucket: 'problem',
    authorVisible: true,
    description: '文献真实存在，但其摘要所述内容不支持（或仅部分支持）所引论断。',
    authorAction: '补充能支撑该论断的引用，或改写论断、删去越出原文范围的部分。',
  },

  misattributed: {
    code: 'misattributed',
    label: '归属错位',
    short: '错位',
    glyph: '⇄',
    tone: 'misattributed',
    displayOrder: 3,
    queueRank: 30,
    bucket: 'problem',
    authorVisible: true,
    description: '论断本身成立，但出自其他文献，被归到本条文献名下。',
    authorAction: '更正出处；若原意确来自本条文献，请指出具体段落。',
  },

  not_found: {
    code: 'not_found',
    label: '疑似不存在',
    short: '不存在',
    glyph: '✕',
    tone: 'notfound',
    displayOrder: 4,
    queueRank: 10,
    bucket: 'problem',
    authorVisible: true,
    description:
      '在两个及以上公开数据源精确检索均无命中，且标题不存在可解释的写法偏差。注意「检索不到」不等于「不存在」，只等于本次可访问的数据源中没有查到。',
    authorAction: '提供该文献的原始出处（DOI、预印本编号或出版信息）；无法提供则应删除该引用。',
  },

  unverifiable: {
    code: 'unverifiable',
    label: '无法核验',
    short: '无法核验',
    glyph: '?',
    tone: 'unverifiable',
    displayOrder: 5,
    queueRank: 100,
    bucket: 'pending',
    authorVisible: true,
    description:
      '本次可访问的数据源不可用（限流、超时、未配置），或文献属于未收录于公开数据库的专著、内部报告。只记录在案，不作否定判断。',
    authorAction: '无需修改。如需确认，可自行提供出处，由编辑部人工核实。',
  },
}

/** 五态尚未产生时的占位（机器给不出结论、等待人工）。它不是第五态之外的第六种结论。 */
export const PENDING_STATE = {
  code: 'pending',
  label: '待人工确认',
  short: '待确认',
  glyph: '·',
  tone: 'pending',
  displayOrder: 99,
  queueRank: 40,
  bucket: 'pending',
  authorVisible: false,
  description: '机器未能给出可靠初判，需核查员介入后才能出结论。',
  authorAction: '',
}

/**
 * 尚未执行核验。与「待人工确认」是两件事：
 * 这一条机器根本还没跑，不是"跑完了拿不准"。
 * 它不进复核队列——让人去判一个没核验过的条目没有意义。
 */
export const UNVERIFIED_STATE = {
  code: 'unverified',
  label: '待核验',
  short: '待核验',
  glyph: '○',
  tone: 'pending',
  displayOrder: 98,
  queueRank: 110,
  bucket: 'pending',
  authorVisible: false,
  description: '条目已解析入库，尚未执行机器核验。',
  authorAction: '',
}

/** 按展示顺序排好的数组，供计数条、图例、表单使用 */
export const STATE_LIST = Object.values(CITATION_STATES).sort(
  (a, b) => a.displayOrder - b.displayOrder
)

const STATE_BY_CODE = new Map(STATE_LIST.map((s) => [s.code, s]))
STATE_BY_CODE.set(PENDING_STATE.code, PENDING_STATE)
STATE_BY_CODE.set(UNVERIFIED_STATE.code, UNVERIFIED_STATE)

/** 取状态对象；未知码不抛错，落到 PENDING，避免一坏数据整页白屏 */
export function getState(code) {
  return STATE_BY_CODE.get(code) || PENDING_STATE
}

/** 取正式文案 */
export function stateLabel(code) {
  return getState(code).label
}

/** 取配色（内联 style 用），与 tokens.css 的令牌联动 */
export function stateStyle(code) {
  const { tone } = getState(code)
  return {
    color: `var(--state-${tone}-fg)`,
    background: `var(--state-${tone}-bg)`,
    borderColor: `var(--state-${tone}-line)`,
  }
}

/** 只有「待人工确认」用虚线边框：不确定的东西要看起来不确定 */
export function isPending(code) {
  return getState(code).tone === 'pending'
}

/**
 * 统计一组条目的五态分布。
 * @param {Array<{ state?: string|null }>} items 每项带 state（null 计入 pending）
 * @returns {{ total: number, counts: Record<string, number>, problemRate: number, humanRate: number }}
 */
export function countStates(items) {
  const counts = {
    verified: 0,
    unsupported: 0,
    misattributed: 0,
    not_found: 0,
    unverifiable: 0,
    pending: 0,
    unverified: 0,
  }
  for (const it of items) {
    const code = it.state && counts[it.state] !== undefined ? it.state : 'pending'
    counts[code] += 1
  }
  const total = items.length
  const problem = counts.unsupported + counts.misattributed + counts.not_found
  return {
    total,
    counts,
    problemRate: total ? problem / total : 0,
    humanRate: total ? (total - counts.verified) / total : 0,
  }
}
