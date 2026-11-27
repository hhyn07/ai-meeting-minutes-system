/** @type {import('tailwindcss').Config} */
/**
 * UI/UX 重構：設計 token（色彩、字體、陰影）。
 * 元件層的共用 class（.btn、.field、.check…）在 src/index.css 的 @layer components。
 * 設計說明見 docs/modules/UI-Redesign/README.md。
 */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#F5F6F8",
        ink: { DEFAULT: "#202833", soft: "#687586", faint: "#97A2AF" },
        line: { DEFAULT: "#E3E7EC", strong: "#CDD4DC" },
        primary: { DEFAULT: "#24364B", hover: "#1B293A" },
        // 低飽和藍灰：資訊強調（來源標籤、焦點環、選取）
        steel: {
          50: "#F2F5F8", 100: "#E6ECF2", 200: "#D0DAE5", 300: "#B0BFD0", 400: "#8598AE",
          500: "#657C95", 600: "#4A6179", 700: "#3A4F65", 800: "#2D3F52",
        },
        // 狀態色：全部柔和、低飽和；文字色與底色對比 ≥ 4.5:1
        ok: { bg: "#EBF4EF", border: "#CFE3D8", text: "#2C6649", dot: "#4C9A73" },
        warn: { bg: "#FBF4E3", border: "#EBD9AE", text: "#7F5311", dot: "#C28B2C" },
        bad: { bg: "#FAEEED", border: "#ECCBC8", text: "#9A3732", dot: "#C0554F" },
        proc: { bg: "#EAF0F7", border: "#CCDAEA", text: "#31537A", dot: "#5683B3" },
        // 「來源句標亮」專用色。測試以 class 名 bg-yellow-100 判斷標亮狀態（ResultPage.test、AudioPlayer.test），
        // 所以沿用此 class 名，把色值改成與調色盤協調的柔和琥珀。
        yellow: { 100: "#F7EDCB" },
      },
      borderColor: { DEFAULT: "#E3E7EC" },
      fontFamily: {
        sans: [
          "Inter", "Noto Sans TC", "system-ui", "-apple-system", "BlinkMacSystemFont", "Segoe UI",
          "PingFang TC", "Microsoft JhengHei", "Helvetica Neue", "Arial", "sans-serif",
        ],
      },
      boxShadow: {
        raised: "0 1px 2px rgba(32, 40, 51, 0.06), 0 1px 1px rgba(32, 40, 51, 0.04)",
        pop: "0 16px 40px -12px rgba(32, 40, 51, 0.32)",
      },
      keyframes: {
        softpulse: { "0%, 100%": { opacity: "1" }, "50%": { opacity: "0.4" } },
      },
      animation: { softpulse: "softpulse 1.8s ease-in-out infinite" },
    },
  },
  plugins: [],
};
