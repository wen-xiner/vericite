import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { viteSingleFile } from 'vite-plugin-singlefile'
import { fileURLToPath, URL } from 'node:url'

/**
 * 单文件构建：把 JS/CSS 全部内联进一个 index.html，产物在 web/demo/。
 * 用途是评审时直接双击打开、或丢进聊天工具发给别人看，不需要起任何服务。
 * 日常开发仍用 vite.config.js（npm run dev）。
 */
export default defineConfig({
  base: './',
  plugins: [vue(), viteSingleFile()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  build: {
    outDir: 'demo',
    emptyOutDir: true,
    cssCodeSplit: false,
    assetsInlineLimit: 100000000,
    rollupOptions: { output: { inlineDynamicImports: true } },
  },
})
