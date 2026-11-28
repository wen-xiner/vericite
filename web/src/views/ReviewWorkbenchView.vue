<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import StateBadge from '@/components/StateBadge.vue'
import { useSessionStore } from '@/stores/session'
import { useManuscriptStore } from '@/stores/manuscripts'
import { STATE_LIST, getState } from '@/domain/states'
import { EXISTENCE_STATES, SUPPORT_STATES, TRACE_STATES } from '@/domain/layers'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const store = useManuscriptStore()

const msId = computed(() => String(route.params.msId))
const no = computed(() => Number(route.params.no))
const ms = computed(() => store.byId(msId.value))
const entry = computed(() => store.findEntry(msId.value, no.value))
const queue = computed(() => (ms.value ? store.reviewQueue(ms.value) : []))
const pos = computed(() => queue.value.findIndex((e) => e.no === no.value) + 1)

/** 论断所在段落与前后各一句，给核查员上下文，而不是只丢一句孤立的论断 */
const ctx = computed(() => {
  const p = ms.value?.paragraphs?.find((x) => x.text.includes(`[[${no.value}]]`))
  if (!p) return null
  const clean = (s) => s.replace(/\[\[\d+\]\]/g, '').trim()
  const sentences = p.text.split(/(?<=[。；])/).filter((s) => s.trim())
  const hit = sentences.findIndex((s) => s.includes(`[[${no.value}]]`))
  if (hit < 0) return { heading: p.heading, before: '', quote: clean(p.text), after: '' }
  return {
    heading: p.heading,
    before: clean(sentences.slice(Math.max(0, hit - 1), hit).join('')),
    quote: clean(sentences[hit]),
    after: clean(sentences.slice(hit + 1, hit + 2).join('')),
  }
})

const EXIST = EXISTENCE_STATES
const SUPP = SUPPORT_STATES
const TRACE = TRACE_STATES

const chosen = ref('')
const reason = ref('')
const showEvidence = ref(false)
const saved = ref(false)
const submitting = ref(false)
const submitError = ref('')

const differs = computed(
  () => Boolean(entry.value?.machine?.state) && chosen.value && chosen.value !== entry.value.machine.state
)
const canSubmit = computed(() => Boolean(chosen.value) && reason.value.trim().length > 0)

const TEMPLATES = ['摘要未涉及该论断，超出原文范围。', '该论断应引自其他文献。', '标题与库中条目不符，需作者提供出处。']

function hydrate() {
  const e = entry.value
  chosen.value = e?.humanState || ''
  reason.value = e?.humanReason || ''
  showEvidence.value = false
  saved.value = false
}

watch(() => [msId.value, no.value], hydrate, { immediate: true })

function pick(code) {
  chosen.value = code
}

function go(delta) {
  const idx = queue.value.findIndex((e) => e.no === no.value)
  const target = queue.value[idx + delta]
  if (target) router.replace({ name: 'workbench', params: { msId: msId.value, no: target.no } })
}

async function submit() {
  if (!canSubmit.value || submitting.value) return
  submitting.value = true
  submitError.value = ''
  try {
    await store.decide(msId.value, no.value, {
      state: chosen.value,
      reason: reason.value.trim(),
      reviewer: session.userName,
    })
    saved.value = true
    const rest = store.reviewQueue(ms.value)
    const next = rest.find((e) => e.no > no.value) || rest[0]
    if (next) router.replace({ name: 'workbench', params: { msId: msId.value, no: next.no } })
    else router.replace({ name: 'review' })
  } catch (e) {
    submitError.value = e?.message || '提交失败，请重试'
  } finally {
    submitting.value = false
  }
}

/** 键盘优先：核查员一天要过上百条，靠鼠标点不过来 */
function onKey(ev) {
  const tag = ev.target?.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA') {
    if (ev.key === 'Enter' && (ev.metaKey || ev.ctrlKey)) submit()
    return
  }
  if (ev.key === 'j') { ev.preventDefault(); go(1) }
  else if (ev.key === 'k') { ev.preventDefault(); go(-1) }
  else if (/^[1-5]$/.test(ev.key)) pick(STATE_LIST[Number(ev.key) - 1].code)
  else if (ev.key === 'Enter') { ev.preventDefault(); submit() }
}

