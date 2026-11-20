# 前端模組（`src/modules/<模組>/`）

規格書 v1.1 §3.3、契約 K8。每個功能模組一個資料夾，**只新增檔案，不修改共用檔**。

```
src/modules/<模組>/
  index.ts     入口：只做 registerSlot()（自動載入，不用改任何地方）
  api.ts       本模組的 API 呼叫（用 ../../api/http 的 request()）
  mock.ts      VITE_MOCK=1（npm run dev:mock）時的假端點：registerMock(method, path, handler)，只在 Mock 模式載入
  *.tsx        元件
```

## 範例

```ts
// src/modules/search/index.ts
import { registerSlot } from "../../slots";
import SearchPage from "./SearchPage";

registerSlot("nav.links", { id: "search", order: 150, to: "/search", label: "搜尋" });
registerSlot("routes", { id: "search", order: 400, path: "/search", component: SearchPage });
```

## 規則

- 可用的槽位與各自的欄位見 `src/slots.ts` 的 `SlotMap`。要新增槽位走契約變更（§8.3）。
- `order` 決定位置；基線項目的 order 間隔 100（例：導覽列「會議列表」100、「新增會議」200）。
- 要換掉基線的區塊：用相同的 `id`、較高的 `priority`。同 id 同 priority 會在開發模式報錯。覆蓋項目可以加 `when`，不顯示時自動退回基線。
- 模組自己的後端端點不要放在 `/api/meetings/<固定字>`（會被 `/api/meetings/{id}` 搶先比對），改用 `/api/<模組>/…`。
- `npm run lint`、`npm run typecheck`、`npm test` 都要通過（CI 會跑）。
- 元件出錯只會讓它自己消失；模組載入時丟例外只會略過那個模組（都會在主控台記錄）。
- 要加 API 回應欄位的型別：用介面合併，不要改 `src/api/types.ts`：

  ```ts
  declare module "../../api/types" {
    interface Meeting { summary_stale?: boolean }
  }
  ```

- 底線開頭的資料夾不會被載入。`_example/` 是完整的範本（導覽連結、路由、列表徽章、結果頁橫幅、自己的 API 與假端點），`npm run test:zero-mod` 會用它驗證「只新增資料夾就生效」。
