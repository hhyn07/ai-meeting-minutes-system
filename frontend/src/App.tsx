import { Link, Route, Routes } from "react-router-dom";
import { getSlotItems } from "./slots";

/** 導覽列與路由都來自槽位（nav.links、routes，K8）；基線的項目在 baseline.ts 登記。 */
export default function App() {
  const links = getSlotItems("nav.links");
  const routes = getSlotItems("routes");
  return (
    <div className="min-h-screen">
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-4xl items-center justify-between px-4 py-3">
          <Link to="/" className="text-lg font-semibold text-indigo-700">
            AI 會議記錄系統
          </Link>
          <nav className="flex gap-4 text-sm text-slate-500">
            {links.map((l) => (
              <Link key={l.id} to={l.to} className="hover:text-indigo-700">{l.label}</Link>
            ))}
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-4xl px-4 py-6">
        <Routes>
          {routes.map((r) => {
            const Page = r.component;
            return <Route key={r.id} path={r.path} element={<Page />} />;
          })}
          <Route path="*" element={<p className="py-10 text-center text-slate-500">找不到頁面</p>} />
        </Routes>
      </main>
    </div>
  );
}
