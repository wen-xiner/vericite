<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useManuscriptStore } from '@/stores/manuscripts'

const route = useRoute()
const router = useRouter()
const store = useManuscriptStore()

const ms = computed(() => store.byId(route.params.id))
const task = computed(() => ms.value?.task || { state: 'idle', done: 0, total: 0, degraded: 0 })

const running = ref(task.value.state === 'running')
const done = ref(task.value.done)
const total = ref(task.value.total || 1)
let timer = null

const pct = computed(() => Math.round((Math.min(done.value, total.value) / total.value) * 100))

const degradedEntries = computed(
  () => store.entryViews(ms.value).filter((e) => e.layers?.existence === 'unverified')
)

// 后端约定：批量核验以任务形式异步执行，前端轮询任务标识拿进度。
// 骨架阶段用定时器模拟，接后端时把 tick() 换成 setInterval(fetchTask, 1500) 即可。
function start() {
  running.value = true
  done.value = 0
  timer = window.setInterval(() => {
    if (done.value >= total.value) {
      stop()
      return
    }
    done.value += 1
  }, 420)
}

function stop() {
  running.value = false
  if (timer) {
    window.clearInterval(timer)
    timer = null
  }
}

onMounted(() => {
  if (running.value) start()
})
onUnmounted(stop)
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
          <span class="pill" :class="running ? 'run' : 'done'">
            {{ running ? '核验中' : done >= total ? '已完成' : '已暂停' }}
          </span>
        </div>
      </div>

      <div class="bar"><span :style="{ width: pct + '%' }" /></div>

      <div class="row2">
        <span class="tiny">已核验 {{ Math.min(done, total) }} / {{ total }} 条</span>
        <span class="tiny">{{ pct }}%</span>
      </div>

      <div class="actions">
        <button v-if="!running && done < total" class="primary" @click="start">模拟推进（骨架用）</button>
        <button v-if="running" @click="stop">暂停</button>
        <button v-if="done >= total" class="primary" @click="router.push({ name: 'manuscript', params: { id: ms.id } })">
          查看条目
        </button>
        <span class="tiny note">离开本页不会中断后台任务；接后端后进度靠轮询任务标识获得。</span>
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
