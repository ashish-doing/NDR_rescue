// Light (cream) or dark (brown). Remembers the choice; without one the device setting decides.
(function () {
  var root = document.documentElement, KEY = "theme";
  function saved() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function dark() { var t = root.getAttribute("data-theme"); return t ? t === "dark" : matchMedia("(prefers-color-scheme: dark)").matches; }
  var s = saved(); if (s === "light" || s === "dark") root.setAttribute("data-theme", s);
  document.addEventListener("DOMContentLoaded", function () {
    var nav = document.querySelector(".nav"); if (!nav) return;
    var b = document.createElement("button"); b.type = "button"; b.className = "theme";
    function paint() { b.textContent = dark() ? "Light mode" : "Dark mode"; b.setAttribute("aria-label", dark() ? "Switch to light mode" : "Switch to dark mode"); }
    b.onclick = function () { var t = dark() ? "light" : "dark"; root.setAttribute("data-theme", t); try { localStorage.setItem(KEY, t); } catch (e) {} paint(); };
    var who = nav.querySelector(".who"); who ? nav.insertBefore(b, who) : nav.appendChild(b); paint();
  });
})();
