// The Bubs bots, drawn the same way as the plugin widget's (skills/bubs/ui/bubs-widget.js): a rounded
// body in the agent's colour, an antenna, and a face that shows the state. Redrawn here without the
// widget's shared gradient id, so many bots can sit on one page.

const FACE = "#FBF8F2";

export function bot(color, st = "idle", { size = 32, label = "" } = {}) {
  const eyes = st === "done"
    ? `<path d="M10 19 q3 -3 6 0 M20 19 q3 -3 6 0" stroke="${FACE}" stroke-width="2.2" fill="none" stroke-linecap="round"/>`
    : st === "error"
    ? `<path d="M10.5 16.5 l4.5 4.5 M15 16.5 l-4.5 4.5 M21 16.5 l4.5 4.5 M25.5 16.5 l-4.5 4.5" stroke="${FACE}" stroke-width="2" stroke-linecap="round"/>`
    : st === "idle"
    ? `<path d="M10.5 19 h5 M20.5 19 h5" stroke="${FACE}" stroke-width="2.3" stroke-linecap="round"/>`
    : `<ellipse class="eye" cx="13" cy="${st === "thinking" ? 16.8 : 18.5}" rx="2.5" ry="3.1" fill="${FACE}"/>
       <ellipse class="eye" cx="23" cy="${st === "thinking" ? 16.8 : 18.5}" rx="2.5" ry="3.1" fill="${FACE}"/>`;
  const mouth = st === "working"
    ? `<ellipse cx="18" cy="25.6" rx="2.1" ry="1.5" fill="${FACE}" opacity=".92"/>`
    : st === "error"
    ? `<path d="M14 27 q4 -3 8 0" stroke="${FACE}" stroke-width="1.8" fill="none" stroke-linecap="round"/>`
    : `<path d="M14.6 24.6 q3.4 2.8 6.8 0" stroke="${FACE}" stroke-width="1.8" fill="none" stroke-linecap="round"/>`;
  const aria = label ? `role="img" aria-label="${label}"` : `aria-hidden="true"`;
  return `<svg class="bot-svg s-${st}" viewBox="0 0 36 40" width="${size}" height="${Math.round(size * 40 / 36)}" ${aria}>
    <line x1="18" y1="7.5" x2="18" y2="3" stroke="${color}" stroke-width="2" stroke-linecap="round"/>
    <circle class="ant" cx="18" cy="2.8" r="2.5" fill="${color}"/>
    <rect x="3" y="7" width="30" height="26" rx="12" fill="${color}"/>
    <rect x="3" y="7" width="30" height="13" rx="6.5" fill="#fff" opacity=".14"/>
    ${eyes}${mouth}
    <circle cx="8.4" cy="23.6" r="1.9" fill="#fff" opacity=".24"/><circle cx="27.6" cy="23.6" r="1.9" fill="#fff" opacity=".24"/>
  </svg>`;
}
