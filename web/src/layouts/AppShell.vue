<script setup>
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSessionStore } from '@/stores/session'
import { useManuscriptStore } from '@/stores/manuscripts'
import { isMockMode } from '@/services'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const store = useManuscriptStore()

const title = computed(() => route.meta.title || '')

// 启动数据在这里拉一次；子页面直接读 store，不必各自处理加载态
onMounted(async () => {
  // 老会话只有 role、没有 userId（改造前存下的），密码不落本地，没法自动恢复 ——
  // 直接清掉回登录页，别让它带着半截身份继续跑
  if (session.role && !session.userId) {
    session.logout()
    router.replace({ name: 'login' })
    return
  }
  store.bootstrap()
})

/** 同一前缀下不要让两个菜单同时高亮，"上传稿件" 比 "我的稿件" 更具体 */
function isActive(to) {
  const path = to.split('?')[0]
  if (path === '/manuscripts') {
    return route.path.startsWith('/manuscripts') && route.path !== '/manuscripts/new'
  }
  return route.path === path || route.path.startsWith(path + '/')
}

function logout() {
  session.logout()
  router.replace({ name: 'login' })
}
</script>

<template>
  <div class="shell">
    <aside class="side">
      <div class="brand">
        <div class="brand-name">VeriCite</div>
        <div class="brand-sub">论文引用核验</div>
      </div>

      <nav class="nav">
        <router-link
          v-for="item in session.menu"
          :key="item.to"
          :to="item.to"
          class="nav-item"
          :class="{ on: isActive(item.to) }"
        >
          {{ item.label }}
          <span
            v-if="item.to === '/review' && store.unreviewedCount"
            class="nav-badge"
          >{{ store.unreviewedCount }}</span>
        </router-link>
      </nav>

      <div class="side-foot">
        <div class="who">
          <div class="who-name">{{ session.userName }}</div>
          <div class="who-role">{{ session.label }}</div>
        </div>
        <button class="ghost" @click="logout">切换身份</button>
      </div>
    </aside>

    <div class="main">
      <header class="top">
        <div class="top-title">{{ title }}</div>
        <div class="top-right">
          <span class="tag">规则 {{ store.rule.version }}</span>
          <span v-if="isMockMode" class="tag warn">骨架 · 假数据</span>
        </div>
      </header>
      <div class="body">
        <div v-if="store.loading && !store.ready" class="boot">正在加载核验数据…</div>
        <div v-else-if="store.error" class="boot error">
          <div>数据加载失败：{{ store.error }}</div>
          <button @click="store.bootstrap(true)">重试</button>
        </div>
        <router-view v-else />
      </div>
    </div>
  </div>
</template>

<style scoped>
.shell {
  display: grid;
  grid-template-columns: 216px minmax(0, 1fr);
  /* 行高必须定死：只写 height:100% 时，内容比视口高会把 grid 行撑开，
     整个页面变成外层滚动，页面内部的独立滚动区就全失效了 */
  grid-template-rows: minmax(0, 1fr);
  height: 100%;
  overflow: hidden;
}

.side {
  display: flex;
  flex-direction: column;
  background: var(--bg-surface);
  border-right: 1px solid var(--line-1);
  padding: 18px 12px 12px;
}

.brand { padding: 0 8px 18px; }
.brand-name { font-size: 17px; font-weight: 500; letter-spacing: 0.2px; }
.brand-sub { font-size: 12px; color: var(--text-3); margin-top: 2px; }

.nav { display: flex; flex-direction: column; gap: 2px; }
.nav-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 7px 10px;
  border-radius: var(--radius-sm);
  font-size: 13px;
  color: var(--text-2);
  cursor: pointer;
}
.nav-item:hover { background: var(--bg-sunken); }
.nav-item.on {
  background: var(--bg-sunken);
  color: var(--text-1);
  font-weight: 500;
}
.nav-badge {
  font-size: 11px;
  line-height: 1;
  padding: 3px 6px;
  border-radius: 999px;
  background: var(--state-notfound-bg);
  color: var(--state-notfound-fg);
}

.side-foot {
  margin-top: auto;
  border-top: 1px solid var(--line-1);
  padding: 12px 8px 4px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.who-name { font-size: 13px; }
.who-role { font-size: 11px; color: var(--text-3); }

.main { display: flex; flex-direction: column; min-width: 0; min-height: 0; height: 100%; }

.top {
  height: 52px;
  flex: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 20px;
  background: var(--bg-surface);
  border-bottom: 1px solid var(--line-1);
}
.top-title { font-size: 14px; font-weight: 500; }
.top-right { display: flex; gap: 8px; align-items: center; }

.tag {
  font-size: 11px;
  padding: 2px 7px;
  border-radius: 999px;
  border: 1px solid var(--line-1);
  color: var(--text-3);
}
.tag.warn {
  border-color: var(--state-unsupported-line);
  background: var(--state-unsupported-bg);
  color: var(--state-unsupported-fg);
}

.body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 18px 20px 32px;
}

.boot {
  display: flex;
  align-items: center;
  gap: 10px;
  justify-content: center;
  padding: 80px 20px;
  font-size: 13px;
  color: var(--text-3);
}
.boot.error { flex-direction: column; color: var(--state-notfound-fg); }
</style>