onMounted(() => window.addEventListener('keydown', onKey))
onUnmounted(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <div v-if="!ms || !entry" class="card empty">条目不存在</div>

  <div v-else class="wb">
    <div class="bar">
      <div class="bar-l">
        <span class="bar-ms">{{ ms.title }}</span>
        <span class="tiny">{{ ms.id }} · v{{ ms.currentVersion }}</span>
      </div>
      <div class="bar-r">
        <span class="tiny">待复核 {{ queue.length }} 条 · 当前第 {{ pos }} 条</span>
        <span class="keys">J / K 切换 · 1–5 选状态 · Enter 提交</span>
      </div>
    </div>

    <div class="cols">
      <aside class="col queue">
        <div class="col-head">队列</div>
        <div class="q-scroll">
          <button
            v-for="e in queue"
            :key="e.no"
            class="qi"
            :class="{ on: e.no === no }"
            @click="router.replace({ name: 'workbench', params: { msId, no: e.no } })"
          >
            <div class="qi-top">
              <span class="mono">#{{ e.no }}</span>
              <StateBadge :code="e.machine.state" />
            </div>
            <div class="qi-title">{{ e.title || e.raw }}</div>
          </button>
          <div v-if="!queue.length" class="tiny" style="padding: 12px 4px;">队列已清空</div>
        </div>
      </aside>

      <section class="col compare">
        <div class="col-head">对照</div>
        <div class="c-scroll">
          <div class="blk">
            <div class="blk-l">论断原文 · {{ ctx?.heading || '正文位置已失配' }}</div>
            <div class="quote" v-if="ctx">
              <span class="dim">{{ ctx.before }}</span>
              <mark>{{ ctx.quote }}</mark>
              <span class="dim">{{ ctx.after }}</span>
            </div>
            <div v-else class="tiny">在正文中没有找到对应的引用位置。</div>
          </div>

          <div class="blk">
            <div class="blk-l">文献条目</div>
            <div class="field-row">
              <span class="k">标题</span>
              <span class="v">{{ entry.title || '未解析' }}</span>
            </div>
            <div class="field-row">
              <span class="k">作者</span>
              <span class="v">{{ entry.authors || '未解析' }}</span>
            </div>
            <div class="field-row">
              <span class="k">年份</span>
              <span class="v">{{ entry.year || '未解析' }}</span>
            </div>
            <div class="field-row">
              <span class="k">编号</span>
              <span class="v mono">{{ entry.arxivId || entry.doi || '无' }}</span>
            </div>
            <div class="field-row">
              <span class="k">著录原文</span>
              <span class="v raw">{{ entry.raw }}</span>
            </div>
          </div>

          <div class="blk">
            <div class="blk-l">文献摘要</div>
            <p v-if="entry.abstract" class="abstract">{{ entry.abstract }}</p>
            <p v-else class="tiny">
              该条目未取得摘要{{ entry.layers?.existence === 'exists_variant' ? '（文献未确证，摘要不可得）' : '（数据源未返回）' }}。
              核查员应据此判断是否需要人工提供出处。
            </p>
          </div>

          <div class="blk">
            <button class="ghost ev-toggle" @click="showEvidence = !showEvidence">
              证据快照 {{ showEvidence ? '收起' : '展开' }}
            </button>
            <div v-if="showEvidence" class="ev">
              <div class="field-row"><span class="k">查询</span><span class="v mono">{{ entry.evidence?.query || '—' }}</span></div>
              <div class="field-row"><span class="k">来源</span><span class="v">{{ entry.evidence?.source || '—' }}</span></div>
              <div class="field-row"><span class="k">时间</span><span class="v mono">{{ entry.evidence?.fetchedAt || '—' }}</span></div>
              <div class="field-row"><span class="k">响应</span><span class="v">{{ entry.evidence?.response || '—' }}</span></div>
            </div>
          </div>
        </div>
      </section>

      <aside class="col decide">
        <div class="col-head">判定</div>
        <div class="d-scroll">
          <div class="blk-l">机器初判</div>
          <div class="machine">
            <div class="m-row">
              <span class="m-k">存在性</span>
              <span class="m-v">{{ EXIST[entry.layers?.existence]?.label || '未执行' }}</span>
            </div>
            <div class="m-row">
              <span class="m-k">支持度</span>
              <span class="m-v">
                {{ SUPP[entry.layers?.support?.verdict]?.label || '未执行' }}
                <span v-if="entry.layers?.support" class="conf">{{ entry.layers.support.confidence.toFixed(2) }}</span>
              </span>
            </div>
            <div class="m-row">
              <span class="m-k">溯源</span>
              <span class="m-v">
                {{ TRACE[entry.layers?.trace?.verdict]?.label || '未执行' }}
                <span v-if="entry.layers?.trace" class="conf">{{ entry.layers.trace.confidence.toFixed(2) }}</span>
              </span>
            </div>
            <div class="m-why">{{ entry.machine.reason }}</div>
            <div class="m-meta">机器初判 · 规则 {{ store.rule.version }} · 不可修改</div>
          </div>

          <div class="divider" />

          <div class="blk-l">人工结论</div>
          <div class="states">
            <button
              v-for="(s, i) in STATE_LIST"
              :key="s.code"
              class="st"
              :class="{ on: chosen === s.code }"
              :title="s.description"
              @click="pick(s.code)"
            >
              <span class="st-key">{{ i + 1 }}</span>
              <span class="st-glyph" :style="{ color: `var(--state-${s.tone}-fg)` }">{{ s.glyph }}</span>
              <span class="st-label">{{ s.label }}</span>
            </button>
          </div>

          <div class="blk-l" style="margin-top: 12px;">判定理由（必填）</div>
          <textarea v-model="reason" rows="3" placeholder="写清依据，例如：摘要只描述范式分类，未涉及该致因判断。" />
          <div class="tpl">
            <button v-for="t in TEMPLATES" :key="t" class="tpl-b" @click="reason = t">{{ t }}</button>
          </div>

          <div v-if="differs" class="warn">
            与机器初判（{{ getState(entry.machine.state).label }}）不一致，提交后将计入改判统计。
          </div>

          <div v-if="submitError" class="warn err">{{ submitError }}</div>

          <div class="d-actions">
            <button class="primary" :disabled="!canSubmit || submitting" @click="submit">
              {{ submitting ? '提交中…' : '提交并下一条' }}
            </button>
            <button :disabled="!canSubmit || submitting" @click="pick('unverifiable'); submit()">标为无法核验</button>
          </div>

          <p class="tiny note">
            提交时自动记录处理人与时间；机器初判不会被覆盖，两者分列保存。
          </p>
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.wb { display: flex; flex-direction: column; gap: 10px; height: 100%; min-height: 0; }

.bar { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; flex: none; }
.bar-l { display: flex; align-items: baseline; gap: 8px; min-width: 0; }
.bar-ms { font-size: 14px; font-weight: 500; }
.bar-r { display: flex; align-items: center; gap: 12px; }
.keys {
  font-size: 11px;
  color: var(--text-3);
  border: 1px solid var(--line-1);
  border-radius: 999px;
  padding: 2px 9px;
  background: var(--bg-surface);
}

.cols {
  display: grid;
  grid-template-columns: 200px minmax(0, 1fr) 280px;
  grid-template-rows: minmax(0, 1fr);
  gap: 10px;
  flex: 1;
  min-height: 0;
}

.col {
  background: var(--bg-surface);
  border: 1px solid var(--line-1);
  border-radius: var(--radius);
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}
.col-head {
  flex: none;
  font-size: 11px;
  color: var(--text-3);
  padding: 8px 12px;
  border-bottom: 1px solid var(--line-1);
}

.q-scroll, .c-scroll, .d-scroll { flex: 1; min-height: 0; overflow: auto; }
.q-scroll { padding: 8px; }
.c-scroll { padding: 14px; }
.d-scroll { padding: 12px; }

.qi {
  display: block;
  width: 100%;
  text-align: left;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  padding: 7px 8px;
  background: transparent;
  margin-bottom: 2px;
}
.qi:hover { background: var(--bg-sunken); }
.qi.on { background: var(--bg-sunken); border-color: var(--line-2); }
.qi-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; margin-bottom: 2px; }
.qi-title {
  font-size: 11.5px;
  color: var(--text-2);
  line-height: 1.4;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.blk + .blk { margin-top: 16px; }
.blk-l { font-size: 11px; color: var(--text-3); margin-bottom: 6px; }

.quote {
  font-family: var(--font-serif);
  font-size: 14px;
  line-height: 1.95;
  padding: 10px 12px;
  background: var(--state-unsupported-bg);
  border: 1px solid var(--state-unsupported-line);
  border-radius: var(--radius-sm);
}
.quote mark { background: transparent; color: var(--state-unsupported-fg); font-weight: 500; }
.quote .dim { color: rgba(0, 0, 0, 0.35); }

.field-row { display: flex; gap: 8px; font-size: 12.5px; line-height: 1.9; }
.field-row + .field-row { border-top: 1px dashed var(--line-1); }
.k { flex: none; width: 52px; color: var(--text-3); font-size: 11.5px; }
.v { flex: 1; min-width: 0; word-break: break-word; }
.v.raw { color: var(--text-2); font-size: 11.5px; }
.mono { font-variant-numeric: tabular-nums; }

.abstract {
  font-size: 12.5px;
  line-height: 1.85;
  color: var(--text-2);
  padding: 10px 12px;
  border: 1px solid var(--line-1);
  border-radius: var(--radius-sm);
  max-height: 180px;
  overflow: auto;
}

.ev-toggle { font-size: 12px; }
.ev { margin-top: 8px; padding: 8px 10px; background: var(--bg-sunken); border-radius: var(--radius-sm); }

.machine {
  background: var(--bg-sunken);
  border-radius: var(--radius-sm);
  padding: 10px 12px;
}
.m-row { display: flex; justify-content: space-between; font-size: 12px; line-height: 2; }
.m-k { color: var(--text-2); }
.conf { font-size: 10.5px; color: var(--text-3); margin-left: 4px; font-variant-numeric: tabular-nums; }
.m-why {
  font-size: 11.5px;
  color: var(--text-2);
  line-height: 1.7;
  margin-top: 6px;
  padding-top: 6px;
  border-top: 1px solid var(--line-1);
}
.m-meta { font-size: 10.5px; color: var(--text-3); margin-top: 4px; }

.divider { height: 1px; background: var(--line-1); margin: 14px 0; }

.states { display: flex; flex-direction: column; gap: 3px; }
.st {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  text-align: left;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  padding: 5px 8px;
  background: transparent;
  font-size: 12.5px;
}
.st:hover { background: var(--bg-sunken); }
.st.on { border-color: var(--line-2); background: var(--bg-sunken); font-weight: 500; }
.st-key {
  font-size: 10px;
  color: var(--text-3);
  border: 1px solid var(--line-1);
  border-radius: 3px;
  width: 16px;
  height: 16px;
  line-height: 14px;
  text-align: center;
  flex: none;
}
.st-glyph { flex: none; font-size: 11px; width: 12px; text-align: center; }

.tpl { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; }
.tpl-b { font-size: 11px; padding: 2px 7px; color: var(--text-2); }

.warn {
  margin-top: 10px;
  font-size: 11.5px;
  line-height: 1.7;
  padding: 6px 10px;
  border-radius: var(--radius-sm);
  background: var(--accent-bg);
  color: var(--accent);
}
.warn.err { background: var(--state-notfound-bg); color: var(--state-notfound-fg); }

.d-actions { display: flex; gap: 6px; margin-top: 12px; }
.d-actions button { flex: 1; }
.note { margin-top: 8px; line-height: 1.6; }

.empty { padding: 48px; text-align: center; color: var(--text-3); font-size: 13px; }
</style>
