"""本機假的 Gemini API 伺服器（只給測試用，不連外、不需金鑰）。

目的：讓「真實的 google-genai SDK」打到這裡，驗證專案實際送出的請求路徑與內容。
規則刻意照官方文件：Interactions／Files／generateContent 只認 /v1beta/；其他版本一律 404
（這正是使用者在 Google Dashboard 看到 404 的情境）。所有請求記錄在 `requests`。
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SUMMARY_JSON = None   # 由測試填入（generateContent 回傳的 JSON 文字）

INTERACTION = {
    "id": "interactions/test123", "status": "completed", "model": "gemini-transcribe-1",
    "steps": [{"id": "step_001", "type": "model_output", "content": [{
        "type": "text", "text": "大家好。開始開會吧",
        "annotations": [
            {"type": "word_info", "text": "大家", "start_offset": "0.100s", "end_offset": "0.400s"},
            {"type": "word_info", "text": "好。", "start_offset": "0.400s", "end_offset": "0.800s"},
            {"type": "word_info", "text": "開始", "start_offset": "2.000s", "end_offset": "2.400s"},
            {"type": "word_info", "text": "開會吧", "start_offset": "2.400s", "end_offset": "2.900s"},
        ]}]}],
}


class FakeGemini:
    def __init__(self, summary_json: str):
        self.requests: list[dict] = []
        self.summary_json = summary_json
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, obj, headers=None):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(body)))
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def _handle(self):
                n = int(self.headers.get("content-length") or 0)
                raw = self.rfile.read(n) if n else b""
                path = self.path.split("?")[0]
                try:
                    body = json.loads(raw) if raw[:1] == b"{" else None
                except ValueError:
                    body = None
                outer.requests.append({"method": self.command, "path": path, "body": body,
                                       "upload_cmd": self.headers.get("x-goog-upload-command")})
                base = f"http://127.0.0.1:{outer.port}"
                ok_prefix = ("/v1beta/", "/upload/v1beta/", "/upload-session/")
                if not path.startswith(ok_prefix):
                    return self._send(404, {"error": {"code": 404, "status": "NOT_FOUND",
                                                      "message": f"no route for {path}"}})
                if path.startswith("/upload/v1beta/files"):
                    return self._send(200, {}, {"x-goog-upload-url": f"{base}/upload-session/1",
                                                "x-goog-upload-status": "active"})
                if path.startswith("/upload-session/"):
                    f = {"name": "files/abc", "uri": f"{base}/v1beta/files/abc",
                         "mimeType": "audio/mpeg", "state": "ACTIVE"}
                    return self._send(200, {"file": f}, {"x-goog-upload-status": "final"})
                if path == "/v1beta/files/abc":
                    if self.command == "DELETE":
                        return self._send(200, {})
                    return self._send(200, {"name": "files/abc", "uri": f"{base}/v1beta/files/abc",
                                            "mimeType": "audio/mpeg", "state": "ACTIVE"})
                if path == "/v1beta/interactions":
                    return self._send(200, INTERACTION)
                if path.endswith(":generateContent"):
                    return self._send(200, {"candidates": [{"content": {"role": "model",
                                      "parts": [{"text": outer.summary_json}]}, "finishReason": "STOP"}]})
                return self._send(404, {"error": {"code": 404, "status": "NOT_FOUND", "message": path}})

            do_GET = do_POST = do_DELETE = _handle

        self._srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self._srv.server_port
        self.url = f"http://127.0.0.1:{self.port}"
        self._t = threading.Thread(target=self._srv.serve_forever, daemon=True)
        self._t.start()

    def paths(self) -> list[str]:
        return [f"{r['method']} {r['path']}" for r in self.requests]

    def close(self):
        self._srv.shutdown()
        self._srv.server_close()
