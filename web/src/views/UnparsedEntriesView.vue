<script setup>
import { computed, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useManuscriptStore } from '@/stores/manuscripts'

const store = useManuscriptStore()
const router = useRouter()

/**
 * 待补录清单。解析失败的条目集中在这里，不被静默丢弃——
 * 这是方案说明第八节（五）：系统要明确告诉使用者「这几条我拆不出来」，
 * 而不是给一份看似完整、实际漏了几条的报告。
 */
const rows = computed(() =>
  store.items
    .filter((m) => m.demo)
    .flatMap((m) => store.unparsed(m).map((e) => ({ ...e, msId: m.id, msTitle: m.title })))
)

const draft = reactive({})

function init(row) {
  const key = `${row.msId}-${row.no}`
  if (!draft[key]) {
    draft[key] = {
      title: row.title || '',
      authors: row.authors || '',
      year: row.year || '',
      arxivId: row.arxivId || '',
      venue: row.venue || '',
    }
  }
  return draft[key]
}

function keyOf(row) {
  return `${row.msId}-${row.no}`
}

function ready(row) {
  const d = draft[keyOf(row)]
  return Boolean(d && d.title.trim() && d.authors.trim())
}

const saving = ref('')
const saveError = ref('')

async function save(row) {
  const key = keyOf(row)
  if (!ready(row) || saving.value) return
  saving.value = key
  saveError.value = ''
  try {
    await store.refillEntry(row.msId, row.no, { ...draft[key] })
    delete draft[key]
  } catch (e) {
    saveError.value = e?.message || '保存失败，请重试'
  } finally {
    saving.value = ''
  }
}
</script>

<template>
  <div class="page">
    <div class="head">
      <div>
        <div class="ttl">待补录 {{ rows.length }} 条</div>
        <div class="tiny">补齐标题与作者后重新进入核验流程；补全前不计入任何结论，也不算作「核验通过」。</div>
      </div>
      <button @click="router.push({ name: 'review' })">返回队列</button>
    </div>

    <div v-if="!rows.length" class="card empty">没有待补录条目</div>

    <div v-for="row in rows" :key="keyOf(row)" class="card item">
      <div class="item-head">
        <div class="hl">
          <span class="mono">{{ row.msId }}</span>
          <span class="no">#{{ row.no }}</span>
          <span class="tiny">{{ row.msTitle }}</span>
        </div>
        <span class="err">{{ row.parseError }}</span>
      </div>

      <div class="raw">{{ row.raw }}</div>

      <div class="form">
        <label class="f">
          <span class="fl">标题<b>*</b></span>
          <input v-model="init(row).title" placeholder="文献标题" />
        </label>
        <label class="f">
          <span class="fl">作者<b>*</b></span>
          <input v-model="init(row).authors" placeholder="第一作者 et al." />
        </label>
        <label class="f narrow">
          <span class="fl">年份</span>
          <input v-model="init(row).year" placeholder="2023" />
        </label>
        <label class="f">
          <span class="fl">编号</span>
          <input v-model="init(row).arxivId" placeholder="arXiv / DOI" />
        </label>
        <button
          class="primary"
          :disabled="!ready(row) || saving === keyOf(row)"
          @click="save(row)"
        >{{ saving === keyOf(row) ? '保存中…' : '保存并重新入队' }}</button>
      </div>
      <div v-if="saveError" class="err-line">{{ saveError }}</div>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; max-width: 900px; }

.head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; }
.ttl { font-size: 15px; font-weight: 500; margin-bottom: 3px; }

.item { padding: 14px 16px; }
.item-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 8px; }
.hl { display: flex; align-items: baseline; gap: 8px; }
.mono { font-variant-numeric: tabular-nums; font-size: 12px; color: var(--text-2); }
.no { font-size: 12px; color: var(--text-3); }
.err {
  font-size: 11px;
  color: var(--state-unsupported-fg);
  background: var(--state-unsupported-bg);
  border: 1px solid var(--state-unsupported-line);
  border-radius: 999px;
  padding: 1px 8px;
  white-space: nowrap;
}

.raw {
  font-size: 11.5px;
  color: var(--text-2);
  line-height: 1.7;
  background: var(--bg-sunken);
  border-radius: var(--radius-sm);
  padding: 8px 10px;
  margin-bottom: 10px;
  word-break: break-word;
}

.form { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr) 80px minmax(0, 1fr) auto; gap: 8px; align-items: end; }
.f { display: flex; flex-direction: column; gap: 3px; }
.fl { font-size: 11px; color: var(--text-3); }
.fl b { color: var(--state-notfound-fg); font-weight: 400; margin-left: 2px; }

.empty { padding: 44px; text-align: center; color: var(--text-3); font-size: 13px; }
.err-line { margin-top: 8px; font-size: 11.5px; color: var(--state-notfound-fg); }
</style>
