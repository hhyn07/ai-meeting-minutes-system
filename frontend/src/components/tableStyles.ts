/**
 * 待辦表的共用樣式（基線唯讀版 components/ActionTable 與 M04 可編輯版共用，外觀才會一致）。
 *
 * md 以上是一般表格；以下每列（tr）轉為四欄格線，每格明確指定位置（DOM 順序是桌面欄位順序，
 * 不能靠自動排列）：
 *   列 1：勾選框 │ 事項（跨 3 欄）
 *   列 2：（空） │ 負責人 │ 期限 │ 來源
 *   列 3：（空） │ 操作（編輯／確認／刪除，僅可編輯版）
 * 仍是 <table>/<tr>/<td>（測試與螢幕閱讀器都依賴這個結構），只用 display 轉換。
 * 注意：table 設為 block 時，tbody 也必須是 block，否則 grid 列會被包進匿名表格儲存格而縮排。
 */
export const actionTable = "block w-full text-left text-[15px] md:table md:border-collapse";
export const actionThead = "hidden md:table-header-group";
export const actionTbody = "block md:table-row-group";
export const actionTh = "whitespace-nowrap border-b px-3 pb-2 text-xs font-medium text-ink-soft";
export const actionRow =
  "grid grid-cols-[auto_auto_auto_minmax(0,1fr)] items-start gap-x-3 gap-y-1.5 border-b py-2.5 last:border-b-0 md:table-row md:py-0 md:transition-colors md:hover:bg-steel-50/60";
const td = "md:table-cell md:px-3 md:py-2 md:align-top";
export const actionCell = {
  check: `${td} col-start-1 row-start-1 pt-0.5 md:pt-2`,
  task: `${td} col-span-3 col-start-2 row-start-1 min-w-0 leading-6 md:w-full`,
  owner: `${td} col-start-2 row-start-2 text-ink-soft before:text-ink-faint before:content-['負責人：'] md:whitespace-nowrap md:text-ink md:before:content-none`,
  due: `${td} col-start-3 row-start-2 text-ink-soft before:text-ink-faint before:content-['期限：'] md:whitespace-nowrap md:before:content-none`,
  source: `${td} col-start-4 row-start-2 md:whitespace-nowrap`,
  ops: `${td} col-span-3 col-start-2 row-start-3 md:whitespace-nowrap md:text-right`,
  /** 編輯中的列：整列合併 */
  editing: "col-span-4 md:table-cell md:px-3 md:py-3",
};
