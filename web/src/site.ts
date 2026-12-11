/** Landing page: reveal-on-scroll, count-up stats, sticky nav state, active section link, mobile menu. */
const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const toAr = (n: number) => n.toLocaleString("ar-SA", { useGrouping: false });

// stagger siblings that reveal together
document.querySelectorAll<HTMLElement>(".steps, .warn-grid, .stats, .two, .feat, .engine").forEach((g) =>
  g.querySelectorAll<HTMLElement>(":scope > .reveal").forEach((el, i) => el.style.setProperty("--d", `${i * 0.09}s`)));

function countUp(el: HTMLElement) {
  const target = Number(el.dataset.count);
  if (!target || reduce) return;
  const t0 = performance.now(), dur = 1400;
  const tick = (t: number) => {
    const k = Math.min(1, (t - t0) / dur);
    const v = Math.round(target * (1 - Math.pow(1 - k, 3)));
    el.textContent = "latin" in el.dataset ? v.toLocaleString("en-US") : toAr(v);
    if (k < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

const io = new IntersectionObserver((entries) => {
  for (const e of entries) {
    if (!e.isIntersecting) continue;
    const el = e.target as HTMLElement;
    el.classList.add("in");
    el.querySelectorAll<HTMLElement>("[data-count]").forEach(countUp);
    io.unobserve(el);
  }
}, { threshold: 0.15, rootMargin: "0px 0px -40px 0px" });
document.querySelectorAll(".reveal").forEach((el) => io.observe(el));

// ---- stacked sections: each one stops when its end reaches the screen bottom, the next slides over it ----
const sheets = [...document.querySelectorAll<HTMLElement>("main > .sheet")];
const foot = document.querySelector<HTMLElement>(".foot")!;
const main = document.querySelector("main")!;
// position in the page as if nothing were stuck (sticky boxes report where they are drawn, not where they sit)
const staticTop = (el: HTMLElement) => {
  let y = main.getBoundingClientRect().top + window.scrollY;
  for (const s of sheets) { if (s === el) break; y += s.offsetHeight; }
  return y;
};
function layout() {
  sheets.forEach((s, i) => {
    s.style.top = `${Math.min(0, window.innerHeight - s.offsetHeight)}px`;
    s.style.zIndex = String(i + 1);
  });
}
let ticking = false;
function frame() {
  ticking = false;
  const vh = window.innerHeight;
  sheets.forEach((s, i) => {
    const next = sheets[i + 1] ?? foot;
    const p = Math.min(1, Math.max(0, 1 - next.getBoundingClientRect().top / vh));
    s.style.setProperty("--p", p.toFixed(3));
  });
  nav.classList.toggle("scrolled", window.scrollY > 8);
  // highlight the link of the section in view
  const probe = window.scrollY + vh * 0.4;
  let current = "";
  for (const s of sheets) if (s.id && staticTop(s) <= probe) current = s.id;
  links.forEach((a) => a.classList.toggle("active", a.getAttribute("href") === `#${current}`));
}
const queue = () => { if (!ticking) { ticking = true; requestAnimationFrame(frame); } };

const nav = document.getElementById("nav")!;
const links = [...document.querySelectorAll<HTMLAnchorElement>(".links a")];
new ResizeObserver(() => { layout(); queue(); }).observe(main);
window.addEventListener("resize", () => { layout(); queue(); });
window.addEventListener("scroll", queue, { passive: true });
layout();
frame();

// in-page links scroll to where the section really starts
document.querySelectorAll<HTMLAnchorElement>('a[href^="#"]').forEach((a) => a.addEventListener("click", (e) => {
  const id = a.getAttribute("href")!.slice(1);
  const el = document.getElementById(id);
  if (!el) return;
  e.preventDefault();
  const top = id === "top" ? 0 : staticTop(el) - nav.offsetHeight + 1;
  window.scrollTo({ top, behavior: reduce ? "auto" : "smooth" });
}));

// mobile menu
const menu = document.getElementById("menu")!;
const list = document.getElementById("links")!;
menu.addEventListener("click", () => {
  const open = list.classList.toggle("open");
  menu.setAttribute("aria-expanded", String(open));
});
list.addEventListener("click", (e) => {
  if ((e.target as HTMLElement).tagName === "A") { list.classList.remove("open"); menu.setAttribute("aria-expanded", "false"); }
});
