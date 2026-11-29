'use client';
// A first-time picture of the two moves a Lulia bookmark asks for (🟧 Lulia Fill, 🟧 Lulia IXL). Chrome hides the
// bookmarks bar until it is asked to show it (Brian, 2026-11-29: "Always show bookmarks bar" is off by default), so the
// picture first shows the bar coming in with Ctrl+Shift+B, then the orange button dragged up onto it. Drawn here, so
// there is no video to load; it holds still on the finished picture for anyone who asks for less motion.
export default function BookmarkDragHint({ name, place = 'your gradebook' }) {
  return (
    <figure className="mb-2.5">
      <style>{`
        .bk-keys { animation: bkKeys 6.5s ease-in-out infinite; }
        .bk-bar { animation: bkBar 6.5s ease-in-out infinite; }
        .bk-bar-fill { animation: bkBarFill 6.5s ease-in-out infinite; }
        .bk-move { animation: bkDrag 6.5s ease-in-out infinite; }
        .bk-ghost { animation: bkGhost 6.5s ease-in-out infinite; }
        @keyframes bkKeys { 0%, 4% { opacity: 0; } 8%, 22% { opacity: 1; } 28%, 100% { opacity: 0; } }
        @keyframes bkBar { 0%, 16% { opacity: 0; } 24%, 92% { opacity: 1; } 100% { opacity: 0; } }
        @keyframes bkBarFill { 0%, 62% { fill: #FAFAFA; } 68%, 90% { fill: #FDEBE5; } 100% { fill: #FAFAFA; } }
        @keyframes bkDrag { 0%, 32% { transform: translate(0, 0); opacity: 1; } 62%, 90% { transform: translate(64px, -62px); opacity: 1; }
          96% { transform: translate(64px, -62px); opacity: 0; } 100% { transform: translate(0, 0); opacity: 0; } }
        @keyframes bkGhost { 0%, 32% { opacity: 0; } 40%, 90% { opacity: .35; } 100% { opacity: 0; } }
        @media (prefers-reduced-motion: reduce) {
          .bk-keys, .bk-ghost { animation: none; opacity: 0; }
          .bk-bar, .bk-bar-fill { animation: none; opacity: 1; }
          .bk-move { animation: none; transform: translate(64px, -62px); }
        }
      `}</style>
      <svg viewBox="0 0 340 150" className="w-full max-w-[380px] block" role="img"
        aria-label={`Press Ctrl+Shift+B to show the bookmarks bar under the address bar, then drag the orange ${name} button up onto it.`}>
        <rect x="2" y="2" width="336" height="146" rx="10" fill="white" stroke="#E5DCCF" />
        <rect x="3" y="3" width="334" height="18" rx="9" fill="#F3ECE2" />
        <rect x="12" y="7" width="74" height="14" rx="4" fill="white" />
        <rect x="12" y="25" width="316" height="14" rx="7" fill="#F1F1F1" />
        <text x="24" y="35" fontSize="8" fill="#8A8A8A">lulialessonlab.com</text>
        <g className="bk-bar">
          <rect className="bk-bar-fill" x="3" y="42" width="334" height="17" fill="#FAFAFA" />
          <rect x="14" y="46" width="40" height="9" rx="3" fill="#E3E3E3" />
          <rect x="60" y="46" width="44" height="9" rx="3" fill="#E3E3E3" />
          <text x="248" y="53.5" fontSize="8" fill="#9A9A9A">bookmarks bar</text>
          <line x1="3" y1="59" x2="337" y2="59" stroke="#EEE" />
        </g>
        <g className="bk-keys">
          <rect x="196" y="43" width="132" height="16" rx="5" fill="#2B2118" />
          <text x="262" y="54" fontSize="8.5" fontWeight="700" fill="white" textAnchor="middle">Ctrl + Shift + B</text>
        </g>
        <rect x="40" y="72" width="260" height="66" rx="8" fill="#FFF8F0" stroke="#F0C9BD" />
        <text x="52" y="88" fontSize="8.5" fontWeight="700" fill="#4A3B30">{`One click in ${place}`}</text>
        <path className="bk-ghost" d="M100 106 C 108 80, 120 70, 140 56" fill="none" stroke="#D86C52" strokeWidth="1.5" strokeDasharray="3 3" opacity="0" />
        <rect x="52" y="98" width="78" height="16" rx="5" fill="#F4D6CC" />
        <g className="bk-move">
          <rect x="52" y="98" width="78" height="16" rx="5" fill="#D86C52" />
          <text x="91" y="109" fontSize="8.5" fontWeight="700" fill="white" textAnchor="middle">{name}</text>
          <path d="M118 108 l0 13 l3.2 -3.2 l2.6 5.6 l2.2 -1 l-2.6 -5.4 l4.6 0 z" fill="#2B2118" stroke="white" strokeWidth="0.8" />
        </g>
      </svg>
      <figcaption className="text-[11.5px] mt-1" style={{ color: 'var(--text-light)' }}>
        Chrome hides the bookmarks bar at first: press <b>Ctrl+Shift+B</b> (on a Mac, <b>⌘+Shift+B</b>) to show it. Then press and
        hold the orange button, drag it up onto the bar, and let go.
      </figcaption>
    </figure>
  );
}
