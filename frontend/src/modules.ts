/**
 * 自動載入 src/modules/<模組>/index.ts（規格書 v1.1 §3.3）。
 *
 * 新模組只要新增資料夾與 index.ts，在 index.ts 裡呼叫 registerSlot()，不必修改任何共用檔。
 * 底線開頭的資料夾（例：_example）不載入，可放範例或暫停使用的模組。
 *
 * 匯入失敗（模組程式在載入時就丟例外）只記錄並略過，其他模組與基線照常運作——所以這裡不用 eager，
 * 而是逐一 await，才能個別接住錯誤。語法或型別錯誤仍會在 `npm run build` 時就失敗。
 */
type Loaders = Record<string, () => Promise<unknown>>;

const MODULE_LOADERS: Loaders = import.meta.glob<unknown>(
  ["./modules/*/index.ts", "./modules/*/index.tsx", "!./modules/_*/**"]);

/** 載入全部模組，回傳成功載入的模組名稱（依路徑排序，結果固定）。loaders 參數只供測試替換。 */
export async function loadModules(loaders: Loaders = MODULE_LOADERS): Promise<string[]> {
  const loaded: string[] = [];
  for (const path of Object.keys(loaders).sort()) {
    const name = path.split("/")[2];
    try {
      await loaders[path]();
      loaded.push(name);
    } catch (e) {
      console.error(`前端模組 ${name} 載入失敗，已略過`, e);
    }
  }
  return loaded;
}
