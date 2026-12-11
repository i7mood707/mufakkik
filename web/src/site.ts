/** Landing page: reveal-on-scroll, count-up stats, sticky nav state, active section link, mobile menu, signed-in state. */
import { getSession, mountUserMenu, HOME } from "./session";

// signed in: the nav shows the account menu and a button to the account's side; start buttons go there too
const session = getSession();
if (session) {
  const cta = document.querySelector<HTMLAnchorElement>(".nav .btn-primary")!;
  cta.href = HOME[session.role];
  cta.textContent = session.role === "analyst" ? "افتح المختبر" : "سوق المخلفات";
  const host = document.createElement("div");
  host.className = "um-host um-light";
  cta.after(host);
  mountUserMenu(host, session);
  document.querySelectorAll<HTMLAnchorElement>('main a[href="/login.html"]').forEach((a) => (a.href = HOME[session.role]));
}

// 3D loading screen (once per tab); it also downloads the device model so the lab's 3D opens instantly
if (document.documentElement.classList.contains("i3-pending")) import("./intro3d").then((m) => m.playIntro()).catch(() => document.documentElement.classList.remove("i3-pending"));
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

// ---- section transition: a blue line sweeps across the top of each section as it arrives ----
const sheets = [...document.querySelectorAll<HTMLElement>("main > .sheet")];
const nav = document.getElementById("nav")!;
const links = [...document.querySelectorAll<HTMLAnchorElement>(".links a")];
const pageTop = (el: HTMLElement) => el.getBoundingClientRect().top + window.scrollY;
const arrive = new IntersectionObserver((entries) => {
  for (const e of entries) if (e.isIntersecting) { e.target.classList.add("seen"); arrive.unobserve(e.target); }
}, { rootMargin: "0px 0px -15% 0px" });
document.querySelectorAll(".sec").forEach((s) => arrive.observe(s));

let ticking = false;
function frame() {
  ticking = false;
  nav.classList.toggle("scrolled", window.scrollY > 8);
  // highlight the link of the section in view
  const probe = window.scrollY + window.innerHeight * 0.4;
  let current = "";
  for (const s of sheets) if (s.id && pageTop(s) <= probe) current = s.id;
  links.forEach((a) => a.classList.toggle("active", a.getAttribute("href") === `#${current}`));
}
const queue = () => { if (!ticking) { ticking = true; requestAnimationFrame(frame); } };
window.addEventListener("scroll", queue, { passive: true });
window.addEventListener("resize", queue);
frame();

// in-page links scroll to where the section really starts
document.querySelectorAll<HTMLAnchorElement>('a[href^="#"]').forEach((a) => a.addEventListener("click", (e) => {
  const id = a.getAttribute("href")!.slice(1);
  const el = document.getElementById(id);
  if (!el) return;
  e.preventDefault();
  const top = id === "top" ? 0 : pageTop(el) - nav.offsetHeight + 1;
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
