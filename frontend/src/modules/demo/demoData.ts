/**
 * M06 示範資料（Mock 模式用）：**逐字複製** backend/app/demo/demo_meeting.json。
 *
 * 前端不能在建置時讀後端的檔案（frontend 的 Docker 建置內容只有 frontend/），所以內嵌一份。兩份必須一致，
 * 由後端測試 backend/tests/test_demo.py::test_frontend_demo_data_matches_the_backend_fixture 比對
 * （解析下面 DEMO_RAW 的 JSON 與後端檔案是否完全相同）。更新時：改後端的 JSON，再把整份貼到這裡。
 * 內容為團隊自編，不是任何真實會議。
 */

export interface DemoRaw {
  _note: string;
  title: string;
  participants: string[];
  template: string;
  audio: string;
  duration_sec: number;
  transcript: Array<{ speaker: string; start: number; end: number; text: string }>;
  summary: {
    overview: string;
    key_points: Array<{ text: string; source_idx: number | null }>;
    open_questions: Array<{ text: string; source_idx: number | null }>;
    action_items: Array<{
      owner: string; task: string; due: string | null; due_in_days?: number; source_idx: number | null; is_done?: boolean;
    }>;
    decisions: Array<{ content: string; source_idx: number | null }>;
  };
}

// BEGIN_DEMO_RAW
export const DEMO_RAW: DemoRaw = {
  "_note": "M06 示範會議的內建資料（services/demo.py 載入）。團隊自編，不是任何真實會議：人名、社團、場地與數字都是虛構。音檔 demo.mp3 是自編的合成短曲（不是語音），由 scripts/make_demo_audio.py 產生，只用來試用播放器與來源跳轉。summary 裡各清單的 source_idx 指向 transcript 的句編號（從 0 起算）；source_sec 不寫在這裡，載入時由伺服器依該句 start 回填（K5）。due_in_days＝距離會議日 N 天，載入時換算成 due_date（K1），所以示範會議不論哪天載入，期限都是相對於當天。刻意放進去的情境：一條待辦來源未確認（source_idx 為 null）、一條已完成、兩條有期限；待確認事項 4 項；每個欄位的涵蓋範圍由 tests/test_demo.py 的 test_contract_demo_fixture 把關。",
  "title": "社團成果展籌備會",
  "participants": [
    "小美",
    "小明",
    "小華",
    "阿傑"
  ],
  "template": "general",
  "audio": "demo.mp3",
  "duration_sec": 58.4,
  "transcript": [
    {
      "speaker": "小美",
      "start": 0.2,
      "end": 1.6,
      "text": "好，我們開始吧，今天要討論成果展的籌備進度。"
    },
    {
      "speaker": "小美",
      "start": 1.7,
      "end": 2.7,
      "text": "先確認一下，今天四個人都到齊了。"
    },
    {
      "speaker": "小明",
      "start": 2.8,
      "end": 3.6,
      "text": "到了，我先報告場地的部分。"
    },
    {
      "speaker": "小明",
      "start": 3.7,
      "end": 5.2,
      "text": "我問過學務處，學生活動中心一樓大廳十二月初有空。"
    },
    {
      "speaker": "小華",
      "start": 5.3,
      "end": 6.6,
      "text": "大廳的人流比社辦多，展出效果應該比較好。"
    },
    {
      "speaker": "小明",
      "start": 6.7,
      "end": 7.9,
      "text": "對，而且有現成的展示桌，不用另外租。"
    },
    {
      "speaker": "小美",
      "start": 8.0,
      "end": 9.1,
      "text": "那大家覺得場地就用活動中心大廳嗎？"
    },
    {
      "speaker": "阿傑",
      "start": 9.2,
      "end": 10.0,
      "text": "我贊成，舞台區也比較大。"
    },
    {
      "speaker": "小華",
      "start": 10.1,
      "end": 10.4,
      "text": "我也同意。"
    },
    {
      "speaker": "小美",
      "start": 10.5,
      "end": 11.7,
      "text": "好，場地決定用學生活動中心一樓大廳。"
    },
    {
      "speaker": "小明",
      "start": 11.8,
      "end": 13.2,
      "text": "申請表要先填寫，三天內要送出才趕得上審核。"
    },
    {
      "speaker": "小美",
      "start": 13.3,
      "end": 14.3,
      "text": "那申請表就麻煩小明，三天內送出。"
    },
    {
      "speaker": "小明",
      "start": 14.4,
      "end": 15.1,
      "text": "沒問題，我今晚就先填。"
    },
    {
      "speaker": "小美",
      "start": 15.2,
      "end": 16.4,
      "text": "接下來是宣傳，小華說一下海報的進度。"
    },
    {
      "speaker": "小華",
      "start": 16.5,
      "end": 17.7,
      "text": "海報還在構想，我想用社團的橘色當主色。"
    },
    {
      "speaker": "阿傑",
      "start": 17.8,
      "end": 18.6,
      "text": "橘色很醒目，我覺得不錯。"
    },
    {
      "speaker": "小美",
      "start": 18.7,
      "end": 19.9,
      "text": "那海報主色就統一用橘色，大家沒意見吧？"
    },
    {
      "speaker": "小華",
      "start": 20.0,
      "end": 21.2,
      "text": "沒有意見，我兩週內可以完成海報初稿。"
    },
    {
      "speaker": "小美",
      "start": 21.3,
      "end": 22.3,
      "text": "好，海報初稿請小華兩週內完成。"
    },
    {
      "speaker": "小美",
      "start": 22.4,
      "end": 23.3,
      "text": "阿傑，節目表那邊有什麼進展？"
    },
    {
      "speaker": "阿傑",
      "start": 23.4,
      "end": 24.6,
      "text": "目前有六組報名表演，但時間只夠排五組。"
    },
    {
      "speaker": "小明",
      "start": 24.7,
      "end": 26.0,
      "text": "每組十分鐘的話，加上換場大概要一個小時。"
    },
    {
      "speaker": "阿傑",
      "start": 26.1,
      "end": 27.3,
      "text": "對，所以我建議最多五組，每組十分鐘。"
    },
    {
      "speaker": "小美",
      "start": 27.4,
      "end": 29.0,
      "text": "那就限制五組表演，每組十分鐘，怎麼挑選再另外討論。"
    },
    {
      "speaker": "小華",
      "start": 29.1,
      "end": 29.9,
      "text": "是不是看報名順序或是投票？"
    },
    {
      "speaker": "阿傑",
      "start": 30.0,
      "end": 31.0,
      "text": "這個我再想想，下次會議再提出來。"
    },
    {
      "speaker": "小美",
      "start": 31.1,
      "end": 32.3,
      "text": "好，節目表的整理和確認時間就交給阿傑。"
    },
    {
      "speaker": "阿傑",
      "start": 32.4,
      "end": 33.4,
      "text": "沒問題，我會把各組的時間確認好。"
    },
    {
      "speaker": "小明",
      "start": 33.5,
      "end": 34.8,
      "text": "另外音響的部分，要用租的還是跟學務處借？"
    },
    {
      "speaker": "小華",
      "start": 34.9,
      "end": 36.4,
      "text": "學務處好像有借用的服務，但我不確定要不要收費。"
    },
    {
      "speaker": "阿傑",
      "start": 36.5,
      "end": 37.9,
      "text": "租借的話，一天大概要幾千塊，我還沒問報價。"
    },
    {
      "speaker": "小美",
      "start": 38.0,
      "end": 39.0,
      "text": "這個還沒有結論，等問清楚再決定。"
    },
    {
      "speaker": "小明",
      "start": 39.1,
      "end": 40.5,
      "text": "預算方面，社長說上限是八千，但也可能是一萬。"
    },
    {
      "speaker": "小美",
      "start": 40.6,
      "end": 41.8,
      "text": "預算上限還不確定，我們先照八千元規劃。"
    },
    {
      "speaker": "小華",
      "start": 41.9,
      "end": 42.8,
      "text": "那海報印刷的費用要先抓進去。"
    },
    {
      "speaker": "小明",
      "start": 42.9,
      "end": 44.0,
      "text": "印刷大概五百到八百元，我來估一下。"
    },
    {
      "speaker": "小美",
      "start": 44.1,
      "end": 45.5,
      "text": "還有一個問題，當天要不要開放校外人士進場？"
    },
    {
      "speaker": "小明",
      "start": 45.6,
      "end": 47.0,
      "text": "活動中心大廳是公共空間，可能要先問學務處。"
    },
    {
      "speaker": "小美",
      "start": 47.1,
      "end": 48.3,
      "text": "對，這個也還沒有答案，先列為待確認。"
    },
    {
      "speaker": "阿傑",
      "start": 48.4,
      "end": 49.6,
      "text": "當天需要麥克風，我們得算算每組要幾支。"
    },
    {
      "speaker": "小美",
      "start": 49.7,
      "end": 50.9,
      "text": "這個沒人認領，大家有空的話先統計一下。"
    },
    {
      "speaker": "小華",
      "start": 51.0,
      "end": 52.4,
      "text": "之前的照片和影片素材我已經放進共用資料夾了。"
    },
    {
      "speaker": "小美",
      "start": 52.5,
      "end": 53.7,
      "text": "謝謝，資料夾是我建的，大家都可以上傳。"
    },
    {
      "speaker": "小美",
      "start": 53.8,
      "end": 55.0,
      "text": "好，今天的決議和待辦我會整理成紀錄。"
    },
    {
      "speaker": "小美",
      "start": 55.1,
      "end": 56.5,
      "text": "下次會議再看場地申請的結果，今天就到這裡。"
    },
    {
      "speaker": "小華",
      "start": 56.6,
      "end": 57.2,
      "text": "謝謝大家，辛苦了。"
    }
  ],
  "summary": {
    "overview": "社團成果展籌備會：場地確定使用學生活動中心一樓大廳，海報以社團橘色為主色，節目表限制五組表演、每組十分鐘；音響的來源、預算上限（八千或一萬元）與是否開放校外人士進場仍待確認。小明三天內送出場地申請，小華兩週內完成海報初稿。",
    "key_points": [
      {
        "text": "場地以學生活動中心一樓大廳為主：人流比社辦多，且有現成的展示桌",
        "source_idx": 5
      },
      {
        "text": "共有六組報名表演，但時間只夠排五組",
        "source_idx": 20
      },
      {
        "text": "預算先照八千元規劃，海報印刷費要先預留",
        "source_idx": 33
      },
      {
        "text": "活動的照片與影片素材已集中放進共用資料夾",
        "source_idx": 41
      }
    ],
    "open_questions": [
      {
        "text": "音響要向學務處借用還是另外租借，費用與可行性都還沒確認",
        "source_idx": 31
      },
      {
        "text": "預算上限是八千元還是一萬元，需要再向社長確認",
        "source_idx": 32
      },
      {
        "text": "活動當天是否開放校外人士進場，需先詢問學務處",
        "source_idx": 36
      },
      {
        "text": "表演組別超過五組時，要用報名順序還是投票來挑選",
        "source_idx": 24
      }
    ],
    "action_items": [
      {
        "owner": "小明",
        "task": "填寫並送出學生活動中心大廳的場地申請表",
        "due": "三天內",
        "due_in_days": 3,
        "source_idx": 11
      },
      {
        "owner": "小華",
        "task": "完成海報初稿",
        "due": "兩週內",
        "due_in_days": 14,
        "source_idx": 18
      },
      {
        "owner": "阿傑",
        "task": "整理節目表並確認各組的表演時間",
        "due": null,
        "source_idx": 26
      },
      {
        "owner": "小明",
        "task": "估算海報印刷費用",
        "due": null,
        "source_idx": 35
      },
      {
        "owner": "未指定",
        "task": "統計各組表演需要的麥克風數量",
        "due": null,
        "source_idx": null
      },
      {
        "owner": "小美",
        "task": "建立成果展的共用雲端資料夾",
        "due": null,
        "source_idx": 42,
        "is_done": true
      }
    ],
    "decisions": [
      {
        "content": "成果展場地決定使用學生活動中心一樓大廳",
        "source_idx": 9
      },
      {
        "content": "海報主色統一使用社團的橘色",
        "source_idx": 16
      },
      {
        "content": "節目表限制為五組表演，每組十分鐘",
        "source_idx": 23
      }
    ]
  }
};
// END_DEMO_RAW
