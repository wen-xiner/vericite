<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from '@/services'

/**
 * 审计日志。读后端 audit_logs（只追加、不提供修改入口），
 * 覆盖登录、上传、判定、补录、签发、提问整条链路。
 */
const rows = ref([])
const loading = ref(false)
const error = ref('')
const action = ref('')

const FILTERS = [
  { key: '', label: '全部' },
  { key: 'decide', label: '人工判定' },
  { key: 'upload', label: '上传' },
  { key: 'issue', label: '签发' },
  { key: 'ask', label: '提问' },
]

async function load() {
  loading.value = true
  error.value = ''
  try {
    const res = await api.audit({ action: action.value })
    rows.value = res?.logs || []
  } catch (e) {
    error.value = e?.message || '日志加载失败'
  } finally {
    loading.value = false
  }
}

function pick(key) {
  action.value = key
  load()
}

const count = computed(() => rows.value.length)

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="head">
      <div>
        <div class="ttl">操作日志</div>
        <div class="tiny">
          登录、上传、判定、补录、签发、提问全部留痕。日志只追加，不可编辑、不可删除。
        </div>
      </div>
      <span class="tiny">{{ count }} 条</span>
    </div>

    <div class="tabs">
      <button
        v-for="f in FILTERS"
        :key="f.key"
        class="tab"
        :class="{ on: action === f.key }"
        @click="pick(f.key)"
      >{{ f.label }}</button>
      <button class="tab ghost" :disabled="loading" @click="load">刷新</button>
    </div>

    <div v-if="error" class="card err">{{ error }}</div>
    <div v-else-if="loading" class="card empty">正在读取日志…</div>
    <div v-else-if="!rows.length" class="card empty">还没有操作记录</div>

    <div v-else class="card table-wrap">
      <table>
        <thead>
          <tr>
            <th style="width: 132px">时间</th>
            <th style="width: 84px">动作</th>
            <th style="width: 96px">操作人</th>
            <th style="width: 118px">对象</th>
            <th>详情</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in rows" :key="r.id">
            <td class="mono">{{ r.at }}</td>
            <td>
              <span class="act" :class="r.action">{{ r.actionLabel }}</span>
            </td>
            <td>{{ r.user }}</td>
            <td class="mono">{{ r.targetId }}</td>
            <td class="detail">{{ r.detail }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; max-width: 960px; }

.head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; }
.ttl { font-size: 15px; font-weight: 500; margin-bottom: 3px; }

.tabs { display: flex; gap: 4px; flex-wrap: wrap; }
.tab {
  font-size: 12.5px;
  padding: 4px 11px;
  border-radius: 999px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-2);
  cursor: pointer;
}
.tab:hover { background: var(--bg-sunken); }
.tab.on { background: var(--bg-surface); border-color: var(--line-1); color: var(--text-1); font-weight: 500; }
.tab.ghost { margin-left: auto; border-color: var(--line-1); }

.table-wrap { padding: 0 4px; overflow: hidden; }
.mono { font-variant-numeric: tabular-nums; color: var(--text-2); font-size: 12px; white-space: nowrap; }
.detail { font-size: 12px; color: var(--text-2); line-height: 1.7; }

.act { font-size: 11px; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--line-1); color: var(--text-2); white-space: nowrap; }
.act.decide { border-color: var(--state-unsupported-line); background: var(--state-unsupported-bg); color: var(--state-unsupported-fg); }
.act.issue { border-color: var(--state-verified-line); background: var(--state-verified-bg); color: var(--state-verified-fg); }
.act.ask { border-color: var(--accent); background: var(--accent-bg); color: var(--accent); }

.err { padding: 14px; font-size: 12.5px; color: var(--state-notfound-fg); background: var(--state-notfound-bg); border: 1px solid var(--state-notfound-line); }
.empty { padding: 44px; text-align: center; color: var(--text-3); font-size: 13px; }
</style>
