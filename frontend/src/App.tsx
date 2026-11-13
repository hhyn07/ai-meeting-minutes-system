import { Link, Route, Routes } from "react-router-dom";
import MeetingList from "./pages/MeetingList";
import MeetingResult from "./pages/MeetingResult";
import NewMeeting from "./pages/NewMeeting";

export default function App() {
  return (
    <div className="min-h-screen">
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-4xl items-center justify-between px-4 py-3">
          <Link to="/" className="text-lg font-semibold text-indigo-700">
            AI 會議記錄系統
          </Link>
          <nav className="flex gap-4 text-sm text-slate-500">
            <Link to="/" className="hover:text-indigo-700">會議列表</Link>
            <Link to="/new" className="hover:text-indigo-700">新增會議</Link>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-4xl px-4 py-6">
        <Routes>
          <Route path="/" element={<MeetingList />} />
          <Route path="/new" element={<NewMeeting />} />
          <Route path="/meetings/:id" element={<MeetingResult />} />
          <Route path="*" element={<p className="py-10 text-center text-slate-500">找不到頁面</p>} />
        </Routes>
      </main>
    </div>
  );
}
