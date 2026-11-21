"""M01 語意驗證的登記入口（只登記，邏輯在 services/validators.py）。

後處理序號 200、300 是規格書 K2 保留給 M01 的；meeting_view 加上 unverified_ratio。
"""
from .. import hooks
from ..services import validators

hooks.add_postprocessor(validators.validate_owners_and_due, 200)
hooks.add_postprocessor(validators.dedupe_items, 300)
hooks.add_meeting_view(validators.add_unverified_ratio)
