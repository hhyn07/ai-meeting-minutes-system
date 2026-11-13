"""啟動時的孤兒檔清理（H-4）：tmp 內的殘留暫存，以及沒有對應資料列的音檔。"""
import logging
import shutil

from .. import config, db

log = logging.getLogger(__name__)


def cleanup_orphans() -> int:
    removed = 0
    tmp = config.tmp_dir()
    if tmp.exists():
        for p in tmp.iterdir():
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)
            removed += 1
    audio = config.audio_dir()
    if audio.exists():
        known = db.all_audio_paths()
        for p in audio.iterdir():
            if p.is_file() and str(p) not in known:
                p.unlink(missing_ok=True)
                removed += 1
    return removed
