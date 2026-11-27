import { useEffect, useState, type CSSProperties } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { BrandMark, IconMenu, IconX } from "./components/icons";
import { getSlotItems } from "./slots";

/** 聲波條高度（%）：用兩個正弦疊出像說話一樣的包絡，固定算好，不隨機（畫面穩定、測試可預期）。 */
const WAVE = Array.from({ length: 140 }, (_, i) => Math.round(14 + 76 * Math.abs(Math.sin(i * 0.41) * Math.sin(i * 0.093 + 1.1))));

/** 主要動作（新增會議）的路徑：導覽列用主按鈕呈現。其他連結（含模組新增的）為一般文字連結。 */
const PRIMARY_ACTION_PATH = "/new";

/**
 * 導覽列與路由都來自槽位（nav.links、routes，K8）；基線的項目在 baseline.ts 登記。
 *
 * 版面：頂部導覽（目前只有少數頁面，不用側欄，避免佔掉畫面）。品牌在 <nav> 之外；
 * 頁面上只能有一個 <nav>，裡面的連結就是槽位登記的連結（App.test、zeroMod.test 驗證）。
 * 窄螢幕：連結收進「選單」按鈕，換頁後自動收起。
 */
export default function App() {
  const links = getSlotItems("nav.links");
  const routes = getSlotItems("routes");
  const { pathname } = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  useEffect(() => setMenuOpen(false), [pathname]);

  return (
    <div className="min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-white focus:px-3 focus:py-2 focus:text-sm focus:shadow-pop">
        跳到主要內容
      </a>
      <header className="relative bg-primary text-white">
        {/* 聲波：只是裝飾。整個頁面唯一的進場動畫，演一次 */}
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 flex items-end justify-between overflow-hidden px-2">
          {WAVE.map((h, i) => <span key={i} className="wave-bar" style={{ "--h": h, animationDelay: `${i * 7}ms` } as CSSProperties} />)}
        </div>
        <div className="relative mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:h-[4.5rem] sm:px-6">
          <Link to="/" className="flex items-center gap-3 rounded-lg" aria-label="AI Meeting Records 首頁">
            <BrandMark className="h-9 w-9" />
            <span className="font-display text-[17px] font-extrabold tracking-tight text-white">AI Meeting Records</span>
          </Link>

          <button type="button" className="inline-flex h-10 w-10 items-center justify-center rounded-lg text-white hover:bg-white/15 sm:hidden" aria-expanded={menuOpen} aria-controls="primary-nav"
            aria-label={menuOpen ? "關閉選單" : "開啟選單"} onClick={() => setMenuOpen((v) => !v)}>
            {menuOpen ? <IconX className="h-5 w-5" /> : <IconMenu className="h-5 w-5" />}
          </button>

          <nav id="primary-nav" aria-label="主要導覽"
            className={`${menuOpen ? "flex" : "hidden"} absolute inset-x-0 top-full z-30 flex-col gap-1 border-b-2 border-ink bg-primary p-3 sm:static sm:flex sm:flex-row sm:items-center sm:gap-1 sm:border-0 sm:bg-transparent sm:p-0`}>
            {links.map((l) =>
              l.to === PRIMARY_ACTION_PATH ? (
                <NavLink key={l.id} to={l.to} className="btn-marker sm:ml-3">{l.label}</NavLink>
              ) : (
                <NavLink key={l.id} to={l.to} end={l.to === "/"}
                  className={({ isActive }) =>
                    `flex h-10 items-center rounded-lg px-3 text-sm font-semibold transition-colors sm:h-9 ${isActive ? "bg-white/20 text-white" : "text-white/80 hover:bg-white/10 hover:text-white"}`}>
                  {l.label}
                </NavLink>
              ))}
          </nav>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
        <Routes>
          {routes.map((r) => {
            const Page = r.component;
            return <Route key={r.id} path={r.path} element={<Page />} />;
          })}
          <Route path="*" element={<p className="py-16 text-center text-ink-soft">找不到頁面</p>} />
        </Routes>
      </main>
    </div>
  );
}
