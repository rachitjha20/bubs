// The mascot (Pip, the captain bird), alive: it breathes, blinks at its own pace, glances around, follows the pointer, and shows
// how the team is doing (reading while they work, bouncing when it needs you, a happy hop when a run
// ends, doing little moves of its own, dozing after a long quiet spell). Drawn once; moods change attributes and CSS does the rest.
// Animation settings: "off" stops everything, "reduced" keeps blinks and mood faces but no movement.

const FACE = "#FBF8F2";
const CORAL = "#FF7043";
const NAVY = "#172B4D";

export function mascotSVG() {
  // Pip, a plump coral bird in a navy captain's cap. The head (face and cap) is its own group so it can turn on its neck and peck. Drawn on a 120 grid and scaled into the old 48-wide box,
  // so every move keeps its size. The cap is the part that sways (m-ant), and its badge glows while the team works.
  return `<svg class="mbot" viewBox="-6 -8 48 54" aria-hidden="true" overflow="visible">
    <defs><radialGradient id="pip-g" cx="38%" cy="28%" r="80%"><stop offset="0" stop-color="#FF946B"/><stop offset=".65" stop-color="${CORAL}"/><stop offset="1" stop-color="#EA5A2D"/></radialGradient></defs>
    <g class="m-shadow"><ellipse cx="18" cy="35.6" rx="9.5" ry="1.9" fill="rgba(23,43,77,.2)"/></g>
    <g class="m-all"><g class="m-scale" transform="translate(-3.6 -3) scale(.36)">
      <path d="M50 99 v6 m-4 0 h8 M70 99 v6 m-4 0 h8" stroke="#D7A63A" stroke-width="3" stroke-linecap="round"/>
      <g class="m-wing m-wingL"><path d="M28 62 q-16 6 -12 26 q10 -2 18 -12 z" fill="#E85A30"/></g>
      <g class="m-wing m-wingR"><path d="M92 62 q16 6 12 26 q-10 -2 -18 -12 z" fill="#E85A30"/></g>
      <g class="m-body">
        <ellipse cx="60" cy="70" rx="35" ry="32" fill="url(#pip-g)"/>
        <ellipse cx="60" cy="82" rx="22" ry="17" fill="#FFE3D3"/>
      </g>
      <g class="m-head">
        <ellipse class="m-cheek" cx="38" cy="76" rx="6" ry="3.5" fill="#D93C4A" opacity=".25"/>
        <ellipse class="m-cheek" cx="82" cy="76" rx="6" ry="3.5" fill="#D93C4A" opacity=".25"/>
        <g class="m-gaze">
          <g class="m-eyes">
            <g class="m-eye"><ellipse cx="47" cy="63" rx="5.5" ry="7" fill="${NAVY}"/><circle cx="49" cy="60" r="2.2" fill="#fff"/></g>
            <g class="m-eye"><ellipse cx="73" cy="63" rx="5.5" ry="7" fill="${NAVY}"/><circle cx="75" cy="60" r="2.2" fill="#fff"/></g>
          </g>
          <path class="m-happy" d="M41 64 q6 -8 12 0 M67 64 q6 -8 12 0" stroke="${NAVY}" stroke-width="3.6" fill="none" stroke-linecap="round"/>
          <path class="m-sleepy" d="M41.5 63 q5.5 4 11 0 M67.5 63 q5.5 4 11 0" stroke="${NAVY}" stroke-width="3.2" fill="none" stroke-linecap="round"/>
        </g>
        <path class="m-smile" d="M53 70 q7 -3 14 0 q-7 9 -14 0z" fill="#E7B94C"/>
        <g class="m-o"><path d="M53 69 q7 -3 14 0 l-7 4z" fill="#E7B94C"/><path d="M54 74.5 l6 -1.5 l6 1.5 q-6 5 -12 0z" fill="#D7A63A"/></g>
      <g class="m-ant">
        <path d="M33 44 q2 -20 27 -21 q25 1 27 21z" fill="${NAVY}"/>
        <rect x="33" y="38" width="54" height="6" fill="${FACE}" opacity=".95"/>
        <path d="M30 44 h60 q-2 7 -30 7 q-28 0 -30 -7z" fill="#0E1C36"/>
        <circle class="m-tip-glow" cx="60" cy="31" r="7" fill="#E7B94C" opacity="0"/>
        <circle class="m-tip" cx="60" cy="31" r="3.4" fill="#E7B94C"/>
      </g>
      </g>
    </g></g>
    <g class="m-z" fill="none" stroke="${NAVY}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
      <path class="z1" d="M33 4 h4 l-4 4 h4"/><path class="z2" d="M38 -3 h3 l-3 3 h3"/>
    </g>
  </svg>`;
}

/**
 * The mood for what the team is doing: "away" (not connected), "alert" (something needs you),
 * "work" (agents working), "cheer" (a run just ended well), "sleep" (quiet for a long time), or "idle".
 */
