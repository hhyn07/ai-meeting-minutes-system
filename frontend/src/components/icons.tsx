/**
 * UI 重構 圖示：內嵌 SVG（stroke 風格、20×20），不引入圖示套件。一律 aria-hidden，
 * 按鈕的名稱由文字或 aria-label 提供，圖示本身不帶文字（避免影響無障礙名稱與測試的文字查詢）。
 */
import type { ReactNode, SVGProps } from "react";

type P = SVGProps<SVGSVGElement>;

function make(children: ReactNode, fill = false) {
  return function Icon({ className = "h-4 w-4 shrink-0", ...rest }: P) {
    return (
      <svg viewBox="0 0 20 20" fill={fill ? "currentColor" : "none"} stroke={fill ? "none" : "currentColor"} strokeWidth={1.6}
        strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false" className={className} {...rest}>
        {children}
      </svg>
    );
  };
}

export const IconUpload = make(<path d="M10 13V4M6.5 7.5L10 4l3.5 3.5M4 13.5V15a1.5 1.5 0 001.5 1.5h9A1.5 1.5 0 0016 15v-1.5" />);
export const IconMic = make(<><rect x="7.5" y="2.5" width="5" height="9" rx="2.5" /><path d="M4.5 9.5a5.5 5.5 0 0011 0M10 15v2.5" /></>);
export const IconFileText = make(<><path d="M5 2.5h6.5L15 6v10.5a1 1 0 01-1 1H5a1 1 0 01-1-1v-13a1 1 0 011-1z" /><path d="M11 2.5V6h4M7 10h6M7 13h6" /></>);
export const IconPlus = make(<path d="M10 4.5v11M4.5 10h11" />);
export const IconTrash = make(<path d="M4 6h12M8 6V4h4v2M6 6l.7 9.5a1 1 0 001 .9h4.6a1 1 0 001-.9L14 6M8.5 9v4.5M11.5 9v4.5" />);
export const IconPencil = make(<path d="M12.5 4.5l3 3M4 16l.7-3.3L13.5 3.9a1.4 1.4 0 012 0l.6.6a1.4 1.4 0 010 2L7.3 15.3 4 16z" />);
export const IconLock = make(<><rect x="4.5" y="9" width="11" height="7.5" rx="1.5" /><path d="M7 9V6.5a3 3 0 016 0V9" /></>);
export const IconDownload = make(<path d="M10 3.5v9M6.5 9L10 12.5 13.5 9M4 15.5h12" />);
export const IconCopy = make(<><rect x="7" y="7" width="9" height="9" rx="1.5" /><path d="M13 7V5a1.5 1.5 0 00-1.5-1.5H5A1.5 1.5 0 003.5 5v6.5A1.5 1.5 0 005 13h2" /></>);
export const IconCheck = make(<path d="M4.5 10.5l3.5 3.5 7.5-8" />);
export const IconX = make(<path d="M5 5l10 10M15 5L5 15" />);
export const IconAlert = make(<><path d="M10 3.5l7 12.5H3l7-12.5z" /><path d="M10 8.5v3.2M10 14v.01" /></>);
export const IconInfo = make(<><circle cx="10" cy="10" r="7" /><path d="M10 9v4.5M10 6.5v.01" /></>);
export const IconRefresh = make(<path d="M16 10a6 6 0 11-1.8-4.3M16 3.5v3.2h-3.2" />);
export const IconChevronLeft = make(<path d="M12 5l-5 5 5 5" />);
export const IconShield = make(<><path d="M10 2.8l5.5 2v4.6c0 3.4-2.3 6-5.5 7.3-3.2-1.3-5.5-3.9-5.5-7.3V4.8L10 2.8z" /><path d="M7.8 10l1.6 1.6 2.9-3.2" /></>);
export const IconMenu = make(<path d="M3.5 6h13M3.5 10h13M3.5 14h13" />);
export const IconFile = make(<><path d="M5 2.5h6.5L15 6v10.5a1 1 0 01-1 1H5a1 1 0 01-1-1v-13a1 1 0 011-1z" /><path d="M11 2.5V6h4" /></>);
export const IconSkipBack = make(<><path d="M5 7.5A6 6 0 1110 16" /><path d="M5 3.5v4h4" /></>);
export const IconSkipForward = make(<><path d="M15 7.5A6 6 0 1010 16" /><path d="M15 3.5v4h-4" /></>);
export const IconPlay = make(<path d="M7 4.8v10.4a.6.6 0 00.9.5l8.2-5.2a.6.6 0 000-1L7.9 4.3a.6.6 0 00-.9.5z" />, true);
export const IconPause = make(<><rect x="5.5" y="4.5" width="3.2" height="11" rx=".8" /><rect x="11.3" y="4.5" width="3.2" height="11" rx=".8" /></>, true);
export const IconStop = make(<rect x="5" y="5" width="10" height="10" rx="1.6" />, true);

/** 品牌標誌：螢光筆黃的方塊，左邊是聲波、右邊是文字行（錄音 → 文件）。 */
export function BrandMark({ className = "h-7 w-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 28 28" aria-hidden="true" focusable="false" className={className}>
      <rect width="28" height="28" rx="8" fill="#FFD42E" />
      <path d="M7.5 11.5v5M11 8v12M14.5 10.5v7" stroke="#15133A" strokeWidth="2" strokeLinecap="round" fill="none" />
      <path d="M18.5 10.5h3M18.5 14h3M18.5 17.5h3" stroke="#15133A" strokeOpacity=".7" strokeWidth="1.8" strokeLinecap="round" fill="none" />
    </svg>
  );
}
