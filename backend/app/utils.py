def fmt_ts(sec: float | int | None) -> str:
    """秒數 → mm:ss（超過 60 分鐘時分鐘數繼續累加，例如 75:03）。"""
    total = max(0, int(sec or 0))
    return f"{total // 60:02d}:{total % 60:02d}"
