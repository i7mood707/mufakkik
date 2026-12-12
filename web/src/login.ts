import "./i18n";
import { getSession, signIn, signInGuest, signUp, type Role } from "./session";

const tabs = document.querySelector<HTMLElement>(".tabs")!;
const fIn = document.getElementById("f-in") as HTMLFormElement;
const fUp = document.getElementById("f-up") as HTMLFormElement;
const next = new URLSearchParams(location.search).get("next");
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

/* ---------- tabs ---------- */
function mode(m: "in" | "up") {
  tabs.classList.toggle("up", m === "up");
  tabs.querySelectorAll<HTMLButtonElement>(".tab").forEach((t) => {
    const on = t.dataset.mode === m;
    t.classList.toggle("on", on);
    t.setAttribute("aria-selected", String(on));
  });
  fIn.classList.toggle("on", m === "in");
  fUp.classList.toggle("on", m === "up");
  (m === "in" ? fIn : fUp).querySelector<HTMLInputElement>("input:not([type=radio])")?.focus({ preventScroll: true });
  history.replaceState(null, "", m === "up" ? "#signup" : location.pathname + location.search);
}
tabs.addEventListener("click", (e) => {
  const t = (e.target as HTMLElement).closest<HTMLButtonElement>(".tab");
  if (t) mode(t.dataset.mode as "in" | "up");
});
document.querySelectorAll<HTMLButtonElement>("[data-to]").forEach((b) => b.addEventListener("click", () => mode(b.dataset.to as "in" | "up")));
if (location.hash === "#signup") mode("up");

// signed in before: prefill the email
const prev = getSession();
if (prev?.email) fIn.querySelector<HTMLInputElement>('[name="email"]')!.value = prev.email;

/* ---------- show / hide password ---------- */
document.querySelectorAll<HTMLButtonElement>(".pw-eye").forEach((b) => b.addEventListener("click", () => {
  const input = b.previousElementSibling as HTMLInputElement;
  const show = input.type === "password";
  input.type = show ? "text" : "password";
  b.classList.toggle("on", show);
  b.setAttribute("aria-label", show ? "إخفاء كلمة المرور" : "إظهار كلمة المرور");
}));

/* ---------- password strength ---------- */
const meter = fUp.querySelector<HTMLElement>(".meter")!;
const meterTxt = fUp.querySelector<HTMLElement>(".meter-txt")!;
fUp.querySelector<HTMLInputElement>('[name="password"]')!.addEventListener("input", (e) => {
  const p = (e.target as HTMLInputElement).value;
  const kinds = [/[a-z؀-ۿ]/, /[A-Z]/, /\d/, /[^\w\s]/].filter((r) => r.test(p)).length;
  const s = !p ? 0 : p.length < 8 ? 1 : kinds >= 3 && p.length >= 10 ? 3 : 2;
  meter.dataset.s = String(s);
  meterTxt.textContent = ["", "ضعيفة: 8 أحرف على الأقل", "متوسطة: أضف أرقامًا ورموزًا", "قوية"][s];
});

/* ---------- helpers ---------- */
const field = (f: HTMLFormElement, n: string) => f.querySelector<HTMLInputElement>(`[name="${n}"]`)!;
function fail(f: HTMLFormElement, text: string, bad: string[] = []) {
  f.querySelectorAll("input.bad").forEach((i) => i.classList.remove("bad"));
  bad.forEach((n) => field(f, n).classList.add("bad"));
  const m = f.querySelector<HTMLElement>(".msg")!;
  m.classList.remove("ok");
  m.textContent = text;
  if (bad[0]) field(f, bad[0]).focus();
}
document.querySelectorAll<HTMLInputElement>(".field input").forEach((i) => i.addEventListener("input", () => i.classList.remove("bad")));
const busy = (f: HTMLFormElement, on: boolean) => f.querySelector(".go")!.classList.toggle("busy", on);
// a short pause so the button's loading state reads like a real request
const pause = () => new Promise((r) => setTimeout(r, 650));
// back to the page that asked for sign-in when it fits the account's side, otherwise to the main page
const PAGES: Record<Role, string[]> = { analyst: ["/lab.html", "/offers.html"], seller: ["/market.html"] };
const go = (role: Role) => { location.href = next && PAGES[role].includes(next) ? next : "/"; };

/* ---------- guest ---------- */
// one press, no form: the side follows the page that asked for sign-in; the account menu switches sides later
document.getElementById("guest")!.addEventListener("click", () => go(signInGuest(next === "/market.html" ? "seller" : "analyst")));

/* ---------- sign in ---------- */
fIn.addEventListener("submit", async (e) => {
  e.preventDefault();
  const email = field(fIn, "email").value.trim();
  const password = field(fIn, "password").value;
  if (!EMAIL.test(email)) return fail(fIn, "أدخل بريدًا إلكترونيًا صحيحًا.", ["email"]);
  if (!password) return fail(fIn, "أدخل كلمة المرور.", ["password"]);
  busy(fIn, true);
  try {
    await pause();
    go(await signIn(email, password, field(fIn, "remember").checked));
  } catch (err) {
    busy(fIn, false);
    fail(fIn, (err as Error).message, ["password"]);
  }
});

/* ---------- sign up ---------- */
fUp.addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = field(fUp, "name").value.trim();
  const email = field(fUp, "email").value.trim();
  const password = field(fUp, "password").value;
  const role = fUp.querySelector<HTMLInputElement>('[name="role"]:checked')!.value as Role;
  if (name.length < 2) return fail(fUp, "اكتب اسمك الكامل.", ["name"]);
  if (!EMAIL.test(email)) return fail(fUp, "أدخل بريدًا إلكترونيًا صحيحًا.", ["email"]);
  if (password.length < 8) return fail(fUp, "كلمة المرور يجب أن تكون 8 أحرف على الأقل.", ["password"]);
  if (!field(fUp, "terms").checked) return fail(fUp, "يجب الموافقة على شروط الاستخدام لإنشاء الحساب.");
  busy(fUp, true);
  try {
    await pause();
    go(await signUp(name, email, password, role));
  } catch (err) {
    busy(fUp, false);
    fail(fUp, (err as Error).message, ["email"]);
  }
});

/* ---------- forgot password ---------- */
fIn.querySelector("[data-forgot]")!.addEventListener("click", () => {
  const m = fIn.querySelector<HTMLElement>(".msg")!;
  m.classList.add("ok");
  m.textContent = "في النسخة التجريبية لا يمكن استعادة كلمة المرور. أنشئ حسابًا جديدًا ببريد آخر.";
});
