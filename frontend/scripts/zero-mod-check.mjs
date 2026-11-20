// 零修改擴充驗收（規格書 §5.2 驗收 1）：npm run test:zero-mod
//
// 1. 記下目前 frontend/ 底下 git 追蹤檔案的狀態
// 2. 把 src/modules/_example 複製成 src/modules/example（只「新增」一個資料夾）
// 3. 跑 src/zeroMod.test.tsx（ZERO_MOD=1）、型別檢查、建置，並確認建置結果真的包含範例模組
// 4. 確認沒有任何既有檔案被修改
// 5. 不論成功失敗，都刪掉 example/ 與建置輸出
import { cpSync, existsSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { execSync } from "node:child_process";
import { join } from "node:path";

const SRC = "src/modules/_example";
const DST = "src/modules/example";
const OUT = "dist-zero-mod";

const sh = (cmd, env = {}) => execSync(cmd, { stdio: "inherit", env: { ...process.env, ...env } });
const tracked = () => execSync("git status --porcelain --untracked-files=no -- .", { encoding: "utf8" }).trim();

if (existsSync(DST)) {
  console.error(`${DST} 已存在，請先刪除再執行`);
  process.exit(1);
}

const before = tracked();
cpSync(SRC, DST, { recursive: true });
let failed = false;
try {
  sh("npx vitest run src/zeroMod.test.tsx", { ZERO_MOD: "1" });
  sh("npx tsc --noEmit");
  sh(`npx vite build --mode mock --outDir ${OUT} --emptyOutDir`);
  const bundled = readdirSync(join(OUT, "assets")).some((f) =>
    f.endsWith(".js") && readFileSync(join(OUT, "assets", f), "utf8").includes("範例模組頁面"));
  if (!bundled) throw new Error("建置結果沒有包含範例模組");
  console.log("✓ 建置結果包含範例模組");
  const after = tracked();
  if (after !== before) {
    throw new Error(`既有檔案被修改了：\n${after}`);
  }
  console.log("✓ 沒有任何既有檔案被修改（只新增了 src/modules/example/）");
} catch (e) {
  failed = true;
  console.error(`✗ 零修改擴充驗收失敗：${e.message}`);
} finally {
  rmSync(DST, { recursive: true, force: true });
  rmSync(OUT, { recursive: true, force: true });
}
process.exit(failed ? 1 : 0);
