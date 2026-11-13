"""逐字稿解析：.srt、.vtt、有時間的 .txt、無時間的 .txt，以及說話者判斷的邊界。"""
import pytest

from app.services.transcript_import import (TranscriptDecodeError, TranscriptEmpty, decode_bytes,
                                            detect_format, parse_transcript)

SRT = """1
00:00:01,000 --> 00:00:03,500
<i>大家好</i>，今天開會

2
00:00:04,000 --> 00:00:06,000
{\\an8}第一點：預算
"""

VTT = """WEBVTT

NOTE 這是註解

STYLE
::cue { color: red }

00:01.000 --> 00:03.000 align:start position:0%
<v 小明>我來報告進度</v>

00:03.500 --> 00:05.000
<v 小華>好的 &amp; 謝謝</v>
"""


def test_srt():
    p = parse_transcript(SRT, "a.srt")
    assert p.has_timestamps and p.fmt == "srt" and p.duration_sec == 6.0
    assert [s["text"] for s in p.segments] == ["大家好，今天開會", "第一點：預算"]
    assert p.segments[0]["start"] == 1.0 and p.segments[0]["end"] == 3.5
    assert all(s["speaker"] is None for s in p.segments)   # 一半的行才算，這裡只有 1/2 → 不判定


def test_vtt_with_speakers_and_ignored_blocks():
    p = parse_transcript(VTT, "a.vtt")
    assert p.fmt == "vtt" and len(p.segments) == 2
    assert [s["speaker"] for s in p.segments] == ["小明", "小華"]
    assert p.segments[1]["text"] == "好的 & 謝謝" and p.segments[0]["start"] == 1.0


def test_txt_with_timestamps_variants():
    txt = "[00:05] 第一句\n00:10 第二句\n[01:00:00] 第三句\n接續的一行\n"
    p = parse_transcript(txt, "a.txt")
    assert p.has_timestamps and p.fmt == "txt-timed"
    assert [s["start"] for s in p.segments] == [5.0, 10.0, 3600.0]
    assert p.segments[0]["end"] == 10.0 and p.segments[2]["end"] == 3603.0
    assert p.segments[2]["text"] == "第三句 接續的一行"


def test_txt_timestamp_on_its_own_line():
    p = parse_transcript("[00:05]\n第一句\n[00:09]\n第二句", None)
    assert [(s["start"], s["text"]) for s in p.segments] == [(5.0, "第一句"), (9.0, "第二句")]


def test_txt_without_timestamps_and_long_line_split():
    long_line = "這是很長的一句。" * 30 + "還有問號？再來驚嘆！"
    p = parse_transcript(f"第一行\n\n第二行\n{long_line}", "a.txt")
    assert not p.has_timestamps and p.duration_sec is None and p.fmt == "txt-plain"
    assert p.segments[0]["text"] == "第一行" and len(p.segments) > 4
    assert all(s["start"] == 0 and s["end"] == 0 for s in p.segments)


def test_speaker_prefix_only_when_majority():
    many = parse_transcript("小明：你好\n小華：嗨\n沒有冒號的一行", None)
    assert [s["speaker"] for s in many.segments] == ["小明", "小華", None]
    assert many.segments[0]["text"] == "你好"
    few = parse_transcript("今天討論：預算\n第二行\n第三行\n第四行", None)    # 只有少數行含冒號
    assert all(s["speaker"] is None for s in few.segments) and few.segments[0]["text"] == "今天討論：預算"
    exactly_half = parse_transcript("甲：一\n乙：二\n丙\n丁", None)           # 恰好一半不判定
    assert all(s["speaker"] is None for s in exactly_half.segments)


def test_speaker_with_timestamps():
    p = parse_transcript("[00:01] 小明：你好\n[00:03] 小華：嗨", None)
    assert [s["speaker"] for s in p.segments] == ["小明", "小華"]


def test_detect_format_from_pasted_content():
    assert detect_format(SRT) == "srt" and detect_format(VTT) == "vtt" and detect_format("hello") == "txt"
    assert detect_format("hello", "x.srt") == "srt"


def test_bom_and_decode_errors():
    assert decode_bytes("\ufeff你好".encode("utf-8")) == "你好"
    with pytest.raises(TranscriptDecodeError):
        decode_bytes("你好".encode("big5"))


@pytest.mark.parametrize("text", ["", "   \n\n  ", "WEBVTT\n\n"])
def test_empty_inputs(text):
    with pytest.raises(TranscriptEmpty):
        parse_transcript(text, "x.vtt" if text.startswith("WEBVTT") else None)
