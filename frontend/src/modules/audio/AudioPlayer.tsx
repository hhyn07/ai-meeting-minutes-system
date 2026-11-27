/**
 * M03 音檔播放器（槽位 result.topbar，UI 重構起位於標題列下方）。捲動時黏在畫面頂端；手機寬度縮成精簡列（只留播放／暫停、時間、進度）。
 *
 * - 提供 ResultContext.seek(sec)（經 setSeeker）：從某秒開始播放。來源標籤與逐字稿句子的跳轉都經由它。
 * - 播放時把「目前播到哪一句」發布到 playback store，並以最多每秒一次的頻率更新 ResultContext.currentSec。
 * - 進度條是原生 <input type="range">，播放／暫停、倒退／快轉都是 <button>，鍵盤可直接操作。
 * - 拖曳進度條時瀏覽器會對 /api/meetings/{id}/audio 送 Range 請求（後端回 206）。
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { IconPause, IconPlay, IconSkipBack, IconSkipForward } from "../../components/icons";
import { fmtTs } from "../../format";
import { useResult } from "../../result/ResultContext";
import type { MeetingProps } from "../../slots";
import { audioUrl } from "./api";
import { CONTEXT_INTERVAL_MS, PUBLISH_INTERVAL_MS, activeIndex, clampSec, playback } from "./playback";

const RATES = [0.75, 1, 1.25, 1.5, 2];
const SKIP_SEC = 10;
const LOAD_FAILED = "音檔載入失敗，可能已被刪除或伺服器暫時無法使用。";
const AUTOPLAY_BLOCKED = "瀏覽器阻擋了自動播放，請按播放鍵。";

// 注意：播放鈕的 class 不可含 "hidden"（AudioPlayer.test 以此確認手機版仍看得到它）
const skipBtn = "btn-icon h-9 w-9 rounded-full !text-white/75 hover:!bg-white/15 hover:!text-white";
const playBtn = "inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-marker text-ink transition-transform hover:scale-105 active:scale-95";

export default function AudioPlayer({ meeting }: MeetingProps) {
  const { setCurrentSec, setSeeker } = useResult();
  const audioRef = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [pos, setPos] = useState(0);
  const [dur, setDur] = useState(meeting.duration_sec ?? 0);
  const [rate, setRate] = useState(1);
  const [message, setMessage] = useState<string | null>(null);

  // 最新值放在 ref：事件處理函式與註冊給 ResultContext 的 seek 都不必因為輪詢更新而重新建立
  const segmentsRef = useRef(meeting.has_timestamps ? meeting.transcript : []);
  segmentsRef.current = meeting.has_timestamps ? meeting.transcript : [];
  const durRef = useRef(dur);
  durRef.current = dur;
  const setCurrentSecRef = useRef(setCurrentSec);
  setCurrentSecRef.current = setCurrentSec;
  const setSeekerRef = useRef(setSeeker);
  setSeekerRef.current = setSeeker;
  const pendingSeek = useRef<number | null>(null);   // 中繼資料還沒載入時的跳轉目標
  const lastPublish = useRef(-Infinity);
  const lastContext = useRef(-Infinity);

  /** 發布目前位置。force＝跳轉、暫停、結束時立刻發布；否則限制頻率。 */
  const publish = useCallback((sec: number, force = false) => {
    const now = performance.now();
    if (!force && now - lastPublish.current < PUBLISH_INTERVAL_MS) return;
    lastPublish.current = now;
    playback.setActive(activeIndex(segmentsRef.current, sec));
    if (force || now - lastContext.current >= CONTEXT_INTERVAL_MS) {
      lastContext.current = now;
      setCurrentSecRef.current(sec);
    }
  }, []);

  /** 移動播放位置（不改變播放／暫停）。 */
  const moveTo = useCallback((sec: number) => {
    const a = audioRef.current;
    if (!a) return;
    const t = clampSec(sec, durRef.current);
    if (a.readyState === 0) pendingSeek.current = t;
    else a.currentTime = t;
    setPos(t);
    publish(t, true);
  }, [publish]);

  const start = useCallback((a: HTMLAudioElement) => {
    const blocked = (e: unknown) => {
      if (e instanceof DOMException && e.name === "AbortError") return;   // 又被別的跳轉打斷：不是錯誤
      setMessage(AUTOPLAY_BLOCKED);
    };
    try {
      a.play()?.catch(blocked);
    } catch (e) {
      blocked(e);
    }
  }, []);

  /** 跳到某秒並開始播放（ResultContext.seek）。 */
  const seekAndPlay = useCallback((sec: number) => {
    const a = audioRef.current;
    if (!a) return;
    setMessage(null);
    moveTo(sec);
    start(a);
  }, [moveTo, start]);

  useEffect(() => {
    const a = audioRef.current;
    setSeekerRef.current(seekAndPlay);
    return () => {
      setSeekerRef.current(null);
      a?.pause();
      playback.reset();
    };
  }, [seekAndPlay]);

  useEffect(() => {
    if (audioRef.current) audioRef.current.playbackRate = rate;
  }, [rate]);

  const syncDuration = (a: HTMLAudioElement) => {
    // MediaRecorder 錄的 webm 常常沒有長度（Infinity）：改用後端量到的長度
    setDur(Number.isFinite(a.duration) && a.duration > 0 ? a.duration : meeting.duration_sec ?? 0);
  };

  const onToggle = () => {
    const a = audioRef.current;
    if (!a) return;
    setMessage(null);
    if (a.paused) start(a);
    else a.pause();
  };

  const timeText = `${fmtTs(pos)} / ${fmtTs(dur)}`;

  return (
    <div role="region" aria-label="音檔播放器"
      className="sticky top-3 z-20 rounded-2xl border-[1.5px] border-ink bg-ink px-3 py-2.5 text-white shadow-pop sm:px-4">
      <audio
        ref={audioRef}
        src={audioUrl(meeting.id)}
        preload="metadata"
        onLoadedMetadata={(e) => {
          const a = e.currentTarget;
          syncDuration(a);
          if (pendingSeek.current !== null) {
            a.currentTime = clampSec(pendingSeek.current, Number.isFinite(a.duration) ? a.duration : 0);
            pendingSeek.current = null;
          }
        }}
        onDurationChange={(e) => syncDuration(e.currentTarget)}
        onTimeUpdate={(e) => {
          const t = e.currentTarget.currentTime;
          setPos(t);
          publish(t);
        }}
        onSeeked={(e) => publish(e.currentTarget.currentTime, true)}
        onPlay={() => { setPlaying(true); playback.setPlaying(true); }}
        onPause={(e) => { setPlaying(false); playback.setPlaying(false); publish(e.currentTarget.currentTime, true); }}
        onEnded={(e) => { setPlaying(false); playback.setPlaying(false); publish(e.currentTarget.currentTime, true); }}
        onError={() => { setPlaying(false); playback.setPlaying(false); setMessage(LOAD_FAILED); }}
      />
      <div className="flex items-center gap-2 sm:gap-3">
        <button type="button" className={`${skipBtn} hidden sm:inline-flex`} aria-label={`倒退 ${SKIP_SEC} 秒`} title={`倒退 ${SKIP_SEC} 秒`}
          onClick={() => moveTo(pos - SKIP_SEC)}><IconSkipBack className="h-[18px] w-[18px]" /></button>
        <button type="button" className={playBtn} aria-label={playing ? "暫停" : "播放"} onClick={onToggle}>
          {playing ? <IconPause className="h-4 w-4" /> : <IconPlay className="ml-0.5 h-4 w-4" />}
        </button>
        <button type="button" className={`${skipBtn} hidden sm:inline-flex`} aria-label={`快轉 ${SKIP_SEC} 秒`} title={`快轉 ${SKIP_SEC} 秒`}
          onClick={() => moveTo(pos + SKIP_SEC)}><IconSkipForward className="h-[18px] w-[18px]" /></button>
        <span className="w-[5.75rem] shrink-0 text-center text-xs font-semibold tabular-nums text-white/75" aria-hidden="true">{timeText}</span>
        <input type="range" aria-label="播放進度" aria-valuetext={`${fmtTs(pos)}，共 ${fmtTs(dur)}`}
          className="h-1.5 min-w-0 flex-1 cursor-pointer accent-marker" min={0} max={dur > 0 ? dur : 0} step={0.1}
          value={Math.min(pos, dur > 0 ? dur : 0)} disabled={!(dur > 0)}
          onChange={(e) => moveTo(Number(e.target.value))} />
        <select aria-label="播放速度" value={rate} onChange={(e) => setRate(Number(e.target.value))}
          className="field field-sm hidden w-auto py-1 text-xs sm:block">
          {RATES.map((r) => <option key={r} value={r}>{r}×</option>)}
        </select>
      </div>
      {message && (
        <p className="mt-2 flex flex-wrap items-center gap-2 text-xs text-marker" role="alert">
          {message}
          {message === LOAD_FAILED && (
            <button type="button" className="underline"
              onClick={() => { setMessage(null); audioRef.current?.load(); }}>重新載入</button>
          )}
        </p>
      )}
    </div>
  );
}
