/** @type {import('tailwindcss').Config} */
/**
 * 視覺重塑「錄音室」：群青藍（錄音燈）＋螢光筆黃（標記、來源、重點）＋偏紫的墨色。
 * token 名稱（canvas、ink、line、primary、steel、ok/warn/bad/proc）沿用，數值全部重新定義，
 * 所以所有元件自動跟上；元件層的共用 class（.btn、.field、.check…）在 src/index.css。
 * 色彩語意：群青＝動作與選取；螢光筆黃＝「這裡有來源／請看這裡」；珊瑚紅＝錄音中與失敗。
 */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#F1F0FA",
        ink: { DEFAULT: "#15133A", soft: "#57557F", faint: "#7F7DA6" },
        line: { DEFAULT: "#DDDBF0", strong: "#B7B4DC" },
        primary: { DEFAULT: "#2E25D4", hover: "#231BB0" },
        marker: { DEFAULT: "#FFD42E", soft: "#FFF0A6" },
        // 群青色階：資訊強調（來源標籤、焦點環、選取）
        steel: {
          50: "#F5F4FF", 100: "#E9E7FF", 200: "#D2CFFF", 300: "#AEA9FA", 400: "#837CF2",
          500: "#5E55E8", 600: "#3F34DB", 700: "#3027B8", 800: "#241D8F",
        },
        // 狀態色：文字色與底色對比 ≥ 4.5:1
        ok: { bg: "#E2F6EC", border: "#AEE2C8", text: "#0B6B4D", dot: "#12A06F" },
        warn: { bg: "#FFF3C9", border: "#F0D46E", text: "#7A5200", dot: "#E0A100" },
        bad: { bg: "#FFE9E4", border: "#FFBFB4", text: "#A2251A", dot: "#F0452F" },
        proc: { bg: "#E9E7FF", border: "#CFCBFF", text: "#2A21B0", dot: "#5E55E8" },
        // 「來源句標亮」專用。測試以 class 名 bg-yellow-100 判斷標亮狀態，沿用 class 名，色值換成螢光筆黃。
        yellow: { 100: "#FFEB85" },
      },
      borderColor: { DEFAULT: "#DDDBF0" },
      fontFamily: {
        sans: [
          "Hanken Grotesk", "Noto Sans TC", "system-ui", "-apple-system", "BlinkMacSystemFont", "Segoe UI",
          "PingFang TC", "Microsoft JhengHei", "Helvetica Neue", "Arial", "sans-serif",
        ],
        display: [
          "Bricolage Grotesque", "Noto Sans TC", "system-ui", "PingFang TC", "Microsoft JhengHei", "sans-serif",
        ],
      },
      boxShadow: {
        raised: "0 1px 0 rgba(21, 19, 58, 0.05)",
        pop: "0 28px 56px -18px rgba(21, 19, 58, 0.55)",
        press: "2px 2px 0 #15133A",
        "press-lg": "3px 3px 0 #15133A",
      },
      keyframes: {
        softpulse: { "0%, 100%": { opacity: "1" }, "50%": { opacity: "0.4" } },
        // 進場只演一次：聲波條由下往上長出
        wave: { from: { transform: "scaleY(0.08)" }, to: { transform: "scaleY(1)" } },
        "wave-x": { from: { transform: "scaleX(0.05)" }, to: { transform: "scaleX(1)" } },
      },
      animation: {
        softpulse: "softpulse 1.8s ease-in-out infinite",
        wave: "wave 900ms cubic-bezier(0.2, 0.9, 0.25, 1) both",
        "wave-x": "wave-x 900ms cubic-bezier(0.2, 0.9, 0.25, 1) both",
      },
    },
  },
  plugins: [],
};
