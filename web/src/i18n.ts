/**
 * English option for the whole site. The pages are written in Arabic; in English mode this module translates what is
 * on screen (text and a few attributes) from the table in i18n-en.ts, and keeps translating whatever the page adds
 * later (results, cards, menus). Numbers inside a sentence are matched as placeholders, so "2925 Nm³ هواء لكميتك" and
 * "975 Nm³ هواء لكميتك" use one entry. Material names come from lib/feedstock-ar.ts (Arabic name -> source English name).
 * Import it first in every page script. The choice is kept in localStorage; switching reloads the page.
 */
import { EN, EN_FRAG, EN_RULES } from "./i18n-en";
import { FEEDSTOCK_AR } from "../lib/feedstock-ar";

const LKEY = "mufakkik.lang";
export type Lang = "ar" | "en";
export const lang: Lang = (() => { try { return localStorage.getItem(LKEY) === "en" ? "en" : "ar"; } catch { return "ar"; } })();
export const isEn = lang === "en";
export function setLang(l: Lang) {
  try { localStorage.setItem(LKEY, l); } catch { /* private mode */ }
  location.reload();
}

const AR = /[؀-ۿ]/;          // any Arabic-block character (letters, digits, punctuation)
const AR_LETTER = /[ء-ي]/;
const NUM = /\d+(?:[.,]\d+)*/g;
const digits = (s: string) => s.replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x660))
  .replace(/٫/g, ".").replace(/٬/g, ",").replace(/٪/g, "%");
const norm = (s: string) => s.replace(/[\s ]+/g, " ").trim();
const punct = (s: string) => s.replace(/،\s?/g, ", ").replace(/؛\s?/g, "; ").replace(/؟/g, "?").replace(/«\s?/g, "“").replace(/\s?»/g, "”")
  .replace(/ـ/g, "").replace(/←/g, "→");

/* ---------- tables ---------- */
const exact = new Map<string, string>();
for (const [ar, en] of Object.entries(EN)) {
  const a = norm(digits(ar));
  const n = (a.match(NUM) ?? []).length;
  let t = en;
  // numbers in the Arabic become placeholders; the same count of numbers in the English are filled in order
  if (n && !/\{\d\}/.test(t) && (t.match(NUM) ?? []).length === n) { let i = 0; t = t.replace(NUM, () => `{${++i}}`); }
  exact.set(a.replace(NUM, "#"), t);
}
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const frags: [string, string][] = [
  ...Object.entries(FEEDSTOCK_AR).map(([en, ar]) => [ar, cap(en)] as [string, string]),
  ...Object.entries(EN_FRAG),
].sort((a, b) => b[0].length - a[0].length);
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const fragRe = new RegExp(`(?<![\\u0621-\\u064A])(?:${frags.map(([a]) => esc(a)).join("|")})(?![\\u0621-\\u064A])`, "g");
const fragMap = new Map(frags);

/** texts that found no entry (read by the checks: window.__i18nMiss) */
const miss = new Set<string>();
(window as unknown as { __i18nMiss: Set<string> }).__i18nMiss = miss;

/** translate one string (no-op in Arabic mode) */
export function tr(s: string): string {
  if (!isEn || !s || !AR.test(s)) return s;
  const lead = /^\s*/.exec(s)![0], trail = /\s*$/.exec(s)![0];
  const d = norm(digits(s));
  if (!AR_LETTER.test(d)) return lead + punct(d) + trail;
  const out = core(d);
  if (AR_LETTER.test(out)) miss.add(d);
  return lead + out + trail;
}
/** whole text (already trimmed, Western digits): exact entry, then a rule, then piece by piece */
function core(d: string): string {
  const nums = d.match(NUM) ?? [];
  const hit = exact.get(d.replace(NUM, "#"));
  if (hit != null) return hit.replace(/\{(\d)\}/g, (_, i) => nums[+i - 1] ?? "");
  for (const [re, fn] of EN_RULES) {
    const m = d.match(re);
    if (m) { const r = fn(m, (x) => core(norm(x))); if (!AR_LETTER.test(r)) return r; }
  }
  return punct(d.replace(fragRe, (m) => fragMap.get(m) ?? m));
}

/* ---------- live page ---------- */
const ATTRS = ["placeholder", "aria-label", "title", "alt"];
function doEl(el: Element) {
  for (const a of ATTRS) { const v = el.getAttribute(a); if (v && AR.test(v)) el.setAttribute(a, tr(v)); }
}
function doText(n: Node) {
  const v = n.nodeValue;
  if (v && AR.test(v)) { const t = tr(v); if (t !== v) n.nodeValue = t; }
}
const skip = (el: Element | null) => !!el?.closest("script,style,[data-noi18n]");
function walk(root: Node) {
  if (root.nodeType === 3) { if (!skip(root.parentElement)) doText(root); return; }
  if (root.nodeType !== 1 || skip(root as Element)) return;
  doEl(root as Element);
  const w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => n.nodeType === 1 && (n as Element).matches("script,style,[data-noi18n]") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
  });
  for (let n = w.nextNode(); n; n = w.nextNode()) n.nodeType === 3 ? doText(n) : doEl(n as Element);
}

/** language button: put an element with data-lang-spot where it should go */
function mountToggle() {
  document.querySelectorAll<HTMLElement>("[data-lang-spot]").forEach((spot) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "lang-btn";
    b.dataset.noi18n = "";
    b.lang = isEn ? "ar" : "en";
    b.textContent = isEn ? "العربية" : "English";
    b.setAttribute("aria-label", isEn ? "التبديل إلى العربية" : "Switch to English");
    b.addEventListener("click", () => setLang(isEn ? "ar" : "en"));
    spot.replaceWith(b);
  });
}

mountToggle();
if (isEn) {
  document.documentElement.lang = "en";
  document.documentElement.dir = "ltr";
  document.title = tr(document.title);
  walk(document.body);
  new MutationObserver((list) => {
    for (const m of list) {
      if (m.type === "childList") m.addedNodes.forEach(walk);
      else if (m.type === "characterData") { if (!skip(m.target.parentElement)) doText(m.target); }
      else if (m.target.nodeType === 1 && !skip(m.target as Element)) doEl(m.target as Element);
    }
  }).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  // the title can change too
  new MutationObserver(() => { const t = tr(document.title); if (t !== document.title) document.title = t; })
    .observe(document.querySelector("title")!, { childList: true, characterData: true, subtree: true });
}
document.documentElement.classList.remove("i18n-pending");
