import { useResult } from "../../result/ResultContext";

/** result.banner：結果頁的橫幅；用 useResult() 取得會議與 readOnly 等資料。 */
export default function ExampleBanner() {
  const { meeting, readOnly } = useResult();
  return (
    <p className="rounded-md bg-amber-50 px-4 py-2 text-sm text-amber-900" role="note">
      範例模組橫幅：這場會議有 {meeting.transcript.length} 句逐字稿{readOnly ? "（唯讀）" : ""}。
    </p>
  );
}
