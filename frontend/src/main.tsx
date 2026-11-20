import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { registerBaseline } from "./baseline";
import { loadModules } from "./modules";
import "./index.css";

async function start() {
  registerBaseline();      // 基線畫面的槽位登記（一定先做，不受模組影響）
  await loadModules();     // src/modules/*/index.ts 自動載入（K8）
  ReactDOM.createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </React.StrictMode>,
  );
}

void start();
