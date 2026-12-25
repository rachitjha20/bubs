#!/usr/bin/env python3
"""Write media/bubs-team.svg: the Bubs team at work, animated (CSS inside the SVG, so it moves on GitHub,
in a browser and on the website, with no script). Each bot acts out a different kind of work: the Captain
plans, the researcher searches the web, the developer types, the critic checks with a magnifier, the writer
scribbles and the finance bot finishes and celebrates. Same bot design as the app's team stage."""
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(REPO, "media", "bubs-team.svg")

BOTS = [  # (name, what it's doing, color, action)
    ("Captain", "planning", "#7c5cff", "think"),
    ("Scout-R", "searching the web", "#1fb6ff", "tool"),
    ("Dev", "writing code", "#26de81", "type"),
    ("Judge", "checking the work", "#ff5c8a", "lens"),
    ("Quill", "drafting copy", "#fd9644", "pencil"),
    ("Ledger", "done!", "#0fb9b1", "done"),
]

CSS = """
text{font-family:ui-rounded,"SF Pro Rounded",Nunito,system-ui,sans-serif;fill:#1d1d1f}
.sub{fill:#6b6b70;font-size:12px}.nm{font-size:14px;font-weight:700}
@media (prefers-color-scheme:dark){text{fill:#ececef}.sub{fill:#9a9aa2}}
.body{transform-box:fill-box;transform-origin:50% 100%}
.arm{transform-box:fill-box}.armL{transform-origin:100% 15%}.armR{transform-origin:0 15%}
.eye{transform-box:fill-box;transform-origin:center;animation:blink 4.2s infinite}
@keyframes blink{0%,92%,100%{transform:scaleY(1)}95%{transform:scaleY(.1)}}
@keyframes sway{0%,100%{transform:rotate(-4deg)}50%{transform:rotate(4deg)}}
@keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-2px)}}
@keyframes tapL{0%,100%{transform:rotate(-8deg)}50%{transform:rotate(14deg)}}
@keyframes tapR{0%,100%{transform:rotate(12deg)}50%{transform:rotate(-10deg)}}
@keyframes scan{0%,100%{transform:translateX(-5px)}50%{transform:translateX(5px)}}
@keyframes scribble{0%,100%{transform:translate(0,0) rotate(0)}25%{transform:translate(2px,-1px) rotate(6deg)}75%{transform:translate(-2px,1px) rotate(-6deg)}}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes hop{0%,55%,100%{transform:translateY(0)}20%,35%{transform:translateY(-9px)}}
@keyframes dot{0%,60%,100%{opacity:.3}30%{opacity:1}}
@keyframes rise{0%{opacity:0;transform:translateY(4px)}30%{opacity:1}100%{opacity:0;transform:translateY(-14px)}}
.think .body{animation:sway 1.8s ease-in-out infinite}
.dots circle{animation:dot 1.2s infinite}.dots circle:nth-child(2){animation-delay:.15s}.dots circle:nth-child(3){animation-delay:.3s}
.type .body{animation:bob .5s ease-in-out infinite}.type .armL{animation:tapL .32s ease-in-out infinite}.type .armR{animation:tapR .32s ease-in-out infinite .16s}
.tool .body{animation:bob 1s ease-in-out infinite}.globe{transform-box:fill-box;transform-origin:center;animation:spin 2.4s linear infinite}
.lens .p{animation:scan 1.4s ease-in-out infinite}
.pencil .p{transform-box:fill-box;animation:scribble .45s linear infinite}.pencil .armR{animation:tapR .45s ease-in-out infinite}
.done .body{animation:hop 1.6s ease-in-out infinite}.done .fx circle{animation:rise 1.6s ease-out infinite}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
"""


def face(action):
    if action == "done":
        return ('<path d="M18 27 q3.5 -4 7 0 M29 27 q3.5 -4 7 0" stroke="#fff" stroke-width="2.4" fill="none" '
                'stroke-linecap="round"/><path d="M23 34 q4 3.5 8 0" stroke="#fff" stroke-width="2" fill="none" stroke-linecap="round"/>')
    y = 23.5 if action == "think" else 26
    mouth = ('<ellipse cx="27" cy="35" rx="2.6" ry="2" fill="#fff" opacity=".9"/>' if action in ("type", "pencil")
             else '<path d="M23 34 q4 3.5 8 0" stroke="#fff" stroke-width="2" fill="none" stroke-linecap="round"/>')
    return (f'<ellipse class="eye" cx="21.5" cy="{y}" rx="3" ry="3.7" fill="#fff"/>'
            f'<ellipse class="eye" cx="32.5" cy="{y}" rx="3" ry="3.7" fill="#fff"/>' + mouth)


def prop(action):
    if action == "type":
        return ('<path d="M11 50 h32 l3 5 h-38 z" fill="#8a8a93"/><rect x="15" y="40" width="24" height="11" rx="1.5" '
                'fill="#3b3b44"/><rect x="17" y="42" width="20" height="7" fill="#7fd1ff" opacity=".8"/>')
    if action == "lens":
        return ('<g class="p"><circle cx="40" cy="25" r="6" fill="#fff" fill-opacity=".35" stroke="#333" stroke-width="2"/>'
                '<line x1="44.5" y1="29.5" x2="50" y2="35" stroke="#333" stroke-width="3" stroke-linecap="round"/></g>')
    if action == "pencil":
        return ('<g class="p"><g transform="rotate(30 46 41)"><rect x="44" y="34" width="4" height="15" rx="1" fill="#f7b731"/>'
                '<path d="M44 49 l2 4 l2 -4 z" fill="#333"/></g></g>')
    if action == "tool":
        return ('<circle cx="46" cy="44" r="7" fill="#fff" stroke="#ddd"/><g class="globe"><circle cx="46" cy="44" r="4.5" '
                'fill="none" stroke="#1f7ae0" stroke-width="1.4"/><ellipse cx="46" cy="44" rx="2" ry="4.5" fill="none" '
                'stroke="#1f7ae0" stroke-width="1.2"/><line x1="41.5" y1="44" x2="50.5" y2="44" stroke="#1f7ae0" stroke-width="1.2"/></g>')
    if action == "done":
        return ('<circle cx="45" cy="13" r="6" fill="#1a7f4b"/><path d="M42 13 l2.2 2.2 l4 -4.4" stroke="#fff" '
                'stroke-width="2" fill="none" stroke-linecap="round"/>')
    return ""


