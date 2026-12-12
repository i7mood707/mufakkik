/**
 * English option for the whole site. The pages are written in Arabic; in English mode this module translates what is
 * on screen (text and a few attributes) from the table in i18n-en.ts, and keeps translating whatever the page adds
 * later (results, cards, menus). Numbers inside a sentence are matched as placeholders, so "2925 Nm³ هواء لكميتك" and
 * "975 Nm³ هواء لكميتك" use one entry. Material names come from lib/feedstock-ar.ts (Arabic name -> source English name).
 * In Arabic mode it does one thing: the pages and the code write 0-9, and what is shown gets Arabic-Indic digits.
 * Mark anything that must keep 0-9 (phone numbers, equations, citations) with translate="no".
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

/* ---------- digits follow the language ---------- */
const toAr = (d: string) => "٠١٢٣٤٥٦٧٨٩"[+d];
/** whole numbers that are not glued to a Latin word or a URL: CO2, 3D and doi.org/10.3390 stay as they are */
const NUMBER = /(?<![A-Za-z_\d.,\/])\d+(?:[.,]\d+)*(?![A-Za-z_\d]|[.,]\d)/g;
export const arDigits = (s: string) => s
  .replace(NUMBER, (n) => n.replace(/\d/g, toAr).replace(/,/g, "٬").replace(/\./g, "٫"))
  .replace(/([٠-٩])%/g, "$1٪").replace(/([٠-٩])\s?°C/g, "$1°م");
/** for text the page observer cannot reach (canvas, attribute values, messages) */
export const localDigits = (s: string) => (isEn ? s : arDigits(s));
/** the number typed in a field, in Arabic or Western digits; NaN when empty or not a number */
export const readNum = (s: string) =>
  s.trim() ? Number(digits(s.trim()).replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x6f0))) : NaN;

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
const SKIP = "script,style,textarea,code,[data-noi18n],[translate=no]";
function doEl(el: Element) {
  for (const a of ATTRS) {
    const v = el.getAttribute(a);
    if (!v || !AR.test(v)) continue;
    const t = isEn ? tr(v) : arDigits(v);
    if (t !== v) el.setAttribute(a, t);
  }
}
/** a range of numbers only ("1,898 – 2,980") is marked left-to-right in the pages; Arabic reads it right to left */
const RANGE = /^\s*[٠-٩٫٬]+(?:\s*[–—]\s*[٠-٩٫٬]+)+\s*$/;
function doText(n: Node) {
  const v = n.nodeValue;
  if (!v) return;
  const t = !isEn ? arDigits(v) : AR.test(v) ? tr(v) : v;
  if (t === v) return;
  n.nodeValue = t;
  const box = !isEn && n.parentElement?.closest('[dir="ltr"]');
  if (box && RANGE.test(box.textContent ?? "")) box.setAttribute("dir", "rtl");
}
const skip = (el: Element | null) => !!el?.closest(SKIP);
function walk(root: Node) {
  if (root.nodeType === 3) { if (!skip(root.parentElement)) doText(root); return; }
  if (root.nodeType !== 1 || skip(root as Element)) return;
  doEl(root as Element);
  const w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => n.nodeType === 1 && (n as Element).matches(SKIP) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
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

/** Arabic mode: number fields (marked data-num) also show Arabic-Indic digits; read them with readNum */
function arabicField(input: HTMLInputElement) {
  const value = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!;
  const show = (v: string) => v.replace(/\d/g, toAr).replace(/\./g, "٫");
  Object.defineProperty(input, "value", {
    get: () => value.get!.call(input),
    set: (v) => value.set!.call(input, show(String(v))),
  });
  input.addEventListener("input", () => {
    const at = input.selectionStart;
    input.value = input.value;
    input.setSelectionRange(at, at);
  });
  input.value = input.value;
}

mountToggle();
if (isEn) {
  document.documentElement.lang = "en";
  document.documentElement.dir = "ltr";
  document.title = tr(document.title);
} else document.querySelectorAll<HTMLInputElement>("input[data-num]").forEach(arabicField);
walk(document.body);
new MutationObserver((list) => {
  for (const m of list) {
    if (m.type === "childList") m.addedNodes.forEach(walk);
    else if (m.type === "characterData") { if (!skip(m.target.parentElement)) doText(m.target); }
    else if (m.target.nodeType === 1 && !skip(m.target as Element)) doEl(m.target as Element);
  }
}).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
if (isEn) {
  // the title can change too
  new MutationObserver(() => { const t = tr(document.title); if (t !== document.title) document.title = t; })
    .observe(document.querySelector("title")!, { childList: true, characterData: true, subtree: true });
}
document.documentElement.classList.remove("i18n-pending");
