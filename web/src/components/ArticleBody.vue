<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { getState, stateStyle } from '@/domain/states'

/**
 * 正文渲染 + 引用角标。
 * 角标就地染色 = 五态，点击后通知右侧条目列表；外部选中条目时反向滚动定位。
 *
 * 注意：这里按 [[n]] 标记切分只是骨架的临时做法。正式实现由解析阶段直接
 * 给出结构化 range（段落序号 + 段内起止），否则换版本后定位会整体漂移。
 */
const props = defineProps({
  paragraphs: { type: Array, default: () => [] },
  entries: { type: Array, default: () => [] },
  selectedNo: { type: Number, default: null },
})
const emit = defineEmits(['select'])

const byNo = computed(() => new Map(props.entries.map((e) => [e.no, e])))
const citeEls = ref({})
const flashing = ref(null)

function setRef(no, el) {
  if (el) citeEls.value[no] = el
}

function segments(text) {
  const out = []
  const re = /\[\[(\d+)\]\]/g
  let last = 0
  let m
  while ((m = re.exec(text))) {
    if (m.index > last) out.push({ type: 'text', value: text.slice(last, m.index) })
    out.push({ type: 'cite', no: Number(m[1]) })
    last = m.index + m[0].length
  }
  if (last < text.length) out.push({ type: 'text', value: text.slice(last) })
  return out
}

function entryOf(no) {
  return byNo.value.get(no) || null
}

function citeStyle(no) {
  const e = entryOf(no)
  if (!e || !e.state) {
    return { color: 'var(--state-pending-fg)', borderColor: 'var(--state-pending-line)', borderStyle: 'dashed', background: '#fff' }
  }
  return { ...stateStyle(e.state), borderStyle: 'solid' }
}

function citeTitle(no) {
  const e = entryOf(no)
  if (!e) return `条目 ${no}`
  return `[${no}] ${getState(e.state).label} · ${e.title || e.raw}`
}

async function scrollToCitation(no) {
  if (!no) return
  await nextTick()
  const el = citeEls.value[no]
  if (!el) return
  el.scrollIntoView({ block: 'center', behavior: 'smooth' })
  flashing.value = no
  window.setTimeout(() => {
    if (flashing.value === no) flashing.value = null
  }, 1200)
}

watch(() => props.selectedNo, (no) => scrollToCitation(no))

defineExpose({ scrollToCitation })
</script>

<template>
  <div class="doc">
    <section v-for="p in paragraphs" :key="p.id" class="sec">
      <h3 class="h">{{ p.heading }}</h3>
      <p class="para">
        <template v-for="(seg, i) in segments(p.text)" :key="i">
          <span v-if="seg.type === 'text'">{{ seg.value }}</span>
          <button
            v-else
            :ref="(el) => setRef(seg.no, el)"
            class="cite"
            :class="{ on: selectedNo === seg.no, flash: flashing === seg.no }"
            :style="citeStyle(seg.no)"
            :title="citeTitle(seg.no)"
            @click.stop="emit('select', seg.no)"
          >{{ seg.no }}</button>
        </template>
      </p>
    </section>
  </div>
</template>

<style scoped>
.doc { padding: 4px 2px; }

.sec + .sec { margin-top: 22px; }

.h {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-1);
  margin-bottom: 8px;
  padding-left: 8px;
  border-left: 2px solid var(--line-2);
}

.para {
  font-family: var(--font-serif);
  font-size: 14.5px;
  line-height: 2;
  color: #2a2a28;
  text-indent: 2em;
  margin: 0;
}

.cite {
  display: inline-block;
  min-width: 18px;
  height: 17px;
  padding: 0 4px;
  margin: 0 1px;
  font-family: var(--font-sans);
  font-size: 10.5px;
  line-height: 15px;
  text-align: center;
  text-indent: 0;
  border: 1px solid;
  border-radius: 4px;
  background: #fff;
  cursor: pointer;
  vertical-align: 1px;
}
.cite:hover { filter: brightness(0.97); }
.cite.on { box-shadow: 0 0 0 2px rgba(24, 95, 165, 0.25); }
.cite.flash { animation: pulse 1.2s ease-out; }

@keyframes pulse {
  0% { box-shadow: 0 0 0 0 rgba(24, 95, 165, 0.45); }
  100% { box-shadow: 0 0 0 8px rgba(24, 95, 165, 0); }
}
</style>
