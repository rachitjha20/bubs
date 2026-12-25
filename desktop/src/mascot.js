// The mascot, alive: it breathes, blinks at its own pace, glances around, follows the pointer, and shows
// how the team is doing (reading while they work, bouncing when it needs you, a happy hop when a run
// ends, doing little moves of its own, dozing after a long quiet spell). Drawn once; moods change attributes and CSS does the rest.
// Animation settings: "off" stops everything, "reduced" keeps blinks and mood faces but no movement.

const FACE = "#FBF8F2";
const CORAL = "#FF7043";

export function mascotSVG() {
  return `<svg class="mbot" viewBox="-6 -8 48 54" aria-hidden="true" overflow="visible">
    <g class="m-shadow"><ellipse cx="18" cy="42" rx="11" ry="2.2" fill="rgba(23,43,77,.22)"/></g>
    <g class="m-all">
      <g class="m-ant">
        <line x1="18" y1="7.5" x2="18" y2="2.4" stroke="${CORAL}" stroke-width="2" stroke-linecap="round"/>
        <circle class="m-tip-glow" cx="18" cy="1.8" r="5" fill="${CORAL}" opacity="0"/>
        <circle class="m-tip" cx="18" cy="1.8" r="2.6" fill="${CORAL}"/>
      </g>
      <g class="m-body">
        <rect x="3" y="7" width="30" height="26" rx="12" fill="${CORAL}"/>
        <rect x="3" y="7" width="30" height="13" rx="6.5" fill="#fff" opacity=".16"/>
        <circle class="m-cheek" cx="8.4" cy="24" r="2" fill="#fff" opacity=".26"/>
        <circle class="m-cheek" cx="27.6" cy="24" r="2" fill="#fff" opacity=".26"/>
        <g class="m-gaze">
          <g class="m-eyes">
            <ellipse class="m-eye" cx="13" cy="18.5" rx="2.6" ry="3.2" fill="${FACE}"/>
            <ellipse class="m-eye" cx="23" cy="18.5" rx="2.6" ry="3.2" fill="${FACE}"/>
          </g>
          <path class="m-happy" d="M10 19.5 q3 -3.4 6 0 M20 19.5 q3 -3.4 6 0" stroke="${FACE}" stroke-width="2.2" fill="none" stroke-linecap="round"/>
          <path class="m-sleepy" d="M10.5 19.5 q2.5 1.6 5 0 M20.5 19.5 q2.5 1.6 5 0" stroke="${FACE}" stroke-width="2.1" fill="none" stroke-linecap="round"/>
          <path class="m-cross" d="M10.5 16.5 l4.5 4.5 M15 16.5 l-4.5 4.5 M21 16.5 l4.5 4.5 M25.5 16.5 l-4.5 4.5" stroke="${FACE}" stroke-width="2" stroke-linecap="round"/>
        </g>
        <path class="m-smile" d="M14.6 25 q3.4 2.8 6.8 0" stroke="${FACE}" stroke-width="1.8" fill="none" stroke-linecap="round"/>
        <ellipse class="m-o" cx="18" cy="26" rx="2.1" ry="1.6" fill="${FACE}"/>
        <path class="m-frown" d="M14 27.4 q4 -3 8 0" stroke="${FACE}" stroke-width="1.8" fill="none" stroke-linecap="round"/>
      </g>
    </g>
    <g class="m-z" fill="none" stroke="${CORAL}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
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
    gaze.style.transform = `translate(${x.toFixed(2)}px, ${y.toFixed(2)}px)`;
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
    idle: [["hop", 700], ["spin", 900], ["wave", 1300], ["stretch", 1100], ["wiggle", 900], ["wink", 500], ["tilt", 1400], ["bounce3", 1100], ["peek", 1200], ["look", 1600]],
    work: [["nod", 900], ["typing", 1400], ["wiggle", 900], ["hop", 700], ["look", 1600]],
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
