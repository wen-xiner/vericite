<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { getState, stateStyle } from '@/domain/states'

/**
 * 正文渲染 + 引用角标。
 *
 * 角标位置来自 manuscript.citations，不再依赖正文里的任何标记文本：
 *   { entryNo, paragraphSeq, charStart, charEnd }，偏移相对整段，
 *   零宽（charStart === charEnd）表示"此处插入角标"。
 *
 * 同一篇文献可以在正文多处被引，所以角标的 key 用「段落序号:偏移」而不是 entryNo，
 * 否则两处角标会互相覆盖，跳转也会跳错地方。
 */
const props = defineProps({
  paragraphs: { type: Array, default: () => [] },
  entries: { type: Array, default: () => [] },
  citations: { type: Array, default: () => [] },
  selectedNo: { type: Number, default: null },
})
const emit = defineEmits(['select'])

const byNo = computed(() => new Map(props.entries.map((e) => [e.no, e])))

const citesBySeq = computed(() => {
  const map = new Map()
  for (const c of props.citations) {
    const seq = c.paragraphSeq
    if (!map.has(seq)) map.set(seq, [])
    map.get(seq).push(c)
  }
  for (const list of map.values()) list.sort((a, b) => a.charStart - b.charStart)
  return map
})

const citeEls = ref({})
const flashing = ref(null)

function setRef(key, el) {
  if (el) citeEls.value[key] = el
}

function seqOf(p) {
  return p.seq ?? p.id
}

function segments(p) {
  const text = p.text || ''
  const list = citesBySeq.value.get(seqOf(p)) || []
  if (!list.length) return [{ type: 'text', value: text }]

  const out = []
  let cursor = 0
  for (const c of list) {
    const at = Math.max(0, Math.min(c.charStart, text.length))
    if (at > cursor) out.push({ type: 'text', value: text.slice(cursor, at) })
    out.push({ type: 'cite', no: c.entryNo, key: `${seqOf(p)}:${c.charStart}` })
    cursor = Math.max(at, Math.min(c.charEnd ?? at, text.length))
  }
  if (cursor < text.length) out.push({ type: 'text', value: text.slice(cursor) })
  return out
}

function entryOf(no) {
  return byNo.value.get(no) || null
}

function citeStyle(no) {
  const e = entryOf(no)
  if (!e || !e.state) {
    return {
      color: 'var(--state-pending-fg)',
      borderColor: 'var(--state-pending-line)',
      borderStyle: 'dashed',
      background: '#fff',
    }
  }
  return { ...stateStyle(e.state), borderStyle: 'solid' }
}

function citeTitle(no) {
  const e = entryOf(no)
  if (!e) return `条目 ${no}`
  return `[${no}] ${getState(e.state).label} · ${e.title || e.raw}`
}

function findCitation(no) {
  for (const [seq, list] of citesBySeq.value) {
    const hit = list.find((c) => c.entryNo === no)
    if (hit) return { ...hit, seq }
  }
  return null
}

async function scrollToCitation(no) {
  if (!no) return
  await nextTick()
  const hit = findCitation(no)
  if (!hit) return
  const key = `${hit.seq}:${hit.charStart}`
  const el = citeEls.value[key]
  if (!el) return
  el.scrollIntoView({ block: 'center', behavior: 'smooth' })
  flashing.value = key
  window.setTimeout(() => {
    if (flashing.value === key) flashing.value = null
  }, 1200)
}

watch(() => props.selectedNo, (no) => scrollToCitation(no))

defineExpose({ scrollToCitation })
</script>

<template>
  <div class="doc">
    <section v-for="p in paragraphs" :key="seqOf(p)" class="sec">
      <h3 v-if="p.heading" class="h">{{ p.heading }}</h3>
      <p v-if="p.text" class="para">
        <template v-for="(seg, i) in segments(p)" :key="seg.key || i">
          <span v-if="seg.type === 'text'">{{ seg.value }}</span>
          <button
            v-else
            :ref="(el) => setRef(seg.key, el)"
            class="cite"
            :class="{ on: selectedNo === seg.no, flash: flashing === seg.key }"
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
