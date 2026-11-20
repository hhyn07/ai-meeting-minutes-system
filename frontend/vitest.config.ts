import { defineConfig, mergeConfig } from "vitest/config";
import viteConfig from "./vite.config";

// 測試沿用 vite.config.ts 的設定，再加上 jsdom 環境
export default mergeConfig(viteConfig, defineConfig({
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
  },
}));
