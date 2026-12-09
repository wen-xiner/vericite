<script setup>
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import StateBadge from '@/components/StateBadge.vue'
import StateCountBar from '@/components/StateCountBar.vue'
import { useSessionStore } from '@/stores/session'
import { useManuscriptStore } from '@/stores/manuscripts'
import { getState } from '@/domain/states'

const route = useRoute()
const session = useSessionStore()
const store = useManuscriptStore()

const ms = computed(() => store.byId(route.params.id))
/** 问答线（kind='qa'）没有复核与签发，报告页只做「引用核验详情」 */
const isQa = computed(() => ms.value?.kind === 'qa')
const entries = computed(() =>
  ms.value ? store.verifiable(ms.value).sort((a, b) => a.no - b.no) : []
)
const summary = computed(() => (ms.value ? store.summary(ms.value) : null))
const open = ref(new Set())

function toggle(no) {
  const s = new Set(open.value)
  s.has(no) ? s.delete(no) : s.add(no)
  open.value = s
}

function originText(e) {
  if (e.origin === 'human') {
    return `人工判定 · ${e.human.reviewer} · ${e.human.at}`
  }
  if (e.origin === 'machine') return `机器判定 · 规则 ${ms.value.ruleVersion}`
  return '尚无结论'
}

const conclusion = computed(() => {
  if (!summary.value) return ''
  const c = summary.value.counts
  const problem = c.unsupported + c.misattributed + c.not_found
  if (!problem && !c.pending) return '全部条目核验通过，未发现引用问题。'
  const parts = []
  if (c.not_found) parts.push(`${c.not_found} 条疑似不存在`)
  if (c.unsupported) parts.push(`${c.unsupported} 条存在但不支持`)
  if (c.misattributed) parts.push(`${c.misattributed} 条归属错位`)
  if (c.unverifiable) parts.push(`${c.unverifiable} 条无法核验`)
  return `共 ${summary.value.total} 条引用，其中 ${parts.join('、')}。`
})

/** 签发前置条件：报告必须完整。有未定结论就不允许签发，这是流程上的硬约束。 */
const canIssue = computed(() => Boolean(summary.value) && summary.value.counts.pending === 0)
const issueBlocker = computed(() => {
  const n = summary.value?.counts?.pending || 0
  return n ? `尚有 ${n} 条待人工确认，结论不完整，不能签发。先到复核队列处理完这几条。` : ''
})

const opinion = ref('')
const signError = ref('')
const signing = ref(false)
const signedAt = computed(() => ms.value?.issued || null)

async function issue(action) {
  if (!canIssue.value || signing.value) return
  if (action === 'pass' && !opinion.value.trim()) {
    signError.value = '签发需要填写意见。'
    return
  }
  signError.value = ''
  signing.value = true
  try {
    await store.issue(ms.value.id, {
      action,
      opinion: opinion.value.trim(),
      by: session.userName,
    })
  } catch (e) {
    signError.value = e?.message || '签发失败，请重试'
  } finally {
    signing.value = false
  }
}

/** 导出走浏览器打印：真实可用，且不引第三方库。证据快照在打印样式里强制展开。 */
function printReport() {
  window.print()
}
</script>

