<script setup>
import { computed } from 'vue'
import { useManuscriptStore } from '@/stores/manuscripts'
import { STATE_LIST, getState } from '@/domain/states'

const store = useManuscriptStore()

const demo = computed(() => store.byId('A-0142'))
const summary = computed(() => store.summary(demo.value))

const metrics = computed(() => {
  const s = summary.value
  const c = s.counts
  const problem = c.unsupported + c.misattributed + c.not_found
  return [
    { label: '条目总数', value: s.total },
    { label: '问题条目', value: problem, tone: 'notfound' },
    { label: '人工复核率', value: Math.round(s.humanRate * 100) + '%' },
    { label: '无法核验', value: c.unverifiable, tone: 'unverifiable' },
  ]
})

const bars = computed(() =>
  STATE_LIST.map((s) => ({
    ...s,
    n: summary.value.counts[s.code] || 0,
    pct: summary.value.total ? ((summary.value.counts[s.code] || 0) / summary.value.total) * 100 : 0,
  }))
)
</script>

<template>
  <div class="page">
    <div class="cards">
      <div v-for="m in metrics" :key="m.label" class="card metric">
        <div class="m-label">{{ m.label }}</div>
        <div class="m-value" :style="m.tone ? { color: `var(--state-${m.tone}-fg)` } : {}">{{ m.value }}</div>
      </div>
    </div>

    <div class="card dist">
      <div class="d-head">
        <span>五态分布</span>
        <span class="tiny">A-0142 · {{ summary.total }} 条可核验条目</span>
      </div>
      <div v-for="b in bars" :key="b.code" class="d-row">
        <span class="d-label" :style="{ color: `var(--state-${b.tone}-fg)` }">
          <span class="g">{{ b.glyph }}</span>{{ b.label }}
        </span>
        <span class="d-track">
          <span class="d-fill" :style="{ width: b.pct + '%', background: `var(--state-${b.tone}-line)` }" />
        </span>
        <span class="d-n">{{ b.n }}</span>
      </div>
      <div v-if="summary.counts.pending" class="d-pending">
        另有 {{ summary.counts.pending }} 条待人工确认，未计入任何结论。
      </div>
    </div>

    <div class="card note">
      <div class="n-title">指标口径</div>
      <ul class="list">
        <li>人工复核率 = 未由机器自动定论的条目占比。口径上不含作者侧，只统计核验侧。</li>
        <li>假阴性率需人工复核结果作为对照，本页不展示——没有人工结论时它无法计算，不能拿 0 充数。</li>
        <li>可重放一致性靠缓存保证：同一稿件在缓存有效期内重跑，结论应完全一致。</li>
      </ul>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; max-width: 860px; }

.cards { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
.metric { padding: 12px 14px; }
.m-label { font-size: 11px; color: var(--text-2); }
.m-value { font-size: 22px; font-weight: 500; font-variant-numeric: tabular-nums; margin-top: 2px; }

.dist { padding: 14px 16px; }
.d-head { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 12px; font-size: 13px; font-weight: 500; }

.d-row { display: flex; align-items: center; gap: 10px; padding: 5px 0; }
.d-label { flex: none; width: 110px; font-size: 12px; }
.d-label .g { font-size: 10px; margin-right: 4px; opacity: 0.8; }
.d-track { flex: 1; height: 8px; background: var(--bg-sunken); border-radius: 4px; overflow: hidden; }
.d-fill { display: block; height: 100%; border-radius: 4px; }
.d-n { flex: none; width: 24px; text-align: right; font-size: 12px; font-variant-numeric: tabular-nums; color: var(--text-2); }

.d-pending { margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--line-1); font-size: 11.5px; color: var(--text-3); }

.note { padding: 14px 16px; }
.n-title { font-size: 13px; font-weight: 500; margin-bottom: 8px; }
.list { margin: 0; padding-left: 18px; font-size: 12px; line-height: 1.9; color: var(--text-2); }
</style>
