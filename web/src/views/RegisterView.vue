<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
const router = useRouter()

const username = ref('')
const displayName = ref('')
const password = ref('')
const confirm = ref('')
const role = ref('author')
const busy = ref(false)
const error = ref('')

const ROLES = [
  { code: 'author', label: '作者', desc: '上传稿件、看核查报告、按报告修改后重投' },
  { code: 'reader', label: '读者 / 研究者', desc: '提问、读带引用的回答、逐条查引用可信度' },
]

const usernameBad = computed(
  () => username.value.length > 0 && !/^[A-Za-z0-9_]{3,32}$/.test(username.value.trim())
)
const confirmBad = computed(() => confirm.value.length > 0 && confirm.value !== password.value)

const canSubmit = computed(
  () =>
    !busy.value &&
    /^[A-Za-z0-9_]{3,32}$/.test(username.value.trim()) &&
    password.value.length >= 6 &&
    confirm.value === password.value
)

async function submit() {
  if (!canSubmit.value) return
  error.value = ''
  busy.value = true
  try {
    await session.register({
      username: username.value.trim(),
      password: password.value,
      displayName: displayName.value.trim(),
      role: role.value,
    })
    router.replace(session.home)
  } catch (e) {
    error.value = e?.message || '注册失败，请重试'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="page">
    <aside class="brand-side auth-brand">
      <div class="brand-top auth-rise">
        <div class="logo">VeriCite</div>
        <div class="tagline">论文引用核验与报告生成系统</div>
      </div>

      <div class="note auth-rise auth-d1">
        <div class="n-t">注册后能做什么</div>
        <ul class="n-list">
          <li>作者：上传 docx 稿件，逐条核验参考文献，按报告修改后重新提交</li>
          <li>读者：在 143 篇语料里提问，答案里的每条引用都会单独核验</li>
        </ul>
        <p class="n-sub">
          核查员、终审编辑与管理员账号由管理员开通，不开放自助注册。
        </p>
      </div>

      <div class="brand-foot auth-rise auth-d3">本科毕业设计 · 2026</div>
    </aside>

    <main class="form-side">
      <div class="panel auth-rise auth-d2">
        <h1 class="h">注册</h1>
        <p class="sub">创建一个新账号</p>

        <form class="form" @submit.prevent="submit">
          <label class="field">
            <span class="label">用户名</span>
            <input
              v-model="username"
              class="auth-input"
              type="text"
              autocomplete="username"
              placeholder="字母、数字、下划线，3–32 位"
              :disabled="busy"
            />
            <span v-if="usernameBad" class="warn">只能包含字母、数字、下划线，长度 3–32 位</span>
          </label>

          <label class="field">
            <span class="label">显示名<span class="opt">（可选）</span></span>
            <input
              v-model="displayName"
              class="auth-input"
              type="text"
              placeholder="留空则与用户名相同"
              :disabled="busy"
            />
          </label>

          <label class="field">
            <span class="label">密码</span>
            <input
              v-model="password"
              class="auth-input"
              type="password"
              autocomplete="new-password"
              placeholder="至少 6 位"
              :disabled="busy"
            />
          </label>

          <label class="field">
            <span class="label">确认密码</span>
            <input
              v-model="confirm"
              class="auth-input"
              type="password"
              autocomplete="new-password"
              placeholder="再输入一次"
              :disabled="busy"
            />
            <span v-if="confirmBad" class="warn">两次输入的密码不一致</span>
          </label>

          <div class="field">
            <span class="label">身份</span>
            <div class="roles">
              <button
                v-for="r in ROLES"
                :key="r.code"
                type="button"
                class="role"
                :class="{ on: role === r.code }"
                :disabled="busy"
                @click="role = r.code"
              >
                <span class="r-name">{{ r.label }}</span>
                <span class="r-desc">{{ r.desc }}</span>
              </button>
            </div>
          </div>

          <div v-if="error" :key="error" class="err auth-shake">{{ error }}</div>

          <button class="primary submit auth-submit" type="submit" :disabled="!canSubmit">
            {{ busy ? '创建中…' : '创建账号' }}
          </button>
        </form>

        <div class="foot">
          <span class="tiny">已有账号？</span>
          <router-link class="link" :to="{ name: 'login' }">去登录</router-link>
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

.brand-side {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 32px;
  padding: 56px 52px;
  background: var(--bg-sunken);
  border-right: 1px solid var(--line-1);
}

.logo { font-size: 26px; font-weight: 500; letter-spacing: 0.5px; }
.tagline { font-size: 13px; color: var(--text-2); margin-top: 8px; }

.note { max-width: 400px; }
.n-t { font-size: 13px; font-weight: 500; margin-bottom: 10px; }
.n-list { margin: 0; padding-left: 18px; font-size: 12px; line-height: 1.9; color: var(--text-2); }
.n-sub {
  margin: 14px 0 0;
  font-size: 11.5px;
  line-height: 1.7;
  color: var(--text-3);
  padding: 8px 10px;
  border-left: 2px solid var(--line-2);
}

.brand-foot { font-size: 11.5px; color: var(--text-3); letter-spacing: 0.5px; }

.form-side {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 40px 44px;
}

.panel { width: 100%; max-width: 340px; }
.h { font-size: 20px; font-weight: 500; margin: 0 0 6px; }
.sub { font-size: 12.5px; color: var(--text-2); margin: 0 0 24px; }

.form { display: flex; flex-direction: column; gap: 13px; }
.field { display: flex; flex-direction: column; gap: 6px; }
.label { font-size: 12px; color: var(--text-2); }
.opt { color: var(--text-3); }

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

.warn { font-size: 11.5px; color: var(--state-notfound-fg); }

.roles { display: flex; flex-direction: column; gap: 6px; }
.role {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 9px 11px;
  text-align: left;
  background: var(--bg-surface);
  border: 1px solid var(--line-2);
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: border-color 0.18s ease, background 0.18s ease, transform 0.16s ease;
}
.role:hover { border-color: var(--accent); transform: translateY(-1px); }
.role.on { border-color: var(--accent); background: var(--accent-bg); }
.r-name { font-size: 13px; font-weight: 500; color: var(--text-1); }
.r-desc { font-size: 11.5px; line-height: 1.6; color: var(--text-2); }

.submit { width: 100%; padding: 10px; font-size: 13.5px; margin-top: 6px; }
.submit:disabled { opacity: 0.55; cursor: not-allowed; }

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

@media (max-width: 900px) {
  .page { grid-template-columns: minmax(0, 1fr); }
  .brand-side { display: none; }
  .form-side { padding: 32px 20px; }
}
</style>
