/* Suggest the download that fits the visitor's computer.
   The system is read in the page from the browser's own user agent; nothing is stored or sent anywhere.
   Every box starts hidden, so without JavaScript, or when the system can't be told, the page is unchanged
   and every download below stays where it was. For testing, ?os=linux|windows|mac|phone picks one. */
(function () {
  "use strict";

  var REL = "https://github.com/rachitjha20/bubs/releases/download/v2.0.0b38/";
  var PS1 = "irm https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.ps1 | iex";
  var SH = "curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh | sh";

  function detect() {
    var forced = /[?&]os=(linux|windows|mac|phone)\b/.exec(location.search);
    if (forced) return forced[1];
    var ua = navigator.userAgent || "";
    var hint = navigator.userAgentData || null;
    if ((hint && hint.mobile) || /Android|iPhone|iPad|iPod|Mobile/i.test(ua)) return "phone";
    if (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1) return "phone"; /* an iPad asking for the desktop site */
    if (/Windows/.test(ua)) return "windows";
    if (/Macintosh|Mac OS X/.test(ua)) return "mac";
    if (/CrOS/.test(ua)) return null; /* ChromeOS: no route to suggest yet */
    if (/Linux|X11/.test(ua)) return "linux";
    return null;
  }

  function cmd(text, label) {
    return '<div class="cmd" style="margin:12px 0"><pre><code>' + text + '</code></pre>' +
      '<button class="copy" type="button" data-copy="' + text + '" aria-label="' + label + '">Copy</button></div>';
  }

  function others(base, os) {
    var links = [];
    if (os !== "linux") links.push('<a href="' + base + 'desktop/#install">Bubs Desktop for Linux</a>');
    links.push('<a href="' + base + 'install/#i-bubs-app">the Bubs app for Windows, Mac and Linux</a>');
    links.push('<a href="' + base + 'install/">every way to install</a>');
    var last = links.pop();
    return '<p class="hint" style="margin:14px 0 0">' + (os === "phone" ? "To read about them now: " : "Not this computer? ") +
      links.join(", ") + (links.length > 1 ? "," : "") + " or " + last + ".</p>";
  }

  function content(os, base) {
    if (os === "linux") {
      return '<h3 class="desk-sub" style="margin-top:0">For your Linux computer: Bubs Desktop</h3>' +
        '<p class="desk-note">On Ubuntu and other Linux systems with snap:</p>' +
        cmd("sudo snap install bubs-desktop", "Copy the snap command") +
        '<div class="desk-dl" style="margin:12px 0 8px">' +
        '<a class="btn" href="' + REL + 'Bubs_0.15.1_amd64.deb">.deb package <span class="mono">46 MB</span></a> ' +
        '<a class="btn btn-ghost" href="' + REL + 'Bubs_0.15.1_amd64.AppImage">AppImage <span class="mono">121 MB</span></a></div>' +
        '<p class="hint">Bubs Desktop 0.15.1 from the v2.0.0b38 release. Needs WebKitGTK 4.1 and GTK 3: Ubuntu 22.04, Debian 12, Fedora 37 or later.</p>' +
        others(base, os);
    }
    if (os === "windows" || os === "mac") {
      var win = os === "windows";
      return '<h3 class="desk-sub" style="margin-top:0">For your ' + (win ? "Windows" : "Mac") + ' computer: the Bubs app</h3>' +
        '<p class="desk-note">' + (win
          ? "Bubs Desktop for Windows comes with the next beta. Today, the Bubs app runs on Windows: the same team, with a web dashboard in your browser and the AI you pick. In PowerShell:"
          : "Bubs Desktop for Mac isn't ready yet. Today, the Bubs app runs on a Mac: the same team, with a web dashboard in your browser and the AI you pick. In Terminal:") + '</p>' +
        cmd(win ? PS1 : SH, win ? "Copy the Windows install command" : "Copy the macOS install command") +
        '<p class="hint">It checks the download before running it. Then pick your AI and open the dashboard: <a href="' + base + 'install/#i-bubs-app">the steps</a>. Using Claude Code? <a href="' + base + 'install/#i-claude-code">Add the plugin</a> instead.</p>' +
        others(base, os);
    }
    if (os === "phone") {
      return '<h3 class="desk-sub" style="margin-top:0">Bubs runs on a computer</h3>' +
        '<p class="desk-note">There is no phone or tablet version. Open this page on your Linux, Windows or Mac computer, and it will suggest the right download.</p>' +
        others(base, os);
    }
    return "";
  }

  var os = detect();
  if (!os) return;
  var boxes = document.querySelectorAll("[data-os-pick]");
  for (var i = 0; i < boxes.length; i++) {
    var box = boxes[i];
    box.innerHTML = content(os, box.getAttribute("data-base") || "");
    box.setAttribute("data-os", os);
    box.hidden = false;
  }
})();
