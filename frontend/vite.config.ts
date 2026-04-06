import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  optimizeDeps: {
    include: ['react-plotly.js', 'plotly.js'],
  },
  build: {
    commonjsOptions: {
      include: [/react-plotly\.js/, /plotly\.js/, /node_modules/],
    }
  }
})
