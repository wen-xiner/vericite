<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { MANUSCRIPT_STATUS } from '@/constants/navigation'
import { useSessionStore } from '@/stores/session'
import { useManuscriptStore } from '@/stores/manuscripts'
import { STATE_LIST, stateStyle } from '@/domain/states'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const store = useManuscriptStore()

const tab = ref(typeof route.query.status === 'string' ? route.query.status : '')

const TABS = [
  { key: '', label: '全部' },
  { key: 'verifying', label: '核验中' },
  { key: 'reviewing', label: '复核中' },
  { key: 'reviewed', label: '待签发' },
  { key: 'issued', label: '已签发' },
]

const rows = computed(() => {
  // 这是「稿件」列表，问答（kind='qa'）不属于这里——它只在读者线的提问页出现。
  // 管理员能拿到全量数据（统计页要用），所以这一层必须自己挡。
  let list = store.items.filter((m) => m.kind !== 'qa')
  // 作者只能看到自己的稿件。接口层已按 owner_id 过滤，这里再兜一层。
  if (session.role === 'author') list = list.filter((m) => m.ownerId === session.userId)
  if (tab.value) list = list.filter((m) => m.status === tab.value)
  return list
})

function summaryOf(ms) {
  if (!ms.demo) return null
  return store.summary(ms)
}

function open(ms) {
  router.push({ name: 'manuscript', params: { id: ms.id } })
}
</script>

<template>
  <div>
    <div class="tabs">
      <button
        v-for="t in TABS"
        :key="t.key"
        class="tab"
        :class="{ on: tab === t.key }"
        @click="tab = t.key"
      >{{ t.label }}</button>
    </div>

    <div class="card table-wrap">
      <table>
        <thead>
          <tr>
            <th style="width: 84px">稿件号</th>
            <th>题目</th>
            <th style="width: 76px">状态</th>
            <th style="width: 56px">条目</th>
            <th style="width: 190px">结论分布</th>
            <th style="width: 120px">依据版本</th>
            <th style="width: 110px">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="ms in rows" :key="ms.id">
            <td class="mono">{{ ms.id }}</td>
            <td>
              <div class="title">{{ ms.title }}</div>
              <div class="tiny">{{ ms.authors.join('、') }}</div>
            </td>
            <td>
              <span class="status" :class="ms.status">{{ MANUSCRIPT_STATUS[ms.status]?.label || ms.status }}</span>
            </td>
            <td class="mono">{{ ms.versions?.at(-1)?.entryCount ?? '—' }}</td>
            <td>
              <template v-if="summaryOf(ms)">
                <div class="dist">
                  <span
                    v-for="s in STATE_LIST"
                    :key="s.code"
                    :style="{ ...stateStyle(s.code), flexGrow: summaryOf(ms).counts[s.code] || 0 }"
                    :title="`${s.label} ${summaryOf(ms).counts[s.code] || 0}`"
                  />
                  <span
                    v-if="summaryOf(ms).counts.pending"
                    class="seg-pending"
                    :style="{ flexGrow: summaryOf(ms).counts.pending }"
                    :title="`待确认 ${summaryOf(ms).counts.pending}`"
                  />
                </div>
                <div class="tiny dist-note">
                  需人工复核 {{ Math.round(summaryOf(ms).humanRate * 100) }}%
                </div>
              </template>
              <span v-else class="tiny">未接入</span>
            </td>
            <td class="tiny">{{ ms.ruleVersion }} · v{{ ms.currentVersion }}</td>
            <td>
              <button class="ghost" @click="open(ms)">详情</button>
              <button
                v-if="ms.status === 'reviewed' || ms.status === 'issued'"
                class="ghost"
                @click="router.push({ name: 'report', params: { id: ms.id } })"
              >报告</button>
            </td>
          </tr>
          <tr v-if="!rows.length">
            <td colspan="7" class="tiny" style="padding: 28px; text-align: center;">没有符合条件的稿件</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.tabs { display: flex; gap: 4px; margin-bottom: 12px; }
.tab {
  font-size: 13px;
  padding: 5px 12px;
  border-radius: 999px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-2);
}
.tab:hover { background: var(--bg-sunken); }
.tab.on { background: var(--bg-surface); border-color: var(--line-1); color: var(--text-1); font-weight: 500; }

.table-wrap { overflow: hidden; padding: 0 4px; }
.mono { font-variant-numeric: tabular-nums; color: var(--text-2); }
.title { font-size: 13px; }

.status { font-size: 11px; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--line-1); color: var(--text-2); white-space: nowrap; }
.status.reviewing { border-color: var(--state-unsupported-line); background: var(--state-unsupported-bg); color: var(--state-unsupported-fg); }
.status.issued { border-color: var(--state-verified-line); background: var(--state-verified-bg); color: var(--state-verified-fg); }

.dist { display: flex; height: 6px; border-radius: 3px; overflow: hidden; background: var(--bg-sunken); gap: 1px; }
.dist > span { display: block; min-width: 0; }
.seg-pending {
  background: repeating-linear-gradient(45deg, #fff, #fff 2px, #d9d7cf 2px, #d9d7cf 3px);
}
.dist-note { margin-top: 4px; }
</style>
