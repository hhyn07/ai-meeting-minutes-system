/** 參與者標籤輸入：對外仍是逗號分隔字串（送出格式與 v0.3 相同）。 */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";
import ParticipantsField, { parseNames } from "./ParticipantsField";

afterEach(cleanup);

function Harness({ initial = "" }: { initial?: string }) {
  const [v, setV] = useState(initial);
  return (
    <>
      <ParticipantsField value={v} onChange={setV} />
      <output data-testid="raw">{v}</output>
    </>
  );
}
const raw = () => screen.getByTestId("raw").textContent;
const input = () => screen.getByRole("textbox") as HTMLInputElement;

describe("parseNames", () => {
  it("半形與全形逗號都能分隔，去掉空白與空項目", () => {
    expect(parseNames("小明, 小華，阿傑 ,")).toEqual(["小明", "小華", "阿傑"]);
    expect(parseNames("")).toEqual([]);
    expect(parseNames(" , ，")).toEqual([]);
  });
});

describe("ParticipantsField", () => {
  it("輸入逗號後，前面的名字變成標籤，輸入框清空", () => {
    render(<Harness />);
    fireEvent.change(input(), { target: { value: "小明，" } });
    expect(screen.getByRole("button", { name: "移除 小明" })).toBeTruthy();
    expect(input().value).toBe("");
    expect(parseNames(raw() ?? "")).toEqual(["小明"]);
  });

  it("有草稿時 Enter 是「加入標籤」，並阻止送出表單", () => {
    render(<Harness />);
    fireEvent.change(input(), { target: { value: "小華" } });
    const notPrevented = fireEvent.keyDown(input(), { key: "Enter" });
    expect(notPrevented).toBe(false);                                   // 已呼叫 preventDefault
    expect(screen.getByRole("button", { name: "移除 小華" })).toBeTruthy();
  });

  it("沒有草稿時 Enter 不攔截（讓表單照常送出）", () => {
    render(<Harness initial="小明, " />);
    expect(fireEvent.keyDown(input(), { key: "Enter" })).toBe(true);
  });

  it("草稿為空時 Backspace：退回上一個名字繼續編輯", () => {
    render(<Harness initial="小明, 小華, " />);
    fireEvent.keyDown(input(), { key: "Backspace" });
    expect(input().value).toBe("小華");
    expect(screen.queryByRole("button", { name: "移除 小華" })).toBeNull();
    expect(screen.getByRole("button", { name: "移除 小明" })).toBeTruthy();
  });

  it("移除標籤", () => {
    render(<Harness initial="小明, 小華, " />);
    fireEvent.click(screen.getByRole("button", { name: "移除 小明" }));
    expect(parseNames(raw() ?? "")).toEqual(["小華"]);
  });

  it("離開輸入框時，沒按逗號的草稿也會變成標籤（不會漏掉）", () => {
    render(<Harness />);
    fireEvent.change(input(), { target: { value: "阿傑" } });
    fireEvent.blur(input());
    expect(screen.getByRole("button", { name: "移除 阿傑" })).toBeTruthy();
  });

  it("超過 20 人時顯示提示，計數包含尚未變成標籤的草稿", () => {
    const names = Array.from({ length: 21 }, (_, i) => `人${i + 1}`).join(", ");
    render(<Harness initial={names} />);
    expect(screen.getByText(/超過 20 人上限/)).toBeTruthy();
    expect(screen.getByText("21/20")).toBeTruthy();
  });
});
