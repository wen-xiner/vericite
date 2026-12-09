<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import ArticleBody from '@/components/ArticleBody.vue'
import EntryList from '@/components/EntryList.vue'
import StateCountBar from '@/components/StateCountBar.vue'
import { useQaStore } from '@/stores/qa'
import { useSessionStore } from '@/stores/session'
import { api } from '@/services'

/**
 * 读者/研究者：提问 → 看答案 → 每条引用都能点开看可信度。
 *
 * 这里只做「展示 + 触发」，所有推导都在 qa store 里，与稿件详情页共用
 * 同一套 resolveEntry，同一个条目不会在两个页面显示成两种结论。
 */
const store = useQaStore()
const session = useSessionStore()

const question = ref('')
const topK = ref(5)
const filter = ref('')
const selectedNo = ref(null)

const samples = [
  '检索增强生成如何缓解大语言模型的幻觉问题？',
  'RAG 系统里重排序起什么作用？',
  '如何评估检索增强生成的效果？',
]

const canAsk = computed(() => !store.asking && question.value.trim().length >= 2)

const progress = computed(() => {
  const t = store.taskState
  if (!t) return ''
  return `${t.done}/${t.total}`
})

function submit() {
  if (!canAsk.value) return
  selectedNo.value = null
  filter.value = ''
  store.ask(question.value, topK.value)
}

function useSample(text) {
  question.value = text
  submit()
}

function openSession(id) {
  selectedNo.value = null
  filter.value = ''
  store.openSession(id)
}

function select(no) {
  selectedNo.value = selectedNo.value === no ? null : no
}

onMounted(() => {
  store.loadHistory(session.userId || undefined)
  // 首次提问要载嵌入模型，进页面先顶起来；失败不影响提问，只是慢一点
  api.qaWarm().catch(() => {})
})

onBeforeUnmount(() => store.stopPolling())
</script>

<template>
  <div class="page">
    <div class="card askbar">
      <textarea
        v-model="question"
        class="input"
        rows="2"
        placeholder="问点什么，例如：检索增强生成怎么缓解幻觉？（Ctrl + Enter 发送）"
        @keydown.ctrl.enter="submit"
        @keydown.meta.enter="submit"
      />
      <div class="askfoot">
        <div class="opts">
          <label class="tiny">
            召回
            <select v-model.number="topK" class="sel">
              <option :value="3">3 篇</option>
              <option :value="5">5 篇</option>
              <option :value="10">10 篇</option>
            </select>
          </label>
          <span v-if="store.verifying" class="tiny running">
            核验中 {{ progress }}
          </span>
          <span v-else-if="store.loadingDetail" class="tiny running">正在取回结论…</span>
        </div>
        <button class="primary" :disabled="!canAsk" @click="submit">
          {{ store.asking ? '检索并生成…' : '提问' }}
        </button>
      </div>
    </div>

    <div v-if="store.history.length" class="hist">
      <span class="tiny">最近提问</span>
      <button
        v-for="h in store.history.slice(0, 6)"
        :key="h.sessionId"
        class="hchip"
        :class="{ on: store.current?.sessionId === h.sessionId }"
        @click="openSession(h.sessionId)"
      >{{ h.question }}</button>
    </div>

    <div v-if="store.error" class="card err">{{ store.error }}</div>

    <div v-if="!store.manuscript" class="card empty">
      <div class="empty-title">问一个问题，答案里的每条引用都会单独核验</div>
      <p class="tiny">
        系统会在 143 篇论文里检索相关材料，生成带引用的回答，然后逐条判断：
        文献是否真实存在、内容是否支持这句话、归属是否正确。
      </p>
      <div class="samples">
        <button v-for="s in samples" :key="s" class="sample" @click="useSample(s)">{{ s }}</button>
      </div>
    </div>

    <div v-else class="cols">
      <div class="card col-main">
        <div class="col-head">
          <span>回答</span>
          <span class="tiny">
            {{ store.paragraphs.length }} 段 · 引用 {{ store.entries.length }} 条
          </span>
        </div>
        <div class="col-scroll">
          <ArticleBody
            :paragraphs="store.paragraphs"
            :entries="store.entries"
            :citations="store.citations"
            :selected-no="selectedNo"
            @select="select"
          />

          <div v-if="store.note" class="note">{{ store.note }}</div>

          <details v-if="store.retrieved.length" class="src">
            <summary>检索来源 {{ store.retrieved.length }} 篇</summary>
            <ol>
              <li v-for="r in store.retrieved" :key="r.rank">
                <span class="src-t">{{ r.title }}</span>
                <span class="src-m">arXiv:{{ r.arxivId }} · 相似度 {{ r.score }}</span>
              </li>
            </ol>
          </details>
        </div>
      </div>

      <div class="card col-side">
        <div class="col-head">
          <span>引用可信度</span>
          <span class="tiny">{{ store.verifying ? '核验中' : '点条目看依据' }}</span>
        </div>
        <div class="counts">
          <StateCountBar v-model="filter" :counts="store.summary.counts" />
          <p v-if="store.summary.counts.pending" class="hint">
            标为「待人工确认」的条目，机器给不出可靠结论，建议点开对照原文自行判断。
          </p>
        </div>
        <div class="col-scroll">
          <EntryList
            :entries="store.entries"
            :selected-no="selectedNo"
            :filter="filter"
            @select="select"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; height: 100%; min-height: 0; }

