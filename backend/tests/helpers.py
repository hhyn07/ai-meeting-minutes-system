import subprocess

from app import config, db
from app.schemas import LLMOutput


def make_wav(path, seconds=2):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    f"sine=frequency=440:duration={seconds}", str(path)], check=True)


def new_meeting(mid="m1", name="a.wav", make=True, seconds=2, **kw):
    p = config.audio_dir() / name
    if make:
        make_wav(p, seconds)
    else:
        p.write_bytes(b"not audio")
    db.create_meeting(id=mid, title="測試", meeting_date="2026-11-12", participants=[],
                      audio_path=str(p), duration_sec=seconds, **kw)
    return mid


def good_output(**over):
    data = {
        "overview": "摘要", "key_points": ["a"],
        "action_items": [{"owner": " ", "task": "做事", "due": "", "source_idx": 1}],
        "decisions": [{"content": "決定", "source_idx": 0}],
    }
    data.update(over)
    return LLMOutput.model_validate(data)
