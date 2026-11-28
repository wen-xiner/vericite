<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ROLE_LIST } from '@/constants/navigation'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
const router = useRouter()
const route = useRoute()
const busy = ref('')

async function pick(code) {
  if (busy.value) return
  busy.value = code
  try {
    await session.login(code)
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
    router.replace(redirect || session.home)
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <div class="page">
    <div class="panel">
      <div class="brand">
        <h1>VeriCite</h1>
        <p class="sub">论文引用核验与报告生成系统</p>
      </div>

      <div class="roles">
        <button v-for="r in ROLE_LIST" :key="r.code" class="role" @click="pick(r.code)">
          <span class="name">{{ r.label }}</span>
          <span class="desc">{{ r.desc }}</span>
        </button>
      </div>

      <p class="note">
        骨架阶段：这里只选身份，不做密码校验。接后端后换成邮箱加密码登录，
        角色从凭证里解出来，页面不用改。
      </p>
    </div>
  </div>
</template>

<style scoped>
.page {
  min-height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 40px 20px;
}

.panel { width: 100%; max-width: 620px; }

.brand { text-align: center; margin-bottom: 28px; }
.brand h1 {
  font-size: 24px;
  font-weight: 500;
  letter-spacing: 0.5px;
  margin: 0 0 6px;
}
.sub { font-size: 13px; color: var(--text-2); }

.roles { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }

.role {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  padding: 14px 16px;
  text-align: left;
  background: var(--bg-surface);
  border: 1px solid var(--line-1);
  border-radius: var(--radius);
  cursor: pointer;
}
.role:hover {
  border-color: var(--accent);
  background: var(--bg-surface);
}
.name { font-size: 14px; font-weight: 500; }
.desc { font-size: 12px; color: var(--text-2); line-height: 1.5; }

.note {
  margin-top: 22px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--text-3);
  text-align: center;
}
</style>
