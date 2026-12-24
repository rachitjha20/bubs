Planted problems (not shown to agents):
1. No viewport meta tag (page renders at desktop width on phones).
2. Hero <img> has no alt text, and fixed width 900px overflows at 375px.
3. .specials is a fixed 960px flex row: horizontal scroll at 375px.
4. Low contrast: nav links #8a6a5a on #6b3e26, tagline #bbb on white, .muted #aaa on white.
5. Heading order skips from h1 to h4 ("Today's specials").
6. Form inputs have placeholders but no labels.
7. Tiny tap target: the "Go" button (10px font, 2px padding); nav links 13px close together.
8. Broken link: menu.html doesn't exist.
9. JS errors: initCarousel is not defined (on load); #thanks element missing (on submit).
