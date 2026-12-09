<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
const router = useRouter()
const route = useRoute()

const username = ref('')
const password = ref('')
const busy = ref(false)
const error = ref('')
const showDemo = ref(false)

/** 演示账号：答辩时不用记，点一下就填上 */
const DEMO = [
  { role: '作者', username: 'example_author' },
  { role: '读者', username: 'example_reader' },
  { role: '核查员', username: 'example_reviewer' },
  { role: '终审编辑', username: 'example_editor' },
  { role: '管理员', username: 'example_admin' },
]

async function submit() {
  if (busy.value) return
  if (!username.value.trim() || !password.value) {
    error.value = '请输入账号和密码'
    return
  }
  error.value = ''
  busy.value = true
  try {
    await session.login({ username: username.value.trim(), password: password.value })
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
    router.replace(redirect || session.home)
  } catch (e) {
    error.value = e?.message || '登录失败，请重试'
  } finally {
    busy.value = false
  }
}

function fill(u) {
  username.value = u.username
  password.value = 'demo1234'
  showDemo.value = false
  error.value = ''
}
</script>

<template>
  <div class="page">
    <aside class="brand-side auth-brand">
      <div class="brand-top auth-rise">
        <div class="logo">VeriCite</div>
        <div class="tagline">论文引用核验与报告生成系统</div>
      </div>

      <ul class="points">
        <li class="auth-rise auth-d1">
          <span class="p-t">三层核验</span>
          <span class="p-d">存在性 → 支持度 → 溯源，逐条判断引用是否成立</span>
        </li>
        <li class="auth-rise auth-d2">
          <span class="p-t">两条线共用一套装置</span>
          <span class="p-d">投稿稿件与研读问答，走同一套检测与五态结论</span>
        </li>
        <li class="auth-rise auth-d3">
          <span class="p-t">结论可追溯</span>
          <span class="p-d">每条判定都留证据快照，报告可签发、可重放</span>
        </li>
      </ul>

      <div class="stats auth-rise auth-d3">
        <div class="st">
          <span class="st-n">143</span>
          <span class="st-l">篇语料</span>
        </div>
        <div class="st">
          <span class="st-n">3</span>
          <span class="st-l">层核验</span>
        </div>
        <div class="st">
          <span class="st-n">5</span>
          <span class="st-l">种结论</span>
        </div>
      </div>

      <div class="brand-foot auth-rise auth-d4">本科毕业设计 · 2026</div>
    </aside>

    <main class="form-side">
      <div class="panel auth-rise auth-d2">
        <h1 class="h">登录</h1>
        <p class="sub">用账号进入系统</p>

        <form class="form" @submit.prevent="submit">
          <label class="field">
            <span class="label">账号</span>
            <input
              v-model="username"
              class="auth-input"
              type="text"
              autocomplete="username"
              placeholder="例如 example_author"
              :disabled="busy"
            />
          </label>

          <label class="field">
            <span class="label">密码</span>
            <input
              v-model="password"
              class="auth-input"
              type="password"
              autocomplete="current-password"
              placeholder="至少 6 位"
              :disabled="busy"
            />
          </label>

          <div v-if="error" :key="error" class="err auth-shake">{{ error }}</div>

          <button class="primary submit auth-submit" type="submit" :disabled="busy">
            {{ busy ? '登录中…' : '登录' }}
          </button>
        </form>

        <div class="foot">
          <span class="tiny">还没有账号？</span>
          <router-link class="link" :to="{ name: 'register' }">注册</router-link>
        </div>

        <div class="demo">
          <button class="demo-toggle" type="button" @click="showDemo = !showDemo">
            {{ showDemo ? '收起演示账号' : '查看演示账号' }}
          </button>
          <Transition name="auth-drop">
            <div v-if="showDemo" class="demo-list">
              <button
                v-for="d in DEMO"
                :key="d.username"
                class="demo-item"
                type="button"
                @click="fill(d)"
              >
                <span class="d-role">{{ d.role }}</span>
                <span class="d-user">{{ d.username }}</span>
                <span class="d-pass">demo1234</span>
              </button>
              <p class="tiny demo-note">点击任意一行自动填入，密码统一为 demo1234</p>
            </div>
          </Transition>
        </div>
      </div>
    </main>
  </div>
</template>

