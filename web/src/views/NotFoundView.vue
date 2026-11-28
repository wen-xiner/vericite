<script setup>
import { useRouter } from 'vue-router'
import { useSessionStore } from '@/stores/session'

const router = useRouter()
const session = useSessionStore()
</script>

<template>
  <div class="card notfound">
    <div class="code">404</div>
    <div class="title">页面不存在</div>
    <p class="tiny">链接可能已失效，或该资源不在当前账号的可见范围内。</p>
    <button @click="router.replace(session.home)">回到首页</button>
  </div>
</template>

<style scoped>
.notfound {
  max-width: 420px;
  margin: 60px auto;
  padding: 40px 24px;
  text-align: center;
}
.code { font-size: 34px; font-weight: 500; color: var(--text-3); letter-spacing: 2px; }
.title { font-size: 15px; margin: 8px 0 6px; }
.notfound button { margin-top: 14px; }
</style>