export function moodFor({ online, working, needs, justDone, quietFor }) {
  if (!online) return "away";
  if (needs) return "alert";
  if (working) return "work";
  if (justDone) return "cheer";
  if (quietFor > 20 * 60 * 1000) return "sleep";
  return "idle";
}

/** Bring a mascot element to life. Returns { setMood, poke } and keeps its own timers. */
export function animate(el, motion = () => "full") {
  el.querySelector(".mascot-bot").innerHTML = mascotSVG();
  const svg = el.querySelector(".mbot");
  const gaze = svg.querySelector(".m-gaze");
  let mood = "idle", hovering = false;
  const rand = (a, b) => a + Math.random() * (b - a);
  const look = (x, y, ms = 260) => {
    gaze.style.transition = `transform ${ms}ms cubic-bezier(.2,.8,.2,1)`;
    gaze.style.transform = `translate(${(x * 2.8).toFixed(2)}px, ${(y * 2.8).toFixed(2)}px)`; // the drawing is scaled by .36
  };

  // Blinks at an uneven pace, now and then twice.
  const blink = () => {
    if (motion() !== "off" && !["sleep", "cheer", "away"].includes(mood)) {
      svg.classList.add("blink");
      setTimeout(() => svg.classList.remove("blink"), 130);
      if (Math.random() < 0.2) setTimeout(() => { svg.classList.add("blink"); setTimeout(() => svg.classList.remove("blink"), 120); }, 260);
    }
    setTimeout(blink, rand(2200, 6200));
  };
  // Glances: around the room when idle, along the lines when the team works.
  const glance = () => {
    if (!hovering && motion() === "full") {
      if (mood === "work") look(rand(-1.6, 1.6), 1.1, 420);
      else if (mood === "idle" && Math.random() < 0.6) {
        look(rand(-2.2, 2.2), rand(-1.4, 0.8));
        setTimeout(() => !hovering && look(0, 0, 500), rand(700, 1600));
      } else if (mood === "alert") look(0, -0.8);
      else look(0, 0, 500);
    }
    setTimeout(glance, mood === "work" ? rand(500, 900) : rand(1800, 4200));
  };
  // Little things it does by itself, every few seconds, so it never just sits there. Each move is a
  // CSS class for its length; moods pick which moves fit (no spinning while you're needed).
  const MOVES = {
    idle: [["hop", 700], ["spin", 900], ["wave", 1300], ["stretch", 1100], ["wiggle", 900], ["wink", 500], ["tilt", 1400], ["bounce3", 1100], ["peek", 1200], ["look", 1600], ["turn", 1800], ["peck", 1000], ["flap", 900], ["ruffle", 700]],
    work: [["nod", 900], ["typing", 1400], ["wiggle", 900], ["hop", 700], ["look", 1600], ["turn", 1800], ["peck", 1000]],
    cheer: [["spin", 900], ["bounce3", 1100], ["hop", 700]],
    alert: [["wave", 1300], ["bounce3", 1100]],
  };
  let last = "";
  const act = () => {
    const list = MOVES[mood];
    if (list && !hovering && motion() === "full" && !svg.classList.contains("poked")) {
      let pick = list[Math.floor(Math.random() * list.length)];
      if (pick[0] === last && list.length > 1) pick = list[(list.indexOf(pick) + 1) % list.length];
      last = pick[0];
      if (pick[0] === "look") {
        look(-2.6, -0.6, 300);
        setTimeout(() => look(2.6, -0.6, 400), 550);
        setTimeout(() => !hovering && look(0, 0, 400), 1200);
      } else {
        svg.classList.add("act-" + pick[0]);
        setTimeout(() => svg.classList.remove("act-" + pick[0]), pick[1]);
      }
    }
    setTimeout(act, mood === "work" ? rand(2500, 5000) : rand(3000, 6500));
  };
  setTimeout(blink, 1200);
  setTimeout(glance, 1600);
  setTimeout(act, 2000);

  // It follows the pointer while you're over it, and perks up.
  el.addEventListener("pointermove", (e) => {
    if (motion() !== "full") return;
    hovering = true;
    const r = el.getBoundingClientRect();
    const dx = (e.clientX - (r.left + r.width / 2)) / (r.width / 2);
    const dy = (e.clientY - (r.top + r.height / 2)) / (r.height / 2);
    look(Math.max(-1, Math.min(1, dx)) * 2.4, Math.max(-1, Math.min(1, dy)) * 1.6, 120);
  });
  el.addEventListener("pointerleave", () => { hovering = false; look(0, 0, 500); });
  el.addEventListener("pointerdown", () => poke());

  function poke() {
    if (motion() === "off") return;
    svg.classList.remove("poked"); void svg.getBoundingClientRect(); svg.classList.add("poked");
    setTimeout(() => svg.classList.remove("poked"), 420);
  }
  function setMood(m) {
    if (m === mood) return;
    mood = m;
    el.dataset.mood = m;
    if (m !== "work" && !hovering) look(0, 0, 400);
  }
  el.dataset.mood = mood;
  return { setMood, poke, get mood() { return mood; } };
}
