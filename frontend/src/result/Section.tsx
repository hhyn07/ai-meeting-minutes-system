import type { ReactNode } from "react";

/** 結果頁的區塊外框。模組的區塊（result.summary.sections）也用它，外觀才會一致。 */
export default function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border bg-white p-5">
      <h2 className="mb-3 text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}
