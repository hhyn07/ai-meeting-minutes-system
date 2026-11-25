"""M05 重新生成與合併的登記入口（只登記，邏輯在 services/regenerate.py）。

meeting_view：在 GET /meetings/{id} 加上 summary_stale（逐字稿修改時間晚於摘要產生時間）與 generated_at。
M08（逐字稿編輯）寫入 meetings.transcript_edited_at 後，結果頁就會出現「摘要可能過時」橫幅；
沒有 M08 時 transcript_edited_at 永遠是 NULL，summary_stale 永遠是 false。
POST /regenerate 在 routes/regenerate.py（路由模組由 main.py 自動掛載）。
"""
from .. import hooks
from ..services import regenerate

hooks.add_meeting_view(regenerate.add_summary_stale)
