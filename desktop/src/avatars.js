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

// The Captain is Pip, the same captain bird as the mascot, small and still: the face shows the state.
export function pip(st = "idle", { size = 32, label = "" } = {}) {
  const N = "#172B4D";
  const eyes = st === "done"
    ? `<path d="M41 64 q6 -8 12 0 M67 64 q6 -8 12 0" stroke="${N}" stroke-width="4" fill="none" stroke-linecap="round"/>`
    : st === "idle"
    ? `<path d="M41.5 63 q5.5 4 11 0 M67.5 63 q5.5 4 11 0" stroke="${N}" stroke-width="3.6" fill="none" stroke-linecap="round"/>`
    : st === "error"
    ? `<path d="M42 58 l10 10 M52 58 l-10 10 M68 58 l10 10 M78 58 l-10 10" stroke="${N}" stroke-width="3.6" stroke-linecap="round"/>`
    : `<ellipse class="eye" cx="47" cy="${st === "thinking" ? 61 : 63}" rx="5.5" ry="7" fill="${N}"/><ellipse class="eye" cx="73" cy="${st === "thinking" ? 61 : 63}" rx="5.5" ry="7" fill="${N}"/>
       <circle cx="49" cy="${st === "thinking" ? 58 : 60}" r="2.2" fill="#fff"/><circle cx="75" cy="${st === "thinking" ? 58 : 60}" r="2.2" fill="#fff"/>`;
  const beak = st === "working"
    ? `<path d="M53 69 q7 -3 14 0 l-7 4z" fill="#E7B94C"/><path d="M54 74.5 l6 -1.5 l6 1.5 q-6 5 -12 0z" fill="#D7A63A"/>`
    : `<path d="M53 70 q7 -3 14 0 q-7 9 -14 0z" fill="#E7B94C"/>`;
  const aria = label ? `role="img" aria-label="${label}"` : `aria-hidden="true"`;
  return `<svg class="bot-svg pip s-${st}" viewBox="14 18 92 92" width="${size}" height="${size}" ${aria}>
    <path d="M28 62 q-16 6 -12 26 q10 -2 18 -12 z M92 62 q16 6 12 26 q-10 -2 -18 -12 z" fill="#E85A30"/>
    <ellipse cx="60" cy="70" rx="35" ry="32" fill="#FF7043"/><ellipse cx="60" cy="82" rx="22" ry="17" fill="#FFE3D3"/>
    ${eyes}${beak}
    <path d="M33 44 q2 -20 27 -21 q25 1 27 21z" fill="${N}"/><rect x="33" y="38" width="54" height="6" fill="#FBF8F2"/>
    <path d="M30 44 h60 q-2 7 -30 7 q-28 0 -30 -7z" fill="#0E1C36"/><circle cx="60" cy="31" r="3.4" fill="#E7B94C"/>
  </svg>`;
}
