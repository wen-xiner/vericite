<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import StateBadge from './StateBadge.vue'

const props = defineProps({
  entries: { type: Array, default: () => [] },
  selectedNo: { type: Number, default: null },
  /** 五态筛选，'' = 全部 */
  filter: { type: String, default: '' },
})
const emit = defineEmits(['select'])

const rowEls = ref({})

const list = computed(() => {
  const arr = props.entries
  if (!props.filter) return arr
  if (props.filter === 'pending') return arr.filter((e) => !e.state)
  return arr.filter((e) => e.state === props.filter)
})

/** 有问题的排前面，同一类里按正文顺序 */
const ORDER = {
  not_found: 0,
  misattributed: 1,
  unsupported: 2,
  pending: 3,
  unverifiable: 4,
  verified: 5,
  unverified: 6,
}
const sorted = computed(() =>
  [...list.value].sort((a, b) => {
    const ka = ORDER[a.state || 'pending'] ?? 9
    const kb = ORDER[b.state || 'pending'] ?? 9
    return ka - kb || a.no - b.no
  })
)

function setRef(no, el) {
  if (el) rowEls.value[no] = el
}

function originLabel(e) {
  if (e.origin === 'human') return '人工'
  if (e.origin === 'machine') return '机器'
  return '待判'
}

/** 作者列表可能有七八个人，全列出来会把条目行撑成三行，只留前两个 */
function shortAuthors(a) {
  const raw = (a || '').trim()
  if (!raw) return '作者未解析'
  const parts = raw.split(/[,，;；]/).map((s) => s.trim()).filter(Boolean)
  if (parts.length <= 2) return raw
  return `${parts[0]}, ${parts[1]} 等`
}

async function scrollTo(no) {
  await nextTick()
  rowEls.value[no]?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}

watch(() => props.selectedNo, (no) => {
  if (no) scrollTo(no)
})
</script>

<template>
  <div class="wrap">
    <div class="head">
      <span>条目 {{ sorted.length }}<template v-if="filter"> / {{ entries.length }}</template></span>
      <span class="tiny">按问题优先级排序</span>
    </div>

    <div class="rows">
      <button
        v-for="e in sorted"
        :key="e.no"
        :ref="(el) => setRef(e.no, el)"
        class="row"
        :class="{ on: selectedNo === e.no }"
        @click="emit('select', e.no)"
      >
        <span class="no">#{{ e.no }}</span>
        <span class="mid">
          <span class="ttl" :title="e.title || e.raw">{{ e.title || e.raw }}</span>
          <span class="meta">
            {{ shortAuthors(e.authors) }} · {{ e.year || '年份缺' }}
            <span class="dot">·</span>
            <span :class="e.origin === 'human' ? 'by-human' : 'by-machine'">{{ originLabel(e) }}</span>
            <span v-if="e.changed" class="changed" title="与机器初判不一致，已计入改判统计">改判</span>
          </span>
        </span>
        <StateBadge :code="e.state" />
      </button>

      <div v-if="!sorted.length" class="empty">该状态下没有条目</div>
    </div>
  </div>
</template>

<style scoped>
.wrap { display: flex; flex-direction: column; min-height: 0; height: 100%; }

.head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  font-size: 12px;
  color: var(--text-2);
  padding: 0 4px 8px;
  flex: none;
}

.rows { flex: 1; min-height: 0; overflow: auto; padding-right: 2px; }

.row {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  width: 100%;
  text-align: left;
  padding: 8px;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: transparent;
  cursor: pointer;
}
.row + .row { margin-top: 2px; }
.row:hover { background: var(--bg-sunken); }
.row.on {
  background: var(--bg-sunken);
  border-color: var(--line-2);
}

.no {
  font-size: 11px;
  color: var(--text-3);
  font-variant-numeric: tabular-nums;
  padding-top: 1px;
  flex: none;
  width: 26px;
}

.mid { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }

.ttl {
  font-size: 12.5px;
  line-height: 1.45;
  color: var(--text-1);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.meta {
  font-size: 11px;
  color: var(--text-3);
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
}
.dot { opacity: 0.5; }
.by-human { color: var(--accent); }
.by-machine { color: var(--text-3); }
.changed {
  font-size: 10px;
  padding: 0 4px;
  border-radius: 3px;
  background: var(--accent-bg);
  color: var(--accent);
}

.empty { font-size: 12px; color: var(--text-3); padding: 20px 8px; }
</style>
