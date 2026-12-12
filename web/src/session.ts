/**
 * Demo accounts. No server: accounts live in this browser's localStorage. The password itself is never stored, only
 * a salted SHA-256 hash, so the sign-in behaves like a real one (wrong password is refused).
 * analyst = the simulation side (the lab); seller = someone with waste to sell (the marketplace).
 * "Remember me" keeps the session in localStorage; otherwise it lasts until the browser tab closes (sessionStorage).
 */
export type Role = "analyst" | "seller";
export interface Session { name: string; email: string; role: Role; since: number; guest?: boolean }
interface Account { name: string; email: string; role: Role; salt: string; hash: string; created: number }

const KEY = "mufakkik.session";
export const ROLE_AR: Record<Role, string> = { analyst: "محلل / باحث", seller: "صاحب مخلفات" };
export const HOME: Record<Role, string> = { analyst: "/lab.html", seller: "/market.html" };

const parse = (raw: string | null): Session | null => {
  try {
    const s = JSON.parse(raw ?? "null");
    return s && (s.role === "analyst" || s.role === "seller") && typeof s.name === "string" ? s : null;
  } catch { return null; }
};
export function getSession(): Session | null {
  return parse(localStorage.getItem(KEY)) ?? parse(sessionStorage.getItem(KEY));
}
function store(s: Session, remember: boolean) {
  signOut();
  (remember ? localStorage : sessionStorage).setItem(KEY, JSON.stringify(s));
}
export function signOut() { localStorage.removeItem(KEY); sessionStorage.removeItem(KEY); }
/** change the side of the current session, kept where it already is */
export function switchRole(role: Role) {
  const s = getSession();
  if (s) store({ ...s, role }, localStorage.getItem(KEY) != null);
}

/* ---------- accounts ---------- */
const AKEY = "mufakkik.accounts";
const accounts = (): Account[] => { try { return JSON.parse(localStorage.getItem(AKEY) ?? "[]"); } catch { return []; } };
const norm = (email: string) => email.trim().toLowerCase();
async function hash(salt: string, password: string) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${salt}:${password}`));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
export async function signUp(name: string, email: string, password: string, role: Role, remember = true) {
  const list = accounts();
  if (list.some((a) => a.email === norm(email))) throw new Error("يوجد حساب مسجّل بهذا البريد. سجّل الدخول بدلًا من ذلك.");
  const salt = crypto.getRandomValues(new Uint32Array(4)).join("-");
  list.push({ name: name.trim(), email: norm(email), role, salt, hash: await hash(salt, password), created: Date.now() });
  localStorage.setItem(AKEY, JSON.stringify(list));
  store({ name: name.trim(), email: norm(email), role, since: Date.now() }, remember);
  return role;
}
export async function signIn(email: string, password: string, remember: boolean) {
  const a = accounts().find((x) => x.email === norm(email));
  if (!a || (await hash(a.salt, password)) !== a.hash) throw new Error("البريد الإلكتروني أو كلمة المرور غير صحيحة.");
  store({ name: a.name, email: a.email, role: a.role, since: Date.now() }, remember);
  return a.role;
}

/** Entry without an account, for a quick look: nothing is stored beyond this tab's session. */
export function signInGuest(role: Role) {
  store({ name: "ضيف", email: "", role, since: Date.now(), guest: true }, false);
  return role;
}

/** Send visitors without a session to the sign-in page, remembering where they wanted to go. */
export function requireSession(): Session {
  const s = getSession();
  if (!s) {
    location.replace(`/login.html?next=${encodeURIComponent(location.pathname)}`);
    throw new Error("redirecting to sign-in");
  }
  return s;
}

const esc = (t: string) => t.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

/** Small account menu for a page header: who is signed in, switch side, sign out. */
export function mountUserMenu(host: HTMLElement, s: Session) {
  const other: Role = s.role === "analyst" ? "seller" : "analyst";
  host.innerHTML = `
    <div class="um">
      <button type="button" class="um-btn" aria-haspopup="menu" aria-expanded="false">
        <span class="um-av"${s.guest ? "" : ' translate="no"'}>${esc(s.name.trim().charAt(0) || "؟")}</span>
        <span class="um-txt"><b${s.guest ? "" : ' translate="no"'}>${esc(s.name)}</b><small>${ROLE_AR[s.role]}</small></span>
      </button>
      <div class="um-pop" role="menu" hidden>
        <a role="menuitem" href="${HOME[other]}" data-switch="${other}">التبديل إلى: ${ROLE_AR[other]}</a>
        <a role="menuitem" href="/">الموقع الرئيسي</a>
        <button type="button" role="menuitem" data-out>تسجيل الخروج</button>
      </div>
    </div>`;
  const btn = host.querySelector<HTMLButtonElement>(".um-btn")!;
  const pop = host.querySelector<HTMLDivElement>(".um-pop")!;
  const toggle = (open = pop.hidden) => { pop.hidden = !open; btn.setAttribute("aria-expanded", String(open)); };
  btn.addEventListener("click", () => toggle());
  document.addEventListener("pointerdown", (e) => { if (!host.contains(e.target as Node)) toggle(false); });
  host.querySelector("[data-switch]")!.addEventListener("click", () => switchRole(other));
  host.querySelector("[data-out]")!.addEventListener("click", () => { signOut(); location.href = "/login.html"; });
}
