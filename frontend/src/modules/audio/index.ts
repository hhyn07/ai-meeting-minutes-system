/**
 * M03 音檔串流與播放器・來源跳轉（前端部分）。只登記，不修改任何共用檔。
 *
 * | 槽位 | id（order／priority） | 說明 |
 * |---|---|---|
 * | result.topbar | audioPlayer（100） | 有音檔（audio_available）時固定在頁面頂端 |
 * | result.jumpHandlers | audioSeek（200） | 基線處理器（100）先切分頁並標亮，再從該句 start_sec 播放 |
 * | result.transcript.row | row（100，priority 10） | 可播放時覆蓋基線句列：播放中底色、點擊跳轉播放 |
 * | result.transcript.toolbar | followToggle（200） | 跟隨播放位置（使用者捲動後 5 秒內不自動捲動） |
 *
 * 移除這個資料夾後，系統回到只定位、不播放的基線行為。
 */
import { registerSlot } from "../../slots";
import AudioPlayer from "./AudioPlayer";
import FollowToggle from "./FollowToggle";
import PlayableRow from "./PlayableRow";
import { isPlayable } from "./playback";
import { audioSeekHandler } from "./seekHandler";

registerSlot("result.topbar", {
  id: "audioPlayer",
  order: 100,
  component: AudioPlayer,
  when: ({ meeting }) => meeting.audio_available,
});

registerSlot("result.jumpHandlers", { id: "audioSeek", order: 200, handle: audioSeekHandler });

registerSlot("result.transcript.row", {
  id: "row",
  order: 100,
  priority: 10,
  component: PlayableRow,
  when: ({ meeting }) => isPlayable(meeting),
});

registerSlot("result.transcript.toolbar", {
  id: "followToggle",
  order: 200,
  component: FollowToggle,
  when: ({ meeting }) => isPlayable(meeting),
});