<template>
  <div v-if="!ms" class="card empty">稿件不存在</div>

  <div v-else class="page">
    <div class="toolbar">
      <span class="tiny">报告页以可读性优先，不追求信息密度</span>
      <div class="tools">
        <button title="调起浏览器打印，选「另存为 PDF」；证据快照会自动展开" @click="printReport">导出 PDF</button>
        <button disabled title="Word 由后端渲染，尚未接入">导出 Word</button>
      </div>
    </div>

    <article class="report">
      <header class="r-head">
        <div class="r-kicker">{{ isQa ? '引用核验详情' : '引用核查报告' }}</div>
        <h1 class="r-title">{{ ms.title }}</h1>
        <div class="r-meta">
          <span>{{ ms.id }}</span>
          <span class="sep">·</span>
          <span>{{ ms.authors.join('、') }}</span>
          <span class="sep">·</span>
          <span>核验依据 v{{ ms.currentVersion }}</span>
          <span class="sep">·</span>
          <span>规则 {{ ms.ruleVersion }}</span>
          <span class="sep">·</span>
          <span>{{ ms.task.finishedAt || '核验完成时间未知' }}</span>
        </div>
      </header>

      <div v-if="signedAt" class="signstate pass">
        <span class="ss-tag">已签发</span>
        <span>{{ signedAt.by }} · {{ signedAt.at }} · {{ signedAt.conclusion }}</span>
        <span v-if="signedAt.opinion" class="ss-op">意见：{{ signedAt.opinion }}</span>
      </div>
      <div v-else-if="ms.returned" class="signstate back">
        <span class="ss-tag">已退回</span>
        <span>{{ ms.returned.by }} · {{ ms.returned.at }}</span>
        <span v-if="ms.returned.opinion" class="ss-op">意见：{{ ms.returned.opinion }}</span>
      </div>

      <section class="summary">
        <div class="s-line">{{ conclusion }}</div>
        <StateCountBar :counts="summary.counts" :clickable="false" />
        <div class="s-note">
          需人工复核 {{ Math.round(summary.humanRate * 100) }}%
          <span class="sep">·</span>
          机器判定 {{ entries.filter((e) => e.origin === 'machine').length }} 条
          <span class="sep">·</span>
          人工判定 {{ entries.filter((e) => e.origin === 'human').length }} 条
        </div>
      </section>

      <section v-if="summary.counts.pending" class="pending-note">
        <template v-if="isQa">
          尚有 {{ summary.counts.pending }} 条机器给不出可靠结论，建议点开证据快照对照原文自行判断。
        </template>
        <template v-else>
          尚有 {{ summary.counts.pending }} 条待人工确认，未产生结论。当前报告不完整，不能作为送外审的依据。
        </template>
      </section>

      <section class="items">
        <div
          v-for="e in entries"
          :key="e.no"
          class="item"
          :class="{ 'is-open': open.has(e.no) }"
        >
          <div class="i-top">
            <span class="i-no">[{{ e.no }}]</span>
            <StateBadge :code="e.state" />
            <span class="i-origin">{{ originText(e) }}</span>
          </div>

          <div class="i-quote">{{ e.raw }}</div>

          <div class="i-body">
            <div class="i-line">
              <span class="i-k">证据</span>
              <span class="i-v">{{ e.evidence?.response || '无证据快照' }}</span>
            </div>
            <div v-if="e.human?.reason" class="i-line">
              <span class="i-k">人工依据</span>
              <span class="i-v">{{ e.human.reason }}</span>
            </div>
            <div v-if="e.changed" class="i-line">
              <span class="i-k">改判</span>
              <span class="i-v">机器初判为「{{ getState(e.machine.state).label }}」，人工改为「{{ getState(e.state).label }}」。</span>
            </div>
            <div v-if="!e.state" class="i-line">
              <span class="i-k">状态</span>
              <span class="i-v">待人工确认，尚未出结论。</span>
            </div>
          </div>

          <button class="ev-toggle" @click="toggle(e.no)">
            {{ open.has(e.no) ? '收起证据快照' : '展开证据快照' }}
          </button>

          <div v-show="open.has(e.no)" class="ev">
            <div class="ev-row"><span class="ev-k">查询语句</span><span class="ev-v mono">{{ e.evidence?.query || '—' }}</span></div>
            <div class="ev-row"><span class="ev-k">数据源</span><span class="ev-v">{{ e.evidence?.source || '—' }}</span></div>
            <div class="ev-row"><span class="ev-k">获取时间</span><span class="ev-v mono">{{ e.evidence?.fetchedAt || '—' }}</span></div>
            <div class="ev-row"><span class="ev-k">响应摘要</span><span class="ev-v">{{ e.evidence?.response || '—' }}</span></div>
            <div class="ev-note">
              {{ isQa
                ? '证据随本条结果一并保存，可点开对照原文自行核对。'
                : '证据随报告一并保存。作者若对结论有异议，可直接对着证据反驳，而不是只能接受或申诉。' }}
            </div>
          </div>
        </div>
      </section>

      <footer class="r-foot">
        <div v-if="session.role === 'editor' && !signedAt && !isQa" class="sign">
          <div class="sign-title">终审签发</div>
          <div class="sign-note tiny">
            签发只改变稿件流转状态，不改动任何条目结论；已出具的报告不提供内容修改入口。
          </div>

          <div v-if="issueBlocker" class="sign-block">{{ issueBlocker }}</div>

          <div class="sign-actions">
            <textarea
              v-model="opinion"
              rows="2"
              placeholder="签发意见（签发通过时必填）"
              :disabled="!canIssue"
            />
            <div class="sign-btns">
              <span v-if="signError" class="sign-err">{{ signError }}</span>
              <button :disabled="!canIssue || signing" @click="issue('return')">退回作者</button>
              <button class="primary" :disabled="!canIssue || signing" @click="issue('pass')">
                {{ signing ? '提交中…' : '签发并通过' }}
              </button>
            </div>
          </div>
        </div>
        <div v-else class="foot-note tiny">
          本报告仅为引用事实层面的核查结论，不对论文的学术价值、方法正确性与结论可靠性作任何评价。
        </div>
      </footer>
    </article>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; align-items: center; }

