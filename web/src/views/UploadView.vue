<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useManuscriptStore } from '@/stores/manuscripts'

const router = useRouter()
const store = useManuscriptStore()

const phase = ref('idle') // idle | uploading | done
const error = ref('')
const result = ref(null)
const fileName = ref('')
const fileInput = ref(null)

function pick() {
  if (phase.value === 'uploading') return
  fileInput.value?.click()
}

async function handleFiles(files) {
  const f = files?.[0]
  if (!f) return
  if (!/\.docx$/i.test(f.name)) {
    error.value = '只支持 .docx 文件；PDF 暂不支持（段落边界与著录格式难以稳定还原）'
    return
  }
  await doUpload(f)
}

async function doUpload(file) {
  phase.value = 'uploading'
  error.value = ''
  result.value = null
  fileName.value = file.name
  try {
    result.value = await store.upload(file)
    phase.value = 'done'
  } catch (e) {
    error.value = e?.message || '上传失败，请重试'
    phase.value = 'idle'
  }
}

function onDrop(ev) {
  ev.preventDefault()
  handleFiles(ev.dataTransfer?.files)
}

function onDragOver(ev) {
  ev.preventDefault()
}
</script>

<template>
  <div class="page">
    <div class="grid">
      <div
        class="card drop"
        :class="{ busy: phase === 'uploading' }"
        @click="pick"
        @drop="onDrop"
        @dragover="onDragOver"
      >
        <input
          ref="fileInput"
          type="file"
          accept=".docx"
          class="hidden"
          @change="handleFiles($event.target.files)"
        />

        <template v-if="phase === 'uploading'">
          <div class="drop-title">正在解析 {{ fileName }}…</div>
          <div class="tiny">抽取正文段落、切分参考文献、定位正文中的引用位置</div>
        </template>
        <template v-else-if="phase === 'done'">
          <div class="drop-title">解析完成</div>
          <div class="tiny">{{ fileName }} · 可重新拖入其他文件再传一份</div>
        </template>
        <template v-else>
          <div class="drop-title">拖入 Word 文档，或点击选择</div>
          <div class="tiny">仅支持 .docx；扫描件与 PDF 暂不支持</div>
        </template>
      </div>

      <div class="card side">
        <div class="side-title">接入约定</div>
        <ul class="list">
          <li>同一稿件允许多次提交，旧版本保留不删</li>
          <li>报告里标注核验所依据的版本号</li>
          <li>解析失败不向下传空值，集中进待补录清单</li>
          <li>正文里的引用标记会被摘掉，位置单独记成锚点</li>
        </ul>
      </div>
    </div>

    <div v-if="error" class="card err">
      <div class="err-title">上传未完成</div>
      <p class="err-msg">{{ error }}</p>
    </div>

    <div v-if="result" class="card result">
      <div class="res-head">
        <span class="res-title">解析结果</span>
        <span class="tiny">{{ result.manuscript.id }} · v{{ result.manuscript.currentVersion }} · 待核验</span>
      </div>

      <div class="nums">
        <div class="num">
          <div class="num-l">条目总数</div>
          <div class="num-v">{{ result.parse.total }}</div>
        </div>
        <div class="num">
          <div class="num-l">解析成功</div>
          <div class="num-v">{{ result.parse.ok }}</div>
        </div>
        <div class="num" :class="{ bad: result.parse.failed }">
          <div class="num-l">解析失败</div>
          <div class="num-v">{{ result.parse.failed }}</div>
        </div>
        <div class="num">
          <div class="num-l">正文引用位置</div>
          <div class="num-v">{{ result.parse.citations }}</div>
        </div>
      </div>

      <div v-if="result.parse.failedEntries?.length" class="failed">
        <div class="failed-title">这几条没拆出来，需要补录：</div>
        <div v-for="f in result.parse.failedEntries" :key="f.no" class="failed-row">
          <span class="mono">#{{ f.no }}</span>
          <span class="failed-reason">{{ f.reason }}</span>
        </div>
      </div>

      <div v-for="(w, i) in result.parse.warnings" :key="i" class="warn-line">{{ w }}</div>

      <p class="hint">
        条目已经入库，但还没有跑核验——现在它们的状态是「待核验」，不是「核验通过」。
        下一步要么先补录失败的条目，要么发起核验。
      </p>

      <div class="actions">
        <button
          v-if="result.parse.failed"
          class="primary"
          @click="router.push({ name: 'unparsed' })"
        >先补录 {{ result.parse.failed }} 条</button>
        <button :class="{ primary: !result.parse.failed }" @click="router.push({ name: 'manuscript', params: { id: result.manuscript.id } })">
          查看稿件
        </button>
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
  padding: 16px;
}
.drop:hover { background: var(--bg-sunken); }
.drop.busy { cursor: progress; }
.drop-title { font-size: 14px; }
.hidden { display: none; }

.side { padding: 14px 16px; }
.side-title { font-size: 13px; font-weight: 500; margin-bottom: 8px; }
.list { margin: 0; padding-left: 18px; font-size: 12px; line-height: 1.9; color: var(--text-2); }

.err {
  margin-top: 12px;
  padding: 12px 16px;
  border-color: var(--state-notfound-line);
  background: var(--state-notfound-bg);
}
.err-title { font-size: 13px; font-weight: 500; color: var(--state-notfound-fg); margin-bottom: 4px; }
.err-msg { font-size: 12px; line-height: 1.8; color: var(--state-notfound-fg); }

.result { margin-top: 12px; padding: 16px 18px; }
.res-head { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 14px; }
.res-title { font-size: 14px; font-weight: 500; }

.nums { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
.num { background: var(--bg-sunken); border-radius: var(--radius-sm); padding: 10px 12px; }
.num-l { font-size: 11px; color: var(--text-2); }
.num-v { font-size: 20px; font-weight: 500; font-variant-numeric: tabular-nums; margin-top: 2px; }
.num.bad .num-v { color: var(--state-notfound-fg); }

.failed { margin-top: 14px; border-top: 1px solid var(--line-1); padding-top: 10px; }
.failed-title { font-size: 12px; color: var(--text-2); margin-bottom: 6px; }
.failed-row { display: flex; gap: 8px; font-size: 12px; line-height: 1.8; }
.mono { font-variant-numeric: tabular-nums; color: var(--text-3); }
.failed-reason { color: var(--text-2); }

.warn-line {
  margin-top: 10px;
  font-size: 11.5px;
  line-height: 1.7;
  color: var(--state-unsupported-fg);
}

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
