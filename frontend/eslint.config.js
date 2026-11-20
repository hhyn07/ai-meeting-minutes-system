// 前端 lint（規格書 §5.2：CI 跑前端 lint）。規則：ESLint＋typescript-eslint 的建議規則，加上 React Hooks 規則。
// 型別相關的問題由 tsc（strict）負責；這裡主要抓 Hooks 用法錯誤與常見的程式錯誤。
import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist", "dist-*", "node_modules"] },
  {
    files: ["**/*.{ts,tsx}"],
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    languageOptions: { ecmaVersion: 2020, globals: globals.browser },
    plugins: { "react-hooks": reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      // 畫面文字刻意用全形空白分隔（v0.3 起的寫法，例：「日期：…　參與者：…」）
      "no-irregular-whitespace": ["error", { skipJSXText: true, skipStrings: true, skipTemplates: true }],
      // 底線開頭＝刻意不使用（例：型別推斷的 infer _C）
      "@typescript-eslint/no-unused-vars": ["error", { varsIgnorePattern: "^_", argsIgnorePattern: "^_" }],
    },
  },
  {
    files: ["scripts/**/*.mjs"],
    extends: [js.configs.recommended],
    languageOptions: { globals: globals.node },
  },
);
