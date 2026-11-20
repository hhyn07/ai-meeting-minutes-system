import { useEffect, useState } from "react";
import { getHello } from "./api";

/** routes：模組自己的頁面（/example），資料來自模組自己的 API（Mock 模式由 mock.ts 回應）。 */
export default function ExamplePage() {
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    getHello().then((r) => setMessage(r.message)).catch((e: Error) => setError(e.message));
  }, []);
  return (
    <div className="space-y-3">
      <h1 className="text-2xl font-semibold">範例模組頁面</h1>
      {message && <p>{message}</p>}
      {error && <p className="text-red-700" role="alert">{error}</p>}
    </div>
  );
}
