import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import './styles/tokens.css'
import './styles/auth.css'
import './styles/print.css'

/**
 * 骨架阶段加一个兜底错误条：运行时报错时直接在页面上显示，而不是留一个白屏。
 * 上线前删掉这段，换成正常的错误上报。
 */
function showBootError(msg) {
  let el = document.getElementById('boot-error')
  if (!el) {
    el = document.createElement('div')
    el.id = 'boot-error'
    el.style.cssText =
      'position:fixed;left:0;right:0;bottom:0;z-index:9999;background:#FCEBEB;color:#A32D2D;' +
      'border-top:1px solid #F7C1C1;padding:10px 16px;font:12px/1.6 sans-serif;max-height:40vh;overflow:auto;white-space:pre-wrap'
    document.body.appendChild(el)
  }
  el.textContent = '运行时报错：\n' + msg
}

const app = createApp(App)
app.config.errorHandler = (err, _vm, info) => {
  console.error(err)
  showBootError(`${err?.message || err}\n位置：${info}`)
}
window.addEventListener('error', (e) => showBootError(String(e.message)))
window.addEventListener('unhandledrejection', (e) => showBootError(String(e.reason?.message || e.reason)))

app.use(createPinia()).use(router).mount('#app')
