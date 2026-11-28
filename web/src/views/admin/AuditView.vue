<script setup>
import { computed } from 'vue'
import StateBadge from '@/components/StateBadge.vue'
import { useManuscriptStore } from '@/stores/manuscripts'

const store = useManuscriptStore()

/** 审计日志：所有人工判定留痕，按时间倒序。真实实现里还应包含登录与权限变更。 */
const rows = computed(() => {
  const out = []
  for (const m of store.items) {
    if (!m.demo) continue
    for (const e of m.entries || []) {
      for (const log of e.log || []) {
        out.push({ msId: m.id, no: e.no, ...log })
      }
    }
  }
  return out.sort((a, b) => (a.at < b.at ? 1 : -1))
})
</script>

<template>
  <div class="page">
    <div class="head">
      <div>
        <div class="ttl">操作日志</div>
        <div class="tiny">人工改判与补录全部留痕，记录处理人、时间、原判定与理由。日志只追加，不可编辑。</div>
      </div>
      <span class="tiny">{{ rows.length }} 条</span>
    </div>

    <div v-if="!rows.length" class="card empty">还没有人工操作记录</div>

    <div v-else class="card table-wrap">
      <table>
        <thead>
          <tr>
            <th style="width: 132px">时间</th>
            <th style="width: 96px">稿件 / 条目</th>
            <th style="width: 76px">处理人</th>
            <th style="width: 130px">结论</th>
            <th>理由</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(r, i) in rows" :key="i">
            <td class="mono">{{ r.at }}</td>
            <td class="mono">{{ r.msId }} #{{ r.no }}</td>
            <td>{{ r.reviewer }}</td>
            <td><StateBadge :code="r.state" /></td>
            <td class="reason">{{ r.reason }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; max-width: 900px; }

.head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; }
.ttl { font-size: 15px; font-weight: 500; margin-bottom: 3px; }

.table-wrap { padding: 0 4px; overflow: hidden; }
.mono { font-variant-numeric: tabular-nums; color: var(--text-2); font-size: 12px; white-space: nowrap; }
.reason { font-size: 12px; color: var(--text-2); line-height: 1.7; }

.empty { padding: 44px; text-align: center; color: var(--text-3); font-size: 13px; }
</style>