.askbar { padding: 12px 14px; flex: none; }

.input {
  width: 100%;
  resize: vertical;
  min-height: 54px;
  max-height: 160px;
  padding: 9px 11px;
  font-size: 13.5px;
  line-height: 1.6;
  font-family: inherit;
  color: var(--text-1);
  background: var(--bg-sunken);
  border: 1px solid var(--line-1);
  border-radius: var(--radius-sm);
  outline: none;
}
.input:focus { border-color: var(--accent); background: var(--bg-surface); }

.askfoot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 9px;
}
.opts { display: flex; align-items: center; gap: 12px; }
.sel {
  font-size: 12px;
  padding: 2px 4px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--line-1);
  background: var(--bg-surface);
  color: var(--text-2);
}
.running { color: var(--accent); }

.hist {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  flex: none;
  padding: 0 2px;
}
.hchip {
  font-size: 11.5px;
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding: 3px 9px;
  border-radius: 999px;
  border: 1px solid var(--line-1);
  background: var(--bg-surface);
  color: var(--text-2);
  cursor: pointer;
}
.hchip:hover { border-color: var(--line-2); color: var(--text-1); }
.hchip.on { border-color: var(--accent); color: var(--accent); background: var(--accent-bg); }

.err {
  flex: none;
  padding: 10px 14px;
  font-size: 12.5px;
  color: var(--state-notfound-fg);
  background: var(--state-notfound-bg);
  border: 1px solid var(--state-notfound-line);
}

.cols {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  /* 行高必须定死，否则内容会把 grid 行撑出容器，内部滚动失效 */
  grid-template-rows: minmax(0, 1fr);
  gap: 12px;
  flex: 1;
  min-height: 0;
}

.col-main, .col-side {
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}

.col-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  font-size: 12px;
  color: var(--text-2);
  padding: 10px 14px;
  border-bottom: 1px solid var(--line-1);
  flex: none;
}

.col-scroll { flex: 1; min-height: 0; overflow: auto; padding: 14px; }
.col-side .col-scroll { padding: 10px; }

.counts {
  flex: none;
  padding: 9px 12px;
  border-bottom: 1px solid var(--line-1);
}

.hint {
  margin: 7px 0 0;
  font-size: 11px;
  line-height: 1.6;
  color: var(--text-3);
}

.note {
  margin-top: 14px;
  font-size: 12px;
  line-height: 1.7;
  padding: 8px 11px;
  border-radius: var(--radius-sm);
  background: var(--state-unsupported-bg);
  border: 1px solid var(--state-unsupported-line);
  color: var(--state-unsupported-fg);
}

.src { margin-top: 16px; border-top: 1px dashed var(--line-2); padding-top: 10px; }
.src summary {
  font-size: 12px;
  color: var(--text-2);
  cursor: pointer;
  list-style: none;
}
.src summary::-webkit-details-marker { display: none; }
.src summary::before { content: '▸ '; color: var(--text-3); }
.src[open] summary::before { content: '▾ '; }
.src ol { margin: 8px 0 0; padding-left: 18px; }
.src li { font-size: 12px; line-height: 1.65; margin-bottom: 5px; }
.src-t { display: block; color: var(--text-1); }
.src-m { display: block; font-size: 11px; color: var(--text-3); }

.empty { padding: 40px 24px; text-align: center; }
.empty-title { font-size: 14px; color: var(--text-1); margin-bottom: 8px; }
.empty .tiny { max-width: 480px; margin: 0 auto; line-height: 1.75; }

.samples {
  display: flex;
  flex-direction: column;
  gap: 6px;
  align-items: center;
  margin-top: 18px;
}
.sample {
  font-size: 12.5px;
  padding: 6px 12px;
  border-radius: 999px;
  border: 1px solid var(--line-1);
  background: var(--bg-surface);
  color: var(--text-2);
  cursor: pointer;
}
.sample:hover { border-color: var(--accent); color: var(--accent); background: var(--accent-bg); }

/* 窄屏（笔记本 1024/1366 缩放后）：改上下堆叠 + 整页滚动。
   不要用固定行高，否则答案区会被压成一百多像素，一段都看不全。 */
@media (max-width: 1080px) {
  .page { height: auto; }
  .cols {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto auto;
    flex: none;
  }
  .col-main, .col-side { overflow: visible; }
  .col-scroll { overflow: visible; }
  .col-side .col-scroll { padding: 8px; }
}
</style>
