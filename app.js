/* hectorchan.com — lightweight reactivity, no frameworks */
(function () {
  "use strict";

  var nav = document.getElementById("nav");
  var menuBtn = document.getElementById("menuBtn");
  var navLinks = document.getElementById("navLinks");

  /* sticky nav background: IntersectionObserver on a top sentinel, no scroll listener */
  var sentinel = document.createElement("div");
  sentinel.setAttribute("aria-hidden", "true");
  sentinel.style.cssText = "position:absolute;top:0;left:0;width:1px;height:24px;pointer-events:none;";
  document.body.prepend(sentinel);
  if ("IntersectionObserver" in window) {
    new IntersectionObserver(function (entries) {
      nav.classList.toggle("scrolled", !entries[0].isIntersecting);
    }).observe(sentinel);
  } else {
    nav.classList.add("scrolled");
  }

  /* mobile menu */
  if (menuBtn) {
    menuBtn.addEventListener("click", function () {
      var open = navLinks.classList.toggle("open");
      menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
    });
    function closeMenu() {
      navLinks.classList.remove("open");
      menuBtn.setAttribute("aria-expanded", "false");
    }
    navLinks.addEventListener("click", function (e) {
      if (e.target.tagName === "A") closeMenu();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && navLinks.classList.contains("open")) { closeMenu(); menuBtn.focus(); }
    });
  }

  /* scroll reveal */
  var revealEls = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window && revealEls.length) {
    var ro = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) {
          en.target.classList.add("visible");
          ro.unobserve(en.target);
        }
      });
    }, { threshold: 0.12, rootMargin: "0px 0px -40px 0px" });
    revealEls.forEach(function (el) { ro.observe(el); });
  } else {
    revealEls.forEach(function (el) { el.classList.add("visible"); });
  }

  /* animated counters */
  function animateCount(el) {
    var target = parseInt(el.getAttribute("data-count"), 10);
    if (isNaN(target)) return;
    var dur = 1400, start = null;
    function ease(t) { return 1 - Math.pow(1 - t, 3); }
    function frame(ts) {
      if (!start) start = ts;
      var p = Math.min((ts - start) / dur, 1);
      el.textContent = Math.round(target * ease(p)).toLocaleString("en-US");
      if (p < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }
  /* real numbers ship in the HTML; only animate from 0 when motion is allowed */
  var nums = document.querySelectorAll(".num[data-count]");
  var calm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if ("IntersectionObserver" in window && nums.length && !calm) {
    nums.forEach(function (el) { el.textContent = "0"; });
    var co = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) {
          animateCount(en.target);
          co.unobserve(en.target);
        }
      });
    }, { threshold: 0.5 });
    nums.forEach(function (el) { co.observe(el); });
  }

  /* active section in nav */
  var sections = document.querySelectorAll("main section[id]");
  var linkMap = {};
  document.querySelectorAll('.nav-links a[href^="#"]').forEach(function (a) {
    linkMap[a.getAttribute("href").slice(1)] = a;
  });
  if ("IntersectionObserver" in window && sections.length) {
    var so = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        var link = linkMap[en.target.id];
        if (!link) return;
        if (en.isIntersecting) {
          Object.keys(linkMap).forEach(function (k) { linkMap[k].classList.remove("active"); });
          link.classList.add("active");
        }
      });
    }, { rootMargin: "-40% 0px -55% 0px" });
    sections.forEach(function (s) { so.observe(s); });
  }

  /* shortcut: double-click the footer tagline → this site's own console, same as the footer "Console" link */
  var footerTag = document.querySelector("footer p");
  if (footerTag) {
    footerTag.setAttribute("data-visible-twin", 'footer a[href="/admin/"]');
    // visible-twin: index.html ">Console</a>"
    footerTag.addEventListener("dblclick", function () {
      window.location.href = "/admin/";
    });
  }
})();

// PWA: register the service worker (offline shell). Best-effort.
if ("serviceWorker" in navigator) {
  try { navigator.serviceWorker.register("/sw.js"); } catch (e) { /* ignore */ }
}
