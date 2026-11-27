import { IconShield } from "./icons";

/**
 * 固定顯示的隱私提示（規格書 10.3）。語音轉文字改走 Gemini API 後，音檔也會送出，文字需與規格書同步。
 * 設計：安靜的資訊區塊（不用警示色，不干擾主要操作），但四個重點逐條列出、不被忽略。
 */
export default function PrivacyNotice({ audio }: { audio: boolean }) {
  return (
    <div role="note" className="rounded-xl border border-steel-200 bg-steel-50 px-4 py-4 sm:px-5">
      <p className="flex items-center gap-2 text-sm font-semibold text-ink">
        <IconShield className="h-[18px] w-[18px] shrink-0 text-steel-600" />資料處理與隱私
      </p>
      <ul className="mt-2.5 space-y-1.5 pl-[26px] text-[13px] leading-5 text-ink-soft [&>li]:list-disc">
        {audio ? (
          <>
            <li>音檔會送到 Google Gemini API 轉成逐字稿；音檔只在請求期間傳送，本系統不會在 Google 端保存檔案。</li>
            <li>逐字稿文字也會送到 Gemini 產生摘要。</li>
          </>
        ) : (
          <li>貼上的逐字稿文字會送到 Google Gemini API 產生摘要。</li>
        )}
        <li>請確認所有與會者同意。</li>
        <li>請查看你所用 Gemini 方案的資料使用條款；涉及敏感內容的會議不建議使用免費方案。</li>
      </ul>
    </div>
  );
}
