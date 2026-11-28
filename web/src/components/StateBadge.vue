<script setup>
import { computed } from 'vue'
import { getState, isPending, stateStyle } from '@/domain/states'

const props = defineProps({
  code: { type: String, default: null },
  /** sm 用于条目列表与角标提示，md 用于报告与表头 */
  size: { type: String, default: 'sm' },
  /** 是否显示字形。颜色之外必须还有一个形状信号，色弱与黑白打印才分得清 */
  glyph: { type: Boolean, default: true },
})

const state = computed(() => getState(props.code))
const style = computed(() => stateStyle(props.code))
const pending = computed(() => isPending(props.code))
</script>

<template>
  <span
    class="badge"
    :class="[size, { pending }]"
    :style="style"
    :title="state.description"
  >
    <span v-if="glyph" class="glyph">{{ state.glyph }}</span>
    <span>{{ state.label }}</span>
  </span>
</template>

<style scoped>
.badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid;
  border-radius: 999px;
  white-space: nowrap;
  line-height: 1.2;
}
.badge.sm { font-size: 11px; padding: 2px 8px; }
.badge.md { font-size: 12px; padding: 3px 10px; }
/* 待人工确认：虚线 + 留白，不参与五态的实心配色 */
.badge.pending { border-style: dashed; background: #fff; }
.glyph { font-size: 10px; opacity: 0.85; }
</style>
