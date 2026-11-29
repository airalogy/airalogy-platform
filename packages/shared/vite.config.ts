import { defineConfig, loadEnv } from "vite"
import { setupVitePlugins } from "./build/plugins"

import "./src/types/env.d.ts"

const BUILD_TIME = new Date().toISOString()

// https://vitejs.dev/config/
export default defineConfig((configEnv) => {
  const viteEnv = loadEnv(configEnv.mode, process.cwd()) as unknown as Env.ImportMeta

  return {
    build: {
      lib: {
        entry: {
          "index": "src/index.ts",
          "constants": "src/constants/index.ts",
          "enum": "src/enum/index.ts",
          "utils": "src/utils/index.ts",
          "unified": "src/unified/index.ts",
          "utils/aira-skills": "src/utils/aira-skills.ts",
        },
        formats: ["es"],
      },
      rollupOptions: {
        // Let the consumer select the Node or browser implementation of unified's plugins.
        external: ["naive-ui", "@vueuse/core", "vue", "unified", "vfile", /^remark-/, /^rehype-/, /^shiki(?:\/|$)/],
        output: {
          format: "es",
          dir: "dist",
          entryFileNames: "[name].js",
          chunkFileNames: "[name].js",
        },
      },
    },

    plugins: setupVitePlugins(viteEnv),
    define: { BUILD_TIME: JSON.stringify(BUILD_TIME, null, 0) },
    esbuild: viteEnv.VITE_SERVICE_ENV === "dev"
      ? undefined
      : {
          drop: ["console", "debugger"],
        },
    // css: {
    //   preprocessorOptions: {
    //     sass: {
    //       additionalData: "@import \"@/styles/sass/variable\"\n",
    //     },
    //   },
    // },
  }
})