.toolbar {
  width: 100%;
  max-width: 780px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.tools { display: flex; gap: 6px; }

.report {
  width: 100%;
  max-width: 780px;
  background: var(--bg-surface);
  border: 1px solid var(--line-1);
  border-radius: var(--radius);
  padding: 36px 44px 28px;
}

.r-kicker { font-size: 11px; letter-spacing: 2px; color: var(--text-3); margin-bottom: 10px; }
.r-title {
  font-family: var(--font-serif);
  font-size: 21px;
  font-weight: 500;
  line-height: 1.5;
  margin: 0 0 10px;
}
.r-meta { font-size: 12px; color: var(--text-3); display: flex; gap: 6px; flex-wrap: wrap; }
.sep { opacity: 0.5; }

.summary { margin: 24px 0 8px; padding: 16px 0; border-top: 1px solid var(--line-1); border-bottom: 1px solid var(--line-1); }
.s-line { font-size: 14px; line-height: 1.8; margin-bottom: 12px; }
.s-note { font-size: 12px; color: var(--text-3); margin-top: 10px; display: flex; gap: 6px; }

.items { margin-top: 6px; }

.pending-note {
  margin-top: 14px;
  font-size: 12px;
  line-height: 1.8;
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  background: var(--bg-sunken);
  border: 1px dashed var(--line-2);
  color: var(--text-2);
}

.item { padding: 16px 0; border-bottom: 1px solid var(--line-1); }
.item.is-open { background: transparent; }

.i-top { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; flex-wrap: wrap; }
.i-no { font-size: 12px; color: var(--text-2); font-variant-numeric: tabular-nums; }
.i-origin { font-size: 11px; color: var(--text-3); }

.i-quote {
  font-family: var(--font-serif);
  font-size: 13px;
  line-height: 1.8;
  color: var(--text-2);
  padding-left: 10px;
  border-left: 2px solid var(--line-1);
  margin-bottom: 10px;
  word-break: break-word;
}

.i-body { display: flex; flex-direction: column; gap: 4px; }
.i-line { display: flex; gap: 8px; font-size: 12.5px; line-height: 1.75; }
.i-k { flex: none; width: 52px; font-size: 11px; color: var(--text-3); }
.i-v { flex: 1; min-width: 0; }

.ev-toggle { font-size: 11.5px; padding: 2px 8px; margin-top: 8px; color: var(--text-2); }

.ev { margin-top: 8px; padding: 10px 12px; background: var(--bg-sunken); border-radius: var(--radius-sm); }
.ev-row { display: flex; gap: 8px; font-size: 12px; line-height: 1.9; }
.ev-k { flex: none; width: 60px; color: var(--text-3); font-size: 11px; }
.ev-v { flex: 1; min-width: 0; word-break: break-word; }
.mono { font-variant-numeric: tabular-nums; }
.ev-note { font-size: 11px; color: var(--text-3); line-height: 1.7; margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--line-1); }

.r-foot { margin-top: 22px; }

/* 签发状态：已签发的报告只读，不再出现任何操作入口 */
.signstate {
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 18px;
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  font-size: 12px;
  line-height: 1.7;
}
.signstate.pass { background: var(--state-verified-bg); color: var(--state-verified-fg); }
.signstate.back { background: var(--state-unsupported-bg); color: var(--state-unsupported-fg); }
.ss-tag { font-weight: 500; }
.ss-op { opacity: 0.85; }

.sign-block {
  margin: 8px 0 10px;
  padding: 7px 10px;
  font-size: 11.5px;
  line-height: 1.7;
  border-radius: var(--radius-sm);
  background: var(--bg-sunken);
  border: 1px dashed var(--line-2);
  color: var(--text-2);
}

.sign-actions textarea:disabled {
  background: var(--bg-sunken);
  color: var(--text-3);
  cursor: not-allowed;
}
.sign-err { font-size: 11.5px; color: var(--state-notfound-fg); margin-right: auto; }
.sign { border: 1px dashed var(--line-2); border-radius: var(--radius-sm); padding: 12px 14px; }
.sign-title { font-size: 13px; font-weight: 500; margin-bottom: 4px; }
.sign-note { line-height: 1.7; margin-bottom: 10px; }
.sign-actions { display: flex; flex-direction: column; gap: 8px; }
.sign-btns { display: flex; gap: 6px; justify-content: flex-end; }

.foot-note { font-size: 11.5px; color: var(--text-3); line-height: 1.8; }

.empty { padding: 48px; text-align: center; color: var(--text-3); font-size: 13px; }
</style>
