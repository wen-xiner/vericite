<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ArticleBody from '@/components/ArticleBody.vue'
import EntryList from '@/components/EntryList.vue'
import StateCountBar from '@/components/StateCountBar.vue'
import { useSessionStore } from '@/stores/session'
import { useManuscriptStore } from '@/stores/manuscripts'
import { MANUSCRIPT_STATUS } from '@/constants/navigation'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const store = useManuscriptStore()

const ms = computed(() => store.byId(route.params.id))
/** 问答线没有版本迭代、复核与签发，页面上要按 kind 收掉这些动作 */
const isQa = computed(() => ms.value?.kind === 'qa')
const entries = computed(() => (ms.value?.demo ? store.verifiable(ms.value) : []))
const unparsed = computed(() => (ms.value?.demo ? store.unparsed(ms.value) : []))
const summary = computed(() => (ms.value?.demo ? store.summary(ms.value) : null))
const queue = computed(() => (ms.value?.demo ? store.reviewQueue(ms.value) : []))

/** 问答线没有「复核中/待签发」，状态要按核验任务说人话 */
const statusLabel = computed(() => {
  if (!ms.value) return ''
  if (!isQa.value) return MANUSCRIPT_STATUS[ms.value.status]?.label || ms.value.status
  const s = ms.value.task?.state
  return s === 'running' || s === 'queued' ? '核验中' : '已核验'
})

/** 作者越权访问他人稿件：当成不存在，不提示「无权限」，避免暴露稿件存在性 */
const forbidden = computed(
  () => session.role === 'author' && ms.value && ms.value.ownerId !== session.userId
)

const selectedNo = ref(null)
const filter = ref('')
const version = ref(ms.value?.currentVersion || 1)

function select(no) {
  selectedNo.value = no
}

function goWorkbench() {
  const first = queue.value[0]
  if (!first) return
  router.push({ name: 'workbench', params: { msId: ms.value.id, no: first.no } })
}
</script>

<template>
  <div v-if="!ms" class="card empty">稿件不存在</div>
  <div v-else-if="forbidden" class="card empty">稿件不存在</div>

  <div v-else-if="!ms.demo" class="card empty">
    <div class="empty-title">{{ ms.title }}</div>
    <p class="tiny">这条是列表占位数据，骨架阶段只有 A-0142 接了完整条目。</p>
    <button @click="router.push({ name: 'manuscripts' })">返回列表</button>
  </div>

  <div v-else class="page">
    <div class="card head">
      <div class="head-top">
        <div>
          <div class="ttl">{{ ms.title }}</div>
          <div class="meta">
            <span>{{ ms.id }}</span>
            <span class="sep">·</span>
            <span>{{ ms.authors.join('、') }}</span>
            <span class="sep">·</span>
            <span class="status">{{ statusLabel }}</span>
            <span class="sep">·</span>
            <span>规则 {{ ms.ruleVersion }}</span>
          </div>
        </div>

        <div class="head-actions">
          <div v-if="!isQa" class="vswitch">
            <span class="tiny">依据版本</span>
            <button
              v-for="v in ms.versions"
              :key="v.no"
              class="vbtn"
              :class="{ on: version === v.no }"
              @click="version = v.no"
            >v{{ v.no }}</button>
          </div>
          <button v-if="!isQa && session.role !== 'author'" @click="router.push({ name: 'task', params: { id: ms.id } })">核验进度</button>
          <button v-if="!isQa && session.role !== 'author' && queue.length" class="primary" @click="goWorkbench">
            去复核 {{ queue.length }} 条
          </button>
          <button @click="router.push({ name: 'report', params: { id: ms.id } })">
            {{ isQa ? '核验详情' : '核查报告' }}
          </button>
        </div>
      </div>

      <div class="vnote" v-if="version !== ms.currentVersion">
        正在查看 v{{ version }}；骨架阶段只提供 v{{ ms.currentVersion }} 的条目数据，条目列表可能对不上正文。
      </div>

      <div class="counts">
        <StateCountBar v-model="filter" :counts="summary.counts" />
        <span class="tiny">点任一状态可只看这一类；点正文里的角标可跳条目。</span>
      </div>
    </div>

    <div class="cols">
      <div class="card col-body">
        <div class="col-head">
          <span>正文</span>
          <span class="tiny">v{{ version }} · {{ ms.paragraphs.length }} 段</span>
        </div>
        <div class="col-scroll">
          <ArticleBody
            :paragraphs="ms.paragraphs"
            :entries="entries"
            :citations="ms.citations || []"
            :selected-no="selectedNo"
            @select="select"
          />
        </div>
      </div>

      <div class="card col-list">
        <div class="col-scroll">
          <EntryList
            :entries="entries"
            :selected-no="selectedNo"
            :filter="filter"
            @select="select"
          />
        </div>
        <router-link
          v-if="unparsed.length"
          class="unparsed"
          :to="{ name: 'unparsed' }"
        >
          另有 {{ unparsed.length }} 条解析失败，未计入结论，去补录 →
        </router-link>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; height: 100%; min-height: 0; }

.head { padding: 14px 16px; }
.head-top { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; }

.ttl { font-size: 15px; font-weight: 500; margin-bottom: 5px; }
.meta { font-size: 12px; color: var(--text-2); display: flex; gap: 6px; flex-wrap: wrap; }
.sep { color: var(--text-3); }
.status { color: var(--text-1); }

.head-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }

.vswitch { display: flex; align-items: center; gap: 4px; margin-right: 4px; }
.vbtn {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--line-1);
  background: #fff;
  color: var(--text-2);
}
.vbtn.on { border-color: var(--accent); color: var(--accent); background: var(--accent-bg); }

.vnote {
  margin-top: 10px;
  font-size: 12px;
  padding: 6px 10px;
  border-radius: var(--radius-sm);
  background: var(--state-unsupported-bg);
  border: 1px solid var(--state-unsupported-line);
  color: var(--state-unsupported-fg);
}

.counts {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--line-1);
  flex-wrap: wrap;
}

.cols {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  /* 行高必须定死，否则内容会把 grid 行撑出容器，内部滚动就不生效了 */
  grid-template-rows: minmax(0, 1fr);
  gap: 12px;
  flex: 1;
  min-height: 0;
}

.col-body, .col-list {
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
.col-list .col-scroll { padding: 10px; }

.unparsed {
  flex: none;
  display: block;
  font-size: 11.5px;
  line-height: 1.7;
  padding: 8px 12px;
  border-top: 1px dashed var(--line-2);
  color: var(--text-2);
  background: var(--bg-sunken);
}
.unparsed:hover { color: var(--text-1); }

.empty {
  padding: 48px 24px;
  text-align: center;
  color: var(--text-3);
  font-size: 13px;
}
.empty-title { font-size: 15px; color: var(--text-1); margin-bottom: 6px; }
.empty button { margin-top: 12px; }

/* 窄屏：正文与条目列表上下堆叠，整页滚动（固定行高会把正文压扁） */
@media (max-width: 1080px) {
  .page { height: auto; }
  .cols {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto auto;
    flex: none;
  }
  .col-body, .col-list { overflow: visible; }
  .col-scroll { overflow: visible; }
}
</style>
