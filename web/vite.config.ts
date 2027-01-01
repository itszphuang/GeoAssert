import { notices } from './scripts/notices.mjs'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { readFileSync } from 'node:fs'

export default defineConfig(({ mode }) => {
  const local = mode === 'studio'
  return {
    plugins: [
      react(),
      tailwindcss(),
      {
        name: 'license',
        generateBundle(_, bundle) {
          notices(bundle)
          for (const file of ['LICENSE', 'THIRD_PARTY_NOTICES.txt'])
            this.emitFile({ type: 'asset', fileName: file, source: readFileSync(file) })
        },
      },
    ],
    base: local ? '/' : '/GeoAssert/',
    define: { __LOCAL__: JSON.stringify(local) },
    build: {
      outDir: local ? 'local-dist' : 'dist',
      sourcemap: false,
      rollupOptions: {
        input: { main: 'index.html', benchmark: 'benchmark.html' },
        output: {
          manualChunks(id) {
            if (id.includes('.validator.js')) return 'schemas-' + id.split('/').pop().split('.')[0]
            if (id.includes('three.core')) return 'three-core'
            if (id.includes('three.module')) return 'three-webgl'
            if (id.includes('/@react-three/fiber/')) return 'fiber'
          },
        },
      },
    },
  }
})
