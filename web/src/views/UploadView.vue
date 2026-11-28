<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useManuscriptStore } from '@/stores/manuscripts'

const router = useRouter()
const store = useManuscriptStore()

const phase = ref('idle') // idle | parsing | done
const result = ref(null)

/** 解析结果直接取演示稿件的真实条目，避免页面上的数字跟后面的列表对不上 */
const stats = computed(() => {
  const ms = store.byId('A-0142')
  const all = ms?.entries || []
  const ok = all.filter((e) => e.parseStatus === 'ok').length
  const citations = (ms?.paragraphs || []).reduce(
    (n, p) => n + (p.text.match(/\[\[\d+\]\]/g) || []).length,
    0
  )
  return { total: all.length, ok, failed: all.length - ok, citations, paragraphs: ms?.paragraphs?.length || 0 }
})

function simulatePick() {
  phase.value = 'parsing'
  window.setTimeout(() => {
    result.value = { ...stats.value }
    phase.value = 'done'
  }, 900)
}
</script>

<template>
  <div class="page">
    <div class="grid">
      <div class="card drop" :class="{ busy: phase === 'parsing' }" @click="simulatePick">
        <template v-if="phase === 'idle'">
          <div class="drop-title">拖入 PDF 或 Word 文件，或点击选择</div>
          <div class="tiny">支持可提取文本的 PDF 与 Word；扫描件不做光学识别</div>
        </template>
        <template v-else-if="phase === 'parsing'">
          <div class="drop-title">正在抽取正文与参考文献段落…</div>
          <div class="tiny">切分正文、定位参考文献段落、拆条目字段</div>
        </template>
        <template v-else>
          <div class="drop-title">解析完成</div>
          <div class="tiny">可以重新拖入文件覆盖</div>
        </template>
      </div>

      <div class="card side">
        <div class="side-title">接入约定</div>
        <ul class="list">
          <li>同一稿件允许多次提交，旧版本保留不删</li>
          <li>报告里标注核验所依据的版本号</li>
          <li>扫描件提示改用文本粘贴，不静默返回空结果</li>
          <li>解析失败不向下传空值，集中进待补录清单</li>
        </ul>
      </div>
    </div>

    <div v-if="result" class="card result">
      <div class="res-head">
        <span class="res-title">解析结果</span>
        <span class="tiny">稿件 A-0142 · v2</span>
      </div>

      <div class="nums">
        <div class="num">
          <div class="num-l">条目总数</div>
          <div class="num-v">{{ result.total }}</div>
        </div>
        <div class="num">
          <div class="num-l">解析成功</div>
          <div class="num-v">{{ result.ok }}</div>
        </div>
        <div class="num bad">
          <div class="num-l">解析失败</div>
          <div class="num-v">{{ result.failed }}</div>
        </div>
        <div class="num">
          <div class="num-l">正文引用位置</div>
          <div class="num-v">{{ result.citations }}</div>
        </div>
      </div>

      <p class="hint">
        有 {{ result.failed }} 条没能拆出完整字段。系统不会把这几条当成「核验通过」，
        也不会让报告看起来完整——先补齐再核验。
      </p>

      <div class="actions">
        <button class="primary" @click="router.push({ name: 'unparsed' })">
          先补录 {{ result.failed }} 条
        </button>
        <button @click="router.push({ name: 'task', params: { id: 'A-0142' } })">直接开始核验</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page { max-width: 940px; }

.grid { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); gap: 12px; }

.drop {
  min-height: 168px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border-style: dashed;
  border-color: var(--line-2);
  cursor: pointer;
  text-align: center;
}
.drop:hover { background: var(--bg-sunken); }
.drop.busy { cursor: progress; }
.drop-title { font-size: 14px; }

.side { padding: 14px 16px; }
.side-title { font-size: 13px; font-weight: 500; margin-bottom: 8px; }
.list { margin: 0; padding-left: 18px; font-size: 12px; line-height: 1.9; color: var(--text-2); }

.result { margin-top: 12px; padding: 16px 18px; }
.res-head { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 14px; }
.res-title { font-size: 14px; font-weight: 500; }

.nums { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
.num { background: var(--bg-sunken); border-radius: var(--radius-sm); padding: 10px 12px; }
.num-l { font-size: 11px; color: var(--text-2); }
.num-v { font-size: 20px; font-weight: 500; font-variant-numeric: tabular-nums; margin-top: 2px; }
.num.bad .num-v { color: var(--state-notfound-fg); }

.hint {
  margin: 14px 0;
  font-size: 12px;
  line-height: 1.8;
  color: var(--text-2);
  background: var(--state-unsupported-bg);
  border: 1px solid var(--state-unsupported-line);
  border-radius: var(--radius-sm);
  padding: 8px 12px;
}

.actions { display: flex; gap: 8px; }
</style>
