<script setup>
import { STATE_LIST, stateStyle } from '@/domain/states'

/**
 * 五态计数条。它同时是筛选器——不要再单独做一个筛选面板，
 * 数字本身就说明每一类有多少条。
 */
const props = defineProps({
  counts: { type: Object, required: true },
  modelValue: { type: String, default: '' },
  /** 是否把「待人工确认」也列出来 */
  showPending: { type: Boolean, default: true },
  clickable: { type: Boolean, default: true },
})

const emit = defineEmits(['update:modelValue'])

const total = Object.values(props.counts).reduce((a, b) => a + b, 0)

function pick(code) {
  if (!props.clickable) return
  emit('update:modelValue', props.modelValue === code ? '' : code)
}
</script>

<template>
  <div class="bar">
    <button
      class="chip all"
      :class="{ on: modelValue === '' }"
      :disabled="!clickable"
      @click="pick('')"
    >
      全部 <span class="n">{{ total }}</span>
    </button>

    <!-- 还没跑核验的单独列，别混进「待确认」：一个还没判，一个判不动 -->
    <button
      v-if="counts.unverified"
      class="chip pending"
      :class="{ on: modelValue === 'unverified' }"
      :disabled="!clickable"
      title="条目已解析入库，尚未执行机器核验"
      @click="pick('unverified')"
    >
      <span class="g">○</span>待核验 <span class="n">{{ counts.unverified }}</span>
    </button>

    <button
      v-for="s in STATE_LIST"
      :key="s.code"
      class="chip"
      :class="{ on: modelValue === s.code, dim: !counts[s.code] }"
      :style="stateStyle(s.code)"
      :disabled="!clickable"
      :title="s.description"
      @click="pick(s.code)"
    >
      <span class="g">{{ s.glyph }}</span>{{ s.label }}
      <span class="n">{{ counts[s.code] || 0 }}</span>
    </button>

    <button
      v-if="showPending"
      class="chip pending"
      :class="{ on: modelValue === 'pending', dim: !counts.pending }"
      :disabled="!clickable"
      @click="pick('pending')"
    >
      <span class="g">·</span>待确认 <span class="n">{{ counts.pending || 0 }}</span>
    </button>
  </div>
</template>

<style scoped>
.bar { display: flex; flex-wrap: wrap; gap: 6px; }

.chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  padding: 3px 9px;
  border-radius: 999px;
  border: 1px solid;
  background: #fff;
  color: var(--text-2);
  cursor: pointer;
}
.chip .g { font-size: 10px; opacity: 0.8; }
.chip .n { font-variant-numeric: tabular-nums; opacity: 0.75; }
.chip.dim { opacity: 0.45; }
.chip.on { box-shadow: inset 0 0 0 1.5px currentColor; font-weight: 500; opacity: 1; }
.chip.all { border-color: var(--line-2); }
.chip.all.on { color: var(--text-1); }
.chip.pending { border-style: dashed; border-color: var(--state-pending-line); }
</style>
