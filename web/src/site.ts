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

// nav shadow after scrolling
const nav = document.getElementById("nav")!;
const onScroll = () => nav.classList.toggle("scrolled", window.scrollY > 8);
window.addEventListener("scroll", onScroll, { passive: true });
onScroll();

// highlight the link of the section in view
const links = [...document.querySelectorAll<HTMLAnchorElement>(".links a")];
const spy = new IntersectionObserver((entries) => {
  for (const e of entries) if (e.isIntersecting)
    links.forEach((a) => a.classList.toggle("active", a.getAttribute("href") === `#${e.target.id}`));
}, { rootMargin: "-45% 0px -50% 0px" });
links.forEach((a) => { const s = document.querySelector(a.getAttribute("href")!); if (s) spy.observe(s); });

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
