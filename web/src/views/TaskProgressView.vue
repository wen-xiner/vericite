<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useManuscriptStore } from '@/stores/manuscripts'

const route = useRoute()
const router = useRouter()
const store = useManuscriptStore()

const ms = computed(() => store.byId(route.params.id))

const taskId = ref(null)
const state = ref('idle') // idle | queued | running | done | failed
const done = ref(0)
const total = ref(0)
const degraded = ref(0)
const taskNote = ref('')
const actionError = ref('')
const busy = ref(false)
let timer = null

const running = computed(() => state.value === 'queued' || state.value === 'running')
const finished = computed(() => state.value === 'done')
const pct = computed(() =>
  total.value ? Math.round((Math.min(done.value, total.value) / total.value) * 100) : 0
)

const degradedEntries = computed(() =>
  store.entryViews(ms.value).filter((e) => e.layers?.existence === 'unverified')
)

function apply(t) {
  if (t.taskId != null) taskId.value = t.taskId
  state.value = t.state || 'idle'
  done.value = t.done || 0
  total.value = t.total || 0
  degraded.value = t.degraded || 0
  taskNote.value = t.error || ''
}

/** 进页面先看有没有未完成/已完成的任务，避免刷新后丢失进度 */
async function loadExisting() {
  if (!ms.value) return
  try {
    const res = await store.tasks(ms.value.id)
    const latest = res?.tasks?.[0]
    if (!latest || latest.state === 'idle') return
    apply(latest)
    if (running.value) startPolling()
    else if (finished.value) await store.bootstrap(true)
  } catch {
    /* 拿不到历史任务不影响重新发起 */
  }
}

async function startVerify() {
  if (busy.value) return
  busy.value = true
  actionError.value = ''
  try {
    const res = await store.verify(ms.value.id)
    apply(res)
    if (res.state === 'done') {
      await store.bootstrap(true)
      return
    }
    startPolling()
  } catch (e) {
    actionError.value = e?.message || '发起核验失败'
  } finally {
    busy.value = false
  }
}

function startPolling() {
  stopPolling()
  timer = window.setInterval(poll, 1500)
}

async function poll() {
  if (!taskId.value) return
  try {
    const t = await store.task(taskId.value)
    apply(t)
    if (!running.value) {
      stopPolling()
      // 核验写的是 verifications 表，必须重新拉一次才有新的三层结论
      await store.bootstrap(true)
    }
  } catch (e) {
    actionError.value = e?.message || '进度获取失败'
    stopPolling()
  }
}

function stopPolling() {
  if (timer) {
    window.clearInterval(timer)
    timer = null
  }
}

onMounted(loadExisting)
onUnmounted(stopPolling)
</script>

<template>
  <div v-if="ms" class="page">
    <div class="card head">
      <div class="row1">
        <div>
          <div class="ttl">{{ ms.title }}</div>
          <div class="tiny">{{ ms.id }} · v{{ ms.currentVersion }} · 规则 {{ ms.ruleVersion }}</div>
        </div>
        <div class="state">
          <span class="pill" :class="running || finished ? 'run' : 'done'">
            {{ running ? '核验中' : finished ? '已完成' : state === 'failed' ? '失败' : '未开始' }}
          </span>
        </div>
      </div>

      <div class="bar"><span :style="{ width: pct + '%' }" /></div>

      <div class="row2">
        <span class="tiny">已核验 {{ Math.min(done, total) }} / {{ total || '—' }} 条</span>
        <span class="tiny">{{ pct }}%</span>
      </div>

      <div v-if="actionError" class="err">{{ actionError }}</div>
      <div v-if="taskNote" class="tasknote">{{ taskNote }}</div>

      <div class="actions">
        <button v-if="!running && !finished" class="primary" :disabled="busy" @click="startVerify">
          {{ busy ? '发起中…' : '发起核验' }}
        </button>
        <button v-if="running" disabled>正在进行，请稍候</button>
        <button v-if="finished" class="primary" @click="router.push({ name: 'manuscript', params: { id: ms.id } })">
          查看条目
        </button>
        <button v-if="finished" @click="router.push({ name: 'review' })">去复核</button>
        <span class="tiny note">离开本页不会中断后台任务；进度靠轮询任务标识获得。</span>
      </div>
    </div>

    <div class="card block">
      <div class="block-head">
        <span>降级条目</span>
        <span class="tiny">{{ degradedEntries.length }} 条</span>
      </div>
      <p class="hint">
        外部接口不可用时，该条目直接标为「无法核验」——不重试、不阻塞整篇稿件、
        不影响其余条目。降级不是失败，是把不确定性明确写进报告。
      </p>
      <div v-for="e in degradedEntries" :key="e.no" class="deg">
        <span class="no">#{{ e.no }}</span>
        <span class="deg-title">{{ e.title || e.raw }}</span>
        <span class="tiny">{{ e.evidence?.response }}</span>
      </div>
      <div v-if="!degradedEntries.length" class="tiny" style="padding: 8px 0;">本次没有降级条目</div>
    </div>
  </div>

  <div v-else class="card empty">稿件不存在</div>
</template>

<style scoped>
.page { max-width: 820px; display: flex; flex-direction: column; gap: 12px; }

.head { padding: 16px 18px; }
.row1 { display: flex; align-items: flex-start; justify-content: space-between; margin-bottom: 14px; }
.ttl { font-size: 15px; font-weight: 500; margin-bottom: 4px; }

.pill { font-size: 11px; padding: 2px 9px; border-radius: 999px; border: 1px solid; }
.pill.run { background: var(--accent-bg); border-color: var(--state-verified-line); color: var(--accent); }
.pill.done { background: var(--state-verified-bg); border-color: var(--state-verified-line); color: var(--state-verified-fg); }

.bar { height: 8px; border-radius: 4px; background: var(--bg-sunken); overflow: hidden; }
.bar > span { display: block; height: 100%; background: var(--accent); transition: width 0.3s linear; }

.row2 { display: flex; justify-content: space-between; margin-top: 6px; }
.actions { display: flex; align-items: center; gap: 8px; margin-top: 14px; flex-wrap: wrap; }
.note { margin-left: auto; }

.err {
  margin-top: 10px;
  font-size: 11.5px;
  line-height: 1.7;
  padding: 6px 10px;
  border-radius: var(--radius-sm);
  background: var(--state-notfound-bg);
  color: var(--state-notfound-fg);
}
.tasknote {
  margin-top: 10px;
  font-size: 11.5px;
  line-height: 1.7;
  padding: 6px 10px;
  border-radius: var(--radius-sm);
  background: var(--bg-sunken);
  color: var(--text-2);
}

.block { padding: 14px 18px; }
.block-head { display: flex; justify-content: space-between; font-size: 13px; font-weight: 500; margin-bottom: 8px; }
.hint { font-size: 12px; line-height: 1.8; color: var(--text-2); margin-bottom: 10px; }

.deg {
  display: flex;
  align-items: baseline;
  gap: 8px;
  padding: 7px 0;
  border-top: 1px solid var(--line-1);
  font-size: 12px;
}
.no { color: var(--text-3); font-variant-numeric: tabular-nums; }
.deg-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.empty { padding: 40px; text-align: center; color: var(--text-3); font-size: 13px; }
</style>
