"""Pip, the Bubs Captain, moving like a bird: media/pip.svg for the README (an SVG with its own CSS, so it moves on
GitHub with no script, on light and dark backgrounds, and stays still when reduced motion is asked for).
The website inlines the same parts (class pp-*) and the same CSS in site/style.css: change both together.
"""
import os

N="#172B4D"
BODY = f'''<g class="pp-all"><g class="pp-squash">
  <g class="pp-feet"><path d="M50 99 v6 m-4 0 h8 M70 99 v6 m-4 0 h8" stroke="#D7A63A" stroke-width="3" stroke-linecap="round" fill="none"/></g>
  <g class="pp-lean">
  <g class="pp-wing pp-wl"><path d="M33 63 q-17 5 -14 26 q10 -2 18 -12 z" fill="#E85A30"/></g>
  <g class="pp-wing pp-wr"><path d="M87 63 q17 5 14 26 q-10 -2 -18 -12 z" fill="#E85A30"/></g>
  <g class="pp-breath">
    <ellipse cx="60" cy="70" rx="35" ry="32" fill="#FF7043"/>
    <ellipse class="pp-belly" cx="60" cy="82" rx="22" ry="17" fill="#FFE3D3"/>
  </g>
  <g class="pp-head">
    <ellipse cx="38" cy="76" rx="6" ry="3.5" fill="#D93C4A" opacity=".25"/>
    <ellipse cx="82" cy="76" rx="6" ry="3.5" fill="#D93C4A" opacity=".25"/>
    <g class="pp-eyes">
      <g class="pp-eye"><ellipse cx="47" cy="63" rx="5.5" ry="7" fill="{N}"/><circle cx="49" cy="60" r="2.2" fill="#fff"/></g>
      <g class="pp-eye"><ellipse cx="73" cy="63" rx="5.5" ry="7" fill="{N}"/><circle cx="75" cy="60" r="2.2" fill="#fff"/></g>
    </g>
    <g class="pp-beak"><path d="M53 70 q7 -3 14 0 q-7 9 -14 0z" fill="#E7B94C"/></g>
    <g class="pp-cap">
      <path class="pp-crown" d="M33 44 q2 -20 27 -21 q25 1 27 21z" fill="{N}"/>
      <rect x="33" y="38" width="54" height="6" fill="#FBF8F2"/>
      <path class="pp-brim" d="M30 44 h60 q-2 7 -30 7 q-28 0 -30 -7z" fill="#0E1C36"/>
      <circle cx="60" cy="31" r="3.4" fill="#E7B94C"/>
    </g>
  </g>
  </g>
</g></g>'''

# One 9-second loop: breathe all along; blink; a burst of wing flaps; look right, look left with a head tilt;
# two pecks; a hop with flaps; a little feather ruffle. Every part turns round its own joint (fill-box origins).
CSS = '''
.pp-all,.pp-squash,.pp-lean,.pp-breath,.pp-head,.pp-wing,.pp-eye,.pp-eyes{transform-box:fill-box}
.pp-all{transform-origin:50% 100%;animation:pp-hop 9s ease-in-out infinite}
.pp-squash{transform-origin:50% 100%;animation:pp-squash 9s ease-in-out infinite}
.pp-breath{transform-origin:50% 100%;animation:pp-breath 3s ease-in-out infinite}
.pp-lean{transform-origin:50% 100%;animation:pp-lean 9s ease-in-out infinite}
.pp-head{transform-origin:50% 92%;animation:pp-head 9s ease-in-out infinite}
.pp-eyes{transform-origin:50% 50%;animation:pp-look 9s ease-in-out infinite}
.pp-eye{transform-origin:50% 50%;animation:pp-blink 4.5s ease-in-out infinite}
.pp-wl{transform-origin:95% 8%;animation:pp-flapL 9s ease-in-out infinite}
.pp-wr{transform-origin:5% 8%;animation:pp-flapR 9s ease-in-out infinite}
@keyframes pp-breath{0%,100%{transform:scale(1,1)}50%{transform:scale(1.015,1.03)}}
@keyframes pp-blink{0%,44%,50%,100%{transform:scaleY(1)}47%{transform:scaleY(.1)}}
@keyframes pp-look{0%,20%,48%,100%{transform:translateX(0)}24%,34%{transform:translateX(2.5px)}38%,46%{transform:translateX(-2.5px)}}
@keyframes pp-head{0%,20%{transform:rotate(0) translateY(0)}25%,33%{transform:rotate(6deg)}38%,46%{transform:rotate(-7deg)}50%,54%{transform:rotate(0) translateY(0)}
  57%{transform:translateY(5px)}59%{transform:translateY(0)}62%{transform:translateY(5px)}64%,100%{transform:translateY(0) rotate(0)}}
@keyframes pp-lean{0%,20%{transform:rotate(0)}25%,33%{transform:rotate(3deg)}38%,46%{transform:rotate(-3deg)}50%,54%{transform:rotate(0) scaleY(1)}57%,62%{transform:scaleY(.96)}59%{transform:scaleY(1)}64%,100%{transform:rotate(0) scaleY(1)}}
@keyframes pp-hop{0%,70%{transform:translateY(0)}74%{transform:translateY(0)}79%{transform:translateY(-12px)}84%{transform:translateY(0)}87%{transform:translateY(-4px)}90%,100%{transform:translateY(0)}}
@keyframes pp-squash{0%,71%{transform:scale(1,1)}74%{transform:scale(1.06,.92)}78%{transform:scale(.97,1.04)}84%{transform:scale(1.07,.92)}87%,100%{transform:scale(1,1)}}
@keyframes pp-flapL{0%,6%,17%,72%,90%,100%{transform:rotate(0)}8%,12%,16%{transform:rotate(38deg)}10%,14%{transform:rotate(-8deg)}
  75%,79%,83%{transform:rotate(42deg)}77%,81%,85%{transform:rotate(-6deg)}93%{transform:rotate(10deg)}95%{transform:rotate(0)}}
@keyframes pp-flapR{0%,6%,17%,72%,90%,100%{transform:rotate(0)}8%,12%,16%{transform:rotate(-38deg)}10%,14%{transform:rotate(8deg)}
  75%,79%,83%{transform:rotate(-42deg)}77%,81%,85%{transform:rotate(6deg)}93%{transform:rotate(-10deg)}95%{transform:rotate(0)}}
@media (prefers-reduced-motion:reduce){.pp-all,.pp-squash,.pp-lean,.pp-lean,.pp-breath,.pp-head,.pp-eyes,.pp-eye,.pp-wing{animation:none}}
'''
DARK = '@media (prefers-color-scheme:dark){.pp-crown{stroke:#FBF8F2;stroke-opacity:.55;stroke-width:1.2}.pp-brim{stroke:#FBF8F2;stroke-opacity:.35;stroke-width:1}}'

def svg(width=240, dark=True, label="Pip, the Bubs Captain: a plump coral bird in a navy captain's cap"):
    css = ' '.join(l.strip() for l in CSS.strip().splitlines()) + (' ' + DARK if dark else '')
    body = ' '.join(l.strip() for l in BODY.splitlines())
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="10 8 100 104" width="{width}" height="{round(width*1.04)}" role="img" aria-label="{label}">'
            f'<title>Pip, the Bubs Captain</title><style>{css}</style>{body}</svg>\n')

if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "media", "pip.svg")
    with open(out, "w", encoding="utf-8") as f:
        f.write(svg())
    print(os.path.normpath(out))