# Pip, the Captain and the mascot: the coral captain bird from Bubs Desktop (desktop/src/mascot.js), on a 120 grid.
PIP = '<g stroke="none"> <path d="M50 99 v6 m-4 0 h8 M70 99 v6 m-4 0 h8" stroke="#D7A63A" stroke-width="3" stroke-linecap="round" fill="none"/> <path d="M28 62 q-16 6 -12 26 q10 -2 18 -12 z M92 62 q16 6 12 26 q-10 -2 -18 -12 z" fill="#E85A30"/> <ellipse cx="60" cy="70" rx="35" ry="32" fill="#FF7043"/> <ellipse cx="60" cy="82" rx="22" ry="17" fill="#FFE3D3"/> <ellipse cx="38" cy="76" rx="6" ry="3.5" fill="#D93C4A" opacity=".25"/> <ellipse cx="82" cy="76" rx="6" ry="3.5" fill="#D93C4A" opacity=".25"/> <ellipse cx="47" cy="63" rx="5.5" ry="7" fill="#172B4D"/><circle cx="49" cy="60" r="2.2" fill="#fff"/> <ellipse cx="73" cy="63" rx="5.5" ry="7" fill="#172B4D"/><circle cx="75" cy="60" r="2.2" fill="#fff"/> <path d="M53 70 q7 -3 14 0 q-7 9 -14 0z" fill="#E7B94C"/> <path d="M33 44 q2 -20 27 -21 q25 1 27 21z" fill="#172B4D"/> <rect x="33" y="38" width="54" height="6" fill="#FBF8F2"/> <path d="M30 44 h60 q-2 7 -30 7 q-28 0 -30 -7z" fill="#0E1C36"/> <circle cx="60" cy="31" r="3.4" fill="#E7B94C"/> </g>'


def bot(color, action, pip=False):
    over = ""
    if action == "think":
        over = ('<g class="dots"><rect x="15" y="-10" width="24" height="12" rx="6" fill="#fff" stroke="#ddd"/>'
                '<circle cx="21" cy="-4" r="1.8" fill="#888"/><circle cx="27" cy="-4" r="1.8" fill="#888"/>'
                '<circle cx="33" cy="-4" r="1.8" fill="#888"/></g>')
    fx = ('<g class="fx"><circle cx="8" cy="10" r="2" fill="#f7b731"/><circle cx="48" cy="4" r="2" fill="#ff5c8a"/>'
          '<circle cx="3" cy="30" r="1.6" fill="#1fb6ff"/></g>') if action == "done" else ""
    if pip:
        over = over.replace('<g class="dots">', '<g class="dots" transform="translate(24 -4)">')
        return (f'<g class="{action}"><g class="body"><g transform="translate(-9.2 -12.6) scale(.6)">{PIP}</g></g>'
                f'{over}{fx}<ellipse cx="27" cy="58" rx="13" ry="2.2" fill="#000" opacity=".1"/></g>')
    return (f'<g class="{action}"><g class="body">'
            f'<line x1="27" y1="12" x2="27" y2="6" stroke="{color}" stroke-width="2.4"/><circle cx="27" cy="5" r="3.2" fill="{color}"/>'
            f'<rect class="arm armL" x="3.5" y="27" width="7" height="14" rx="3.5" fill="{color}"/>'
            f'<rect class="arm armR" x="43.5" y="27" width="7" height="14" rx="3.5" fill="{color}"/>'
            f'<rect x="9" y="12" width="36" height="32" rx="14" fill="{color}"/>'
            f'<rect x="9" y="12" width="36" height="16" rx="8" fill="#fff" opacity=".18"/>{face(action)}'
            f'<ellipse cx="20" cy="47" rx="5" ry="2.6" fill="{color}"/><ellipse cx="34" cy="47" rx="5" ry="2.6" fill="{color}"/>'
            f'{prop(action)}</g>{over}{fx}<ellipse cx="27" cy="58" rx="13" ry="2.2" fill="#000" opacity=".1"/></g>')


def build():
    w, step = 720, 120
    parts = []
    for i, (name, doing, color, action) in enumerate(BOTS):
        x = i * step + 33
        parts.append(f'<g transform="translate({x} 28) scale(1)">{bot(color, action, pip=name == 'Captain')}</g>'
                     f'<text class="nm" x="{x + 27}" y="110" text-anchor="middle">{name}</text>'
                     f'<text class="sub" x="{x + 27}" y="127" text-anchor="middle">{doing}</text>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} 140" width="{w}" height="140" role="img" '
           f'aria-label="The Bubs team at work: Pip the Captain plans, a researcher searches the web, a developer types, '
           f'the critic checks, a writer drafts and the finance bot finishes">'
           f'<style>{CSS}</style>{"".join(parts)}</svg>\n')
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(svg)
    return OUT


if __name__ == "__main__":
    print(build())
