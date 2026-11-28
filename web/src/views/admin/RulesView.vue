<script setup>
import { computed, reactive, ref } from 'vue'
import { useManuscriptStore } from '@/stores/manuscripts'
import { DEFAULT_RULE } from '@/domain/layers'

const store = useManuscriptStore()

const form = reactive({
  version: store.rule.version,
  autoPassSupportConfidence: store.rule.autoPassSupportConfidence,
  autoPassTraceConfidence: store.rule.autoPassTraceConfidence,
  minSourcesForNotFound: store.rule.minSourcesForNotFound,
})

const saved = ref(false)
const saving = ref(false)
const dirty = computed(() =>
  Object.keys(form).some((k) => form[k] !== store.rule[k])
)

async function save() {
  if (saving.value) return
  saving.value = true
  try {
    await store.updateRule({ ...form })
    saved.value = true
    window.setTimeout(() => (saved.value = false), 2000)
  } finally {
    saving.value = false
  }
}

function reset() {
  Object.assign(form, DEFAULT_RULE)
}
</script>

<template>
  <div class="page">
    <div class="card block">
      <div class="b-head">
        <span>判定阈值</span>
        <span class="tiny">当前生效：{{ store.rule.version }}</span>
      </div>

      <div class="rows">
        <label class="row">
          <span class="r-label">支持度自动通过阈值</span>
          <span class="r-ctrl"><input v-model.number="form.autoPassSupportConfidence" type="number" step="0.05" min="0" max="1" /></span>
          <span class="r-hint">模型支持度初判置信度达到此值才允许自动通过，否则转人工。</span>
        </label>

        <label class="row">
          <span class="r-label">溯源自动通过阈值</span>
          <span class="r-ctrl"><input v-model.number="form.autoPassTraceConfidence" type="number" step="0.05" min="0" max="1" /></span>
          <span class="r-hint">同上，用于第三层。</span>
        </label>

        <label class="row">
          <span class="r-label">判定不存在所需数据源数</span>
          <span class="r-ctrl"><input v-model.number="form.minSourcesForNotFound" type="number" step="1" min="1" max="5" /></span>
          <span class="r-hint">少于该数量时只能落「无法核验」，不能落「疑似不存在」。</span>
        </label>

        <label class="row">
          <span class="r-label">规则版本号</span>
          <span class="r-ctrl"><input v-model="form.version" /></span>
          <span class="r-hint">每次改阈值建议升版本，报告里记录的是核验当时使用的版本。</span>
        </label>
      </div>

      <div class="actions">
        <button class="primary" :disabled="!dirty || saving" @click="save">{{ saving ? '保存中…' : '保存' }}</button>
        <button :disabled="!dirty" @click="reset">恢复默认</button>
        <span v-if="saved" class="ok">已保存，新阈值只对之后的核验生效</span>
      </div>
    </div>

    <div class="card warn-block">
      <div class="b-head"><span>两条硬约束</span></div>
      <ul class="list">
        <li>阈值调整不影响已出具的报告——报告锁定核验当时使用的规则版本，否则历史结论会被事后改写。</li>
        <li>收紧自动通过会抬高人工复核率、压低假阴性率。两个指标必须同时呈现，不能只报有利的一侧。</li>
      </ul>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; max-width: 760px; }

.block { padding: 14px 16px; }
.b-head { display: flex; justify-content: space-between; align-items: baseline; font-size: 13px; font-weight: 500; margin-bottom: 12px; }

.rows { display: flex; flex-direction: column; }
.row {
  display: grid;
  grid-template-columns: 168px 96px minmax(0, 1fr);
  gap: 12px;
  align-items: center;
  padding: 10px 0;
  border-top: 1px solid var(--line-1);
}
.r-label { font-size: 12.5px; }
.r-ctrl input { text-align: right; font-variant-numeric: tabular-nums; }
.r-hint { font-size: 11.5px; color: var(--text-3); line-height: 1.6; }

.actions { display: flex; align-items: center; gap: 8px; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--line-1); }
.ok { font-size: 11.5px; color: var(--state-verified-fg); }

.warn-block { padding: 14px 16px; }
.list { margin: 0; padding-left: 18px; font-size: 12px; line-height: 1.9; color: var(--text-2); }
</style>