<style scoped>
.page {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 460px;
  min-height: 100vh;
  background: var(--bg-surface);
}

/* —— 左：品牌区 —— */
.brand-side {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 56px 52px;
  background: var(--bg-sunken);
  border-right: 1px solid var(--line-1);
}

.logo { font-size: 26px; font-weight: 500; letter-spacing: 0.5px; }
.tagline { font-size: 13px; color: var(--text-2); margin-top: 8px; }

.points {
  list-style: none;
  margin: 64px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 22px;
  max-width: 380px;
}
.points li {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding-left: 14px;
  border-left: 2px solid var(--line-2);
}
.p-t { font-size: 13.5px; font-weight: 500; color: var(--text-1); }
.p-d { font-size: 12px; line-height: 1.7; color: var(--text-2); }

/* 关键数字：给左栏一点分量，也顺便把中间的空填掉 */
.stats {
  display: flex;
  gap: 40px;
  margin-top: 44px;
  padding-top: 22px;
  border-top: 1px solid var(--line-1);
  max-width: 380px;
}
.st { display: flex; flex-direction: column; gap: 2px; }
.st-n {
  font-size: 24px;
  font-weight: 500;
  line-height: 1.1;
  color: var(--accent);
  font-variant-numeric: tabular-nums;
}
.st-l { font-size: 11.5px; color: var(--text-3); }

/* 脚注贴底：内容块整体居中后，它不该跟着一起居中 */
.brand-foot {
  position: absolute;
  left: 52px;
  bottom: 40px;
  font-size: 11.5px;
  color: var(--text-3);
  letter-spacing: 0.5px;
}

/* —— 右：表单区 —— */
.form-side {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 40px 44px;
}

.panel { width: 100%; max-width: 320px; }
.h { font-size: 20px; font-weight: 500; margin: 0 0 6px; }
.sub { font-size: 12.5px; color: var(--text-2); margin: 0 0 26px; }

.form { display: flex; flex-direction: column; gap: 14px; }
.field { display: flex; flex-direction: column; gap: 6px; }
.label { font-size: 12px; color: var(--text-2); }

input {
  width: 100%;
  padding: 9px 11px;
  font-size: 13.5px;
  font-family: inherit;
  color: var(--text-1);
  background: var(--bg-surface);
  border: 1px solid var(--line-2);
  border-radius: var(--radius-sm);
  outline: none;
}
input:focus { border-color: var(--accent); }
input:disabled { background: var(--bg-sunken); color: var(--text-3); }

.submit { width: 100%; padding: 10px; font-size: 13.5px; margin-top: 4px; }
.submit:disabled { opacity: 0.6; cursor: not-allowed; }

.err {
  font-size: 12px;
  line-height: 1.6;
  padding: 8px 10px;
  border-radius: var(--radius-sm);
  background: var(--state-notfound-bg);
  border: 1px solid var(--state-notfound-line);
  color: var(--state-notfound-fg);
}

.foot { display: flex; align-items: center; gap: 6px; margin-top: 18px; font-size: 12px; }
.link { color: var(--accent); }
.link:hover { text-decoration: underline; }

.demo { margin-top: 26px; padding-top: 18px; border-top: 1px dashed var(--line-2); }
.demo-toggle {
  font-size: 12px;
  color: var(--text-2);
  background: transparent;
  border: none;
  padding: 0;
  cursor: pointer;
}
.demo-toggle:hover { color: var(--text-1); }

.demo-list { margin-top: 10px; display: flex; flex-direction: column; gap: 4px; }
.demo-item {
  display: grid;
  grid-template-columns: 64px 1fr 72px;
  align-items: center;
  gap: 8px;
  padding: 6px 9px;
  font-size: 11.5px;
  text-align: left;
  background: var(--bg-sunken);
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  cursor: pointer;
}
.demo-item:hover { border-color: var(--line-2); background: var(--bg-surface); }
.d-role { color: var(--text-2); }
.d-user { color: var(--text-1); font-variant-numeric: tabular-nums; }
.d-pass { color: var(--text-3); font-variant-numeric: tabular-nums; }
.demo-note { margin: 6px 0 0; line-height: 1.6; }

@media (max-width: 900px) {
  .page { grid-template-columns: minmax(0, 1fr); }
  .brand-side { display: none; }
  .form-side { padding: 32px 20px; }
}
</style>
