import type { ReactNode, SVGProps } from 'react';

export type IconName = 'grid' | 'book' | 'chart' | 'user' | 'spark' | 'arrow' | 'check' | 'clock' | 'leaf' | 'menu'
  | 'pen' | 'ear' | 'mic' | 'play' | 'stop' | 'words' | 'rules' | 'compass' | 'chat' | 'gear' | 'flag';

const paths: Record<IconName, ReactNode> = {
  grid: <><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></>,
  book: <><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21z"/><path d="M4 5.5v15M8 7h8M8 11h7"/></>,
  chart: <><path d="M4 19V5M4 19h17"/><path d="m7 15 4-4 3 2 6-7"/></>,
  user: <><circle cx="12" cy="8" r="3.5"/><path d="M5 21a7 7 0 0 1 14 0"/></>,
  spark: <><path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="m19 16 .8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/></>,
  arrow: <><path d="M5 12h14M13 6l6 6-6 6"/></>,
  check: <path d="m5 12 4 4L19 6"/>,
  clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
  leaf: <><path d="M20 4c-8 0-14 3-14 10a6 6 0 0 0 6 6c7 0 8-8 8-16Z"/><path d="M4 21c2-5 6-8 12-11"/></>,
  menu: <><path d="M4 6h16M4 12h16M4 18h16"/></>,
  pen: <><path d="m4 20 4-1 11-11-3-3L5 16z"/><path d="m13 7 3 3"/></>,
  ear: <><path d="M6 10a6 6 0 0 1 12 0c0 3-2 4-3 6s-1 5-4 5"/><path d="M9.5 10.5a2.5 2.5 0 0 1 5 0c0 1.5-1.5 2-1.5 3.5"/></>,
  mic: <><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3M9 21h6"/></>,
  play: <path d="M7 5v14l12-7z"/>,
  stop: <rect x="6" y="6" width="12" height="12" rx="2"/>,
  words: <><path d="M4 7h16M4 12h10M4 17h13"/></>,
  rules: <><path d="M5 4h14v16H5z"/><path d="M8 9h8M8 13h8M8 17h5"/></>,
  compass: <><circle cx="12" cy="12" r="9"/><path d="m15 9-2 6-4 2 2-6z"/></>,
  chat: <><path d="M4 5h16v11H9l-5 4z"/><path d="M8 9h8M8 12h5"/></>,
  gear: <><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2"/></>,
  flag: <><path d="M5 21V4"/><path d="M5 4h12l-2 4 2 4H5"/></>,
};

interface IconProps extends SVGProps<SVGSVGElement> { name: IconName; size?: number }

export function Icon({ name, size = 20, ...props }: IconProps) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}>{paths[name]}</svg>;
}
