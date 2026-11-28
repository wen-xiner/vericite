<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import StateBadge from '@/components/StateBadge.vue'
import { useManuscriptStore } from '@/stores/manuscripts'
import { getState } from '@/domain/states'

const router = useRouter()
const store = useManuscriptStore()

/**
 * 待办按「机器初判状态」分列，但排序不是按五态顺序，是按影响大小：
 * 机器给不出结论的先处理（人一判就能定），其次是疑似不存在，最后是措辞类问题。
 */
const groups = computed(() => {
  const map = new Map()
  for (const e of store.globalQueue) {
    const key = e.machine.state || 'pending'
    if (!map.has(key)) map.set(key, [])
    map.get(key).push(e)
  }
  return [...map.entries()]
    .map(([key, list]) => ({
      key,
      label: getState(key).label,
      rank: getState(key).queueRank,
      list: list.sort((a, b) => a.no - b.no),
    }))
    .sort((a, b) => a.rank - b.rank)
})

const total = computed(() => store.globalQueue.length)

function open(e) {
  router.push({ name: 'workbench', params: { msId: e.msId, no: e.no } })
}
</script>

<template>
  <div class="page">
    <div class="bar">
      <div>
        <span class="big">{{ total }}</span>
        <span class="muted"> 条待人工处理</span>
      </div>
      <div class="tiny">机器初判与人工结论物理分离，工作台上会同时给出两者</div>
    </div>

    <div v-for="g in groups" :key="g.key" class="card group">
      <div class="ghead">
        <StateBadge :code="g.key === 'pending' ? null : g.key" size="md" />
        <span class="gcount">{{ g.list.length }}</span>
      </div>

      <button v-for="e in g.list" :key="e.msId + '-' + e.no" class="row" @click="open(e)">
        <span class="row-l">
          <span class="row-t">{{ e.msTitle }}</span>
          <span class="row-m">
            <span class="mono">{{ e.msId }}</span>
            <span>#{{ e.no }}</span>
            <span class="sep">·</span>
            <span class="clip">{{ e.title || e.raw }}</span>
          </span>
          <span class="why">{{ e.machine.reason }}</span>
        </span>
        <span class="row-r">
          <span class="tiny">→ 复核</span>
        </span>
      </button>
    </div>

    <div v-if="!total" class="card empty">
      <div class="e-title">队列已清空</div>
      <p class="tiny">所有条目都有结论了。可以去查看报告，或由终审编辑签发。</p>
      <button @click="router.push({ name: 'manuscripts' })">回到稿件列表</button>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; max-width: 960px; }

.bar { display: flex; align-items: baseline; justify-content: space-between; padding: 0 2px; }
.big { font-size: 22px; font-weight: 500; font-variant-numeric: tabular-nums; }

.group { padding: 12px 14px 8px; }
.ghead { display: flex; align-items: center; gap: 8px; padding-bottom: 10px; }
.gcount { font-size: 12px; color: var(--text-3); font-variant-numeric: tabular-nums; }

.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  text-align: left;
  padding: 10px 8px;
  border: none;
  border-top: 1px solid var(--line-1);
  background: transparent;
  border-radius: 0;
  cursor: pointer;
}
.row:hover { background: var(--bg-sunken); }

.row-l { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.row-t { font-size: 13px; }
.row-m { font-size: 11px; color: var(--text-3); display: flex; gap: 6px; align-items: center; min-width: 0; }
.clip { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mono { font-variant-numeric: tabular-nums; }
.sep { opacity: 0.5; }
.why { font-size: 11.5px; color: var(--text-2); line-height: 1.6; }

.row-r { flex: none; }

.empty { padding: 44px; text-align: center; color: var(--text-3); font-size: 13px; }
.e-title { font-size: 15px; color: var(--text-1); margin-bottom: 6px; }
.empty button { margin-top: 14px; }
</style>
