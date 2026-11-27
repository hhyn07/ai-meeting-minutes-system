import { useId, useRef } from "react";
import { IconX } from "./icons";

export const MAX_PARTICIPANTS = 20;
const SEP = /[,，]/;

/** 逗號（半形或全形）分隔的字串 → 名單。與 v0.3 的解析規則相同。 */
export function parseNames(raw: string): string[] {
  return raw.split(SEP).map((s) => s.trim()).filter(Boolean);
}

const build = (chips: string[], draft: string) => (chips.length ? `${chips.join(", ")}, ${draft}` : draft);

/**
 * 參與者輸入：輸入姓名後按逗號或 Enter 變成標籤；Backspace 可退回編輯上一個。
 * 對外仍是「逗號分隔的字串」（value／onChange），所以表單送出的格式與 v0.3 完全相同；
 * 還沒按逗號的最後一個名字（草稿）也算在字串裡，直接按「送出」不會漏掉。
 */
export default function ParticipantsField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const parts = value.split(SEP);
  const draft = parts[parts.length - 1].trimStart();
  const chips = parts.slice(0, -1).map((s) => s.trim()).filter(Boolean);
  const count = parseNames(value).length;
  const over = count > MAX_PARTICIPANTS;

  const onText = (t: string) => {
    if (!SEP.test(t)) return onChange(build(chips, t));
    const segs = t.split(SEP);
    const done = segs.slice(0, -1).map((s) => s.trim()).filter(Boolean);
    onChange(build([...chips, ...done], segs[segs.length - 1].trimStart()));
  };

  return (
    <div>
      <div className="flex items-baseline justify-between">
        <label htmlFor={id} className="label">參與者<span className="ml-1.5 font-normal text-ink-soft">選填</span></label>
        <span className={`mb-1.5 text-xs tabular-nums ${over ? "font-medium text-bad-text" : "text-ink-soft"}`}>{count}/{MAX_PARTICIPANTS}</span>
      </div>
      <div onClick={() => input.current?.focus()}
        className={`flex min-h-[2.5rem] cursor-text flex-wrap items-center gap-1.5 rounded-md border bg-white px-2 py-1.5 transition-colors focus-within:border-steel-600 focus-within:ring-2 focus-within:ring-steel-600/20 ${over ? "border-bad-dot" : "border-line-strong hover:border-steel-400"}`}>
        {chips.map((name, i) => (
          <span key={`${name}-${i}`} className="inline-flex items-center gap-0.5 rounded-full border border-steel-200 bg-steel-50 py-0.5 pl-2.5 pr-1 text-sm text-steel-800">
            {name}
            <button type="button" aria-label={`移除 ${name}`} className="flex h-5 w-5 items-center justify-center rounded-full text-steel-600 hover:bg-steel-200"
              onClick={(e) => { e.stopPropagation(); onChange(build(chips.filter((_, j) => j !== i), draft)); }}>
              <IconX className="h-3 w-3" />
            </button>
          </span>
        ))}
        <input ref={input} id={id} value={draft} placeholder={chips.length ? "" : "例：小明，小華"}
          className="min-w-[8rem] flex-1 bg-transparent px-1 py-0.5 text-[15px] text-ink outline-none placeholder:text-ink-faint"
          onChange={(e) => onText(e.target.value)}
          onBlur={() => { if (draft.trim()) onChange(build([...chips, draft.trim()], "")); }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && draft.trim()) {
              e.preventDefault();                       // 有草稿時 Enter 是「加入標籤」，不是送出表單
              onChange(build([...chips, draft.trim()], ""));
            } else if (e.key === "Backspace" && draft === "" && chips.length > 0) {
              e.preventDefault();                       // 退回上一個名字繼續編輯
              onChange(build(chips.slice(0, -1), chips[chips.length - 1]));
            }
          }} />
      </div>
      <p className="hint mt-1.5">{over ? <span className="text-bad-text">目前 {count} 人，超過 {MAX_PARTICIPANTS} 人上限</span> : "以逗號或 Enter 分隔，最多 20 人"}</p>
    </div>
  );
}
