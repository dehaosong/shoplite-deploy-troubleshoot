import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 构建产物输出到 web/dist，由 nginx 作为静态站点根目录（见 deploy/nginx.conf.template）
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false,
  },
})