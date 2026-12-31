/* Bubs website: count download clicks, anonymously.
   When a link to a release file is clicked, send the system, the kind of file and its version to
   /api/dl. Nothing else is sent: no cookie, id or address. The link works the same if this is
   blocked. Browsers that send Global Privacy Control or Do Not Track are not counted.
   What is counted, and for how long: https://bubs.getarq.in/privacy/ */
(function () {
  "use strict";
  if (navigator.globalPrivacyControl || navigator.doNotTrack === "1" || !navigator.sendBeacon) return;
  var KINDS = [
    [/\.AppImage$/i, "linux", "appimage"], [/\.deb$/i, "linux", "deb"], [/\.rpm$/i, "linux", "rpm"],
    [/\.snap$/i, "linux", "snap"], [/\.exe$/i, "windows", "exe"], [/\.msi$/i, "windows", "msi"],
    [/\.dmg$/i, "mac", "dmg"], [/^bubs-app-.*\.zip$/i, "any", "app-zip"], [/SHA256SUMS$/, "any", "checksums"]
  ];
  function count(a) {
    var href = a.getAttribute("href") || "";
    if (href.indexOf("/releases/download/") < 0) return;
    var file = href.split("?")[0].split("/").pop();
    var s = "any", k = "other";
    for (var i = 0; i < KINDS.length; i++) {
      if (KINDS[i][0].test(file)) { s = KINDS[i][1]; k = KINDS[i][2]; break; }
    }
    var m = file.match(/(\d{1,3}\.\d{1,3}\.\d{1,3}(?:[ab]\d{1,3})?)/);
    if (!m) return;
    try {
      navigator.sendBeacon("/api/dl", new Blob([JSON.stringify({ s: s, k: k, v: m[1] })], { type: "text/plain" }));
    } catch (e) { /* counting is best effort */ }
  }
  function onClick(e) {
    if (e.type === "auxclick" && e.button !== 1) return;
    var a = e.target && e.target.closest ? e.target.closest("a[href]") : null;
    if (a) count(a);
  }
  document.addEventListener("click", onClick, { capture: true, passive: true });
  document.addEventListener("auxclick", onClick, { capture: true, passive: true });
})();
