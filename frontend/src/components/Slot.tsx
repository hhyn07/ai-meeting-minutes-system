import { Component, type ErrorInfo, type ReactNode } from "react";
import { getSlotItems, type ComponentSlot, type SlotMap, type SlotName } from "../slots";

/** 放元件的槽位名稱（nav.links、routes、result.jumpHandlers 由專門的程式讀取，不用 <Slot>） */
export type ComponentSlotName = Exclude<SlotName, "nav.links" | "routes" | "result.jumpHandlers">;

type PropsOf<K extends ComponentSlotName> = SlotMap[K] extends ComponentSlot<infer P, infer _C> ? P : never;

/**
 * 依序渲染某個槽位登記的元件（K8）。每個元件各自包一層錯誤邊界：模組的元件出錯只會讓它自己消失，
 * 不會拖垮整頁（對應後端 K2「擴充點出錯不得拖垮主流程」）。
 *
 * props 同時作為 when(ctx) 的參數。
 */
export default function Slot<K extends ComponentSlotName>({ name, props }: { name: K; props: PropsOf<K> }) {
  const items = getSlotItems(name, props as never) as unknown as ComponentSlot<PropsOf<K>, unknown>[];
  return (
    <>
      {items.map((it) => {
        const C = it.component;
        return (
          <SlotBoundary key={it.id} slot={name} id={it.id}>
            <C {...(props as PropsOf<K> & JSX.IntrinsicAttributes)} />
          </SlotBoundary>
        );
      })}
    </>
  );
}

class SlotBoundary extends Component<{ slot: string; id: string; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(`槽位 ${this.props.slot} 的元件 "${this.props.id}" 發生錯誤，已略過`, error, info.componentStack);
  }

  render() {
    return this.state.failed ? null : this.props.children;
  }
}
