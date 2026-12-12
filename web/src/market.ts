/**
 * Seller side (demo): value of a waste lot and matching buyers.
 * Energy comes from each material's published analysis (lib/feedstock); the conversion to electricity and diesel uses
 * stated rough assumptions. Buyers and prices are illustrative examples, not real companies or offers.
 */
import { readNum, isEn } from "./i18n";
import { notify, SENT_AR, FAILED_AR } from "./notify";
import { MEASURED, type MeasuredFeedstock } from "../lib/feedstock";
import { feedstockAr } from "../lib/feedstock-ar";
import { lhvWet, MJ_PER_KWH } from "../lib/hhv";
import { enhanceSelect, MATERIAL_GROUPS } from "./picker";
import { requireSession, mountUserMenu } from "./session";
import { waLink } from "./offers";

const session = requireSession();
mountUserMenu(document.getElementById("user")!, session);

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const ar = (n: number, d = 0) => n.toLocaleString("ar-SA", { maximumFractionDigits: d });
const esc = (t: string) => t.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

/* ---------- assumptions (shown in the footer and under the numbers) ---------- */
const ASSUMED_MC = 10;                       // % moisture when the source did not publish one
// share of the material's energy that ends up in the gas: about what the lab's model predicts for most materials
const GAS_SHARE = { low: 0.5, likely: 0.55, high: 0.6 };
const ENGINE_EFF = { low: 0.2, likely: 0.25, high: 0.3 }; // small engine-generator, gas to electricity
const KWH_PER_L_DIESEL = 3.3;                // electricity a small diesel generator makes per litre

/* ---------- materials ---------- */
const byName = new Map<string, MeasuredFeedstock[]>();
for (const m of MEASURED) byName.set(m.name, [...(byName.get(m.name) ?? []), m]);
const names = [...byName.keys()].sort((a, b) => feedstockAr(a).localeCompare(feedstockAr(b), "ar"));
const feedSel = $<HTMLSelectElement>("m-feed");
feedSel.innerHTML = names.map((n) => `<option value="${n}">${feedstockAr(n)} — ${n}</option>`).join("");
feedSel.value = names.find((n) => n === "date palm frond midrib") ?? names[0];
enhanceSelect(feedSel, { search: true, groups: MATERIAL_GROUPS });
const groupOf = (name: string) => MATERIAL_GROUPS.find((g) => g.test.test(name))?.label ?? "أخرى";

/* ---------- cities ---------- */
const CITIES: [string, string][] = [
  ["الرياض", "الوسطى"], ["القصيم", "الوسطى"], ["الخرج", "الوسطى"], ["الأحساء", "الشرقية"], ["الدمام", "الشرقية"],
  ["القطيف", "الشرقية"], ["جدة", "الغربية"], ["مكة المكرمة", "الغربية"], ["المدينة المنورة", "الغربية"],
  ["الطائف", "الغربية"], ["تبوك", "الشمالية"], ["حائل", "الشمالية"], ["الجوف", "الشمالية"],
  ["أبها", "الجنوبية"], ["جازان", "الجنوبية"], ["نجران", "الجنوبية"],
];
const region = new Map(CITIES);
const citySel = $<HTMLSelectElement>("m-city");
citySel.innerHTML = CITIES.map(([c, r]) => `<option value="${c}">${c} — منطقة ${r}</option>`).join("");
enhanceSelect(citySel, { search: true, placeholder: "ابحث عن مدينة…" });

/* ---------- example buyers (illustrative) ---------- */
interface Buyer { name: string; kind: string; city: string; accepts: string[]; maxTons: number; price: [number, number] }
const BUYERS: Buyer[] = [
  { name: "وحدة تغويز زراعية", kind: "تغويز — كهرباء", city: "القصيم", accepts: ["النخيل", "مخلفات المحاصيل"], maxTons: 40, price: [60, 110] },
  { name: "مصنع فحم حيوي", kind: "انحلال حراري — فحم حيوي", city: "الأحساء", accepts: ["النخيل", "القشور والنوى", "الخشب والنشارة"], maxTons: 80, price: [90, 150] },
  { name: "محطة طاقة من المخلفات", kind: "حرق — بخار وكهرباء", city: "الرياض", accepts: ["الخشب والنشارة", "اللحاء", "مخلفات المحاصيل", "النخيل"], maxTons: 200, price: [40, 80] },
  { name: "مختبر أبحاث الوقود الحيوي", kind: "تغويز — هيدروجين", city: "جدة", accepts: ["النخيل", "القشور والنوى", "مخلفات الفاكهة"], maxTons: 5, price: [120, 200] },
  { name: "مزرعة تشغّل مغوّزًا خاصًا", kind: "تغويز — كهرباء خارج الشبكة", city: "الخرج", accepts: ["النخيل", "مخلفات المحاصيل"], maxTons: 15, price: [50, 90] },
  { name: "مصنع زيت حيوي", kind: "انحلال حراري — زيت حيوي", city: "الدمام", accepts: ["الخشب والنشارة", "القشور والنوى", "اللحاء"], maxTons: 60, price: [80, 130] },
  { name: "تعاونية تدوير زراعي", kind: "تجميع وتجهيز", city: "المدينة المنورة", accepts: ["النخيل", "مخلفات الفاكهة", "مخلفات المحاصيل"], maxTons: 30, price: [30, 70] },
  { name: "مصنع طوب يعمل بالكتلة الحيوية", kind: "حرق — حرارة صناعية", city: "حائل", accepts: ["الخشب والنشارة", "القشور والنوى", "مخلفات المحاصيل"], maxTons: 50, price: [45, 85] },
];

/* ---------- value ---------- */
function value(name: string, tons: number) {
  const samples = byName.get(name)!;
  const s = samples.find((x) => x.moisturePct != null) ?? samples[0];
  const assumed = s.moisturePct == null;
  const mc = s.moisturePct ?? ASSUMED_MC;
  const lhv = lhvWet(s.ultimateDry, mc, s.hhvMJPerKgDry); // MJ per kg as received
  const fuelKWh = (tons * 1000 * lhv) / MJ_PER_KWH;
  const elecFrom = (k: "low" | "likely" | "high") => fuelKWh * GAS_SHARE[k] * ENGINE_EFF[k];
  const elec = { low: elecFrom("low"), likely: elecFrom("likely"), high: elecFrom("high") };
  const diesel = { low: elec.low / KWH_PER_L_DIESEL, likely: elec.likely / KWH_PER_L_DIESEL, high: elec.high / KWH_PER_L_DIESEL };
  return { mc, assumed, lhv, fuelKWh, elec, diesel };
}

function matches(name: string, city: string, tons: number) {
  const g = groupOf(name);
  return BUYERS.filter((b) => b.accepts.includes(g))
    .map((b) => ({ b, near: b.city === city ? 2 : region.get(b.city) === region.get(city) ? 1 : 0, fits: tons <= b.maxTons }))
    .sort((x, y) => y.near - x.near || Number(y.fits) - Number(x.fits));
}

/* ---------- greeting, quantity controls ---------- */
const hour = new Date().getHours();
$("greet").textContent = `${hour < 12 ? "صباح الخير" : "مساء الخير"}، ${session.guest && isEn ? "Guest" : session.name.split(/\s+/)[0]}`;
const tonsIn = $<HTMLInputElement>("m-tons");
const chips = $("qty-chips");
const syncChips = () => chips.querySelectorAll<HTMLButtonElement>("button").forEach((b) => b.classList.toggle("on", Number(b.dataset.v) === readNum(tonsIn.value)));
chips.addEventListener("click", (e) => {
  const b = (e.target as HTMLElement).closest<HTMLButtonElement>("button");
  if (b) { tonsIn.value = b.dataset.v!; syncChips(); }
});
document.querySelectorAll<HTMLButtonElement>(".qty-b").forEach((b) => b.addEventListener("click", () => {
  const v = Math.round(((readNum(tonsIn.value) || 0) + Number(b.dataset.d)) * 10) / 10;
  if (v < 0.1) return;
  tonsIn.value = String(v); syncChips();
}));
tonsIn.addEventListener("input", syncChips);
syncChips();

/* ---------- icons ---------- */
const IC = {
  bolt: `<svg viewBox="0 0 24 24"><path d="M13 2 4 14h7l-1 8 9-12h-7Z" /></svg>`,
  fuel: `<svg viewBox="0 0 24 24"><path d="M4 21V5a2 2 0 0 1 2-2h7a2 2 0 0 1 2 2v16M3 21h13M15 9h2a2 2 0 0 1 2 2v5a1.5 1.5 0 0 0 3 0V8l-3-3M7 8h5" /></svg>`,
  flame: `<svg viewBox="0 0 24 24"><path d="M12 22c4 0 7-2.7 7-7 0-4.5-4-7-5-11-2.5 2-3 4.5-3 6.5C9.5 9.5 8.5 8 8.5 6 6 8.5 5 11.5 5 15c0 4.3 3 7 7 7Z" /></svg>`,
  factory: `<svg viewBox="0 0 24 24"><path d="M3 21V10l6 4V10l6 4V4h4v17ZM3 21h18M7 17h2M12 17h2" /></svg>`,
  pin: `<svg viewBox="0 0 24 24"><path d="M12 21s-7-6.2-7-12a7 7 0 0 1 14 0c0 5.8-7 12-7 12Z" /><circle cx="12" cy="9" r="2.5" /></svg>`,
  box: `<svg viewBox="0 0 24 24"><path d="M21 8 12 3 3 8v8l9 5 9-5ZM3 8l9 5 9-5M12 13v8" /></svg>`,
  x: `<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6 6 18" /></svg>`,
};

/* ---------- saved listings (this browser only) ---------- */
interface Listing { id: string; name: string; tons: number; city: string; phone: string; at: number; asked: string[] }
const LKEY = "mufakkik.listings";
const load = (): Listing[] => { try { return JSON.parse(localStorage.getItem(LKEY) ?? "[]"); } catch { return []; } };
const save = (l: Listing[]) => localStorage.setItem(LKEY, JSON.stringify(l));
let current: Listing | null = null;
let sortBy: "near" | "price" = "near";

function drawMine() {
  const list = load();
  $("k-list").textContent = ar(list.length);
  $("k-tons").textContent = ar(list.reduce((s, l) => s + l.tons, 0), 1);
  $("k-req").textContent = ar(list.reduce((s, l) => s + l.asked.length, 0));
  $("mine-wrap").hidden = !list.length;
  $("mine-count").textContent = ar(list.length);
  $("mine").innerHTML = list.map((l) => `
    <div class="ml${current?.id === l.id ? " on" : ""}" data-id="${l.id}" role="button" tabindex="0">
      <b>${feedstockAr(l.name)}</b>
      <span>${ar(l.tons, 1)} طن — ${esc(l.city)}</span>
      ${l.asked.length ? `<em>${ar(l.asked.length)} طلب تواصل</em>` : `<span>لا طلبات بعد</span>`}
      <button type="button" class="ml-del" aria-label="حذف الإعلان">${IC.x}</button>
    </div>`).join("");
}
function openListing(id: string, del: boolean) {
  const list = load();
  const l = list.find((x) => x.id === id);
  if (!l) return;
  if (del) {
    save(list.filter((x) => x.id !== l.id));
    if (current?.id === l.id) { current = null; $("m-results").innerHTML = `<div class="b-none">حُذف الإعلان. أضف إعلانًا جديدًا من النموذج.</div>`; }
    drawMine();
    return;
  }
  feedSel.value = l.name; citySel.value = l.city;
  tonsIn.value = String(l.tons); syncChips(); $<HTMLInputElement>("m-phone").value = l.phone;
  current = l;
  show(l);
  $("m-results").scrollIntoView({ behavior: "smooth", block: "start" });
}
$("mine").addEventListener("click", (e) => {
  const card = (e.target as HTMLElement).closest<HTMLElement>(".ml");
  if (card) openListing(card.dataset.id!, !!(e.target as HTMLElement).closest(".ml-del"));
});
$("mine").addEventListener("keydown", (e) => {
  const card = (e.target as HTMLElement).closest<HTMLElement>(".ml");
  if (card && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); openListing(card.dataset.id!, false); }
});

/* ---------- results ---------- */
function buyerCard(l: Listing, { b, near, fits }: ReturnType<typeof matches>[number], i: number) {
  const sent = l.asked.includes(b.name);
  const worth = [b.price[0] * l.tons, b.price[1] * l.tons];
  return `
    <article class="buyer" style="--i:${i}">
      <span class="b-av">${IC.factory}</span>
      <div class="b-main">
        <div class="b-name"><h3>${b.name}</h3>${near ? `<span class="near n${near}">${near === 2 ? "في مدينتك" : "في منطقتك"}</span>` : ""}</div>
        <div class="b-meta">
          <span>${IC.flame}${b.kind}</span>
          <span>${IC.pin}${b.city}</span>
          <span>${IC.box}حتى ${ar(b.maxTons)} طن شهريًا</span>
        </div>
        ${fits ? "" : `<div class="b-meta b-warn">كميتك أكبر مما يستقبله شهريًا، ويمكن البيع على دفعات.</div>`}
      </div>
      <div class="b-side">
        <div class="b-price">${ar(b.price[0])}–${ar(b.price[1])} ريال/طن<b>${ar(worth[0])}–${ar(worth[1])} ريال</b></div>
        <button type="button" class="b-ask${sent ? " sent" : ""}" data-b="${b.name}">${sent ? "أُرسل الطلب ✓" : "اطلب التواصل"}</button>
      </div>
    </article>`;
}

function show(l: Listing, animate = true) {
  const v = value(l.name, l.tons);
  let found = matches(l.name, l.city, l.tons);
  if (sortBy === "price") found = [...found].sort((x, y) => y.b.price[1] - x.b.price[1]);
  const box = $("m-results");
  box.innerHTML = `
    <div class="lot">
      <div class="lot-t"><h2>${feedstockAr(l.name)}</h2></div>
      <div class="lot-tags"><span class="tag">${ar(l.tons, 1)} طن</span><span class="tag">${esc(l.city)}</span><span class="tag ok">الإعلان محفوظ</span></div>
    </div>
    <div class="value">
      <div class="v main"><span class="v-ic">${IC.bolt}</span><span>كهرباء تقريبية</span>
        <b>${ar(v.elec.likely)}<small>كيلوواط ساعة</small></b><span class="rng">المدى ${ar(v.elec.low)} – ${ar(v.elec.high)}</span></div>
      <div class="v"><span class="v-ic">${IC.fuel}</span><span>ديزل موفّر</span>
        <b>${ar(v.diesel.likely)}<small>لتر</small></b><span class="rng">المدى ${ar(v.diesel.low)} – ${ar(v.diesel.high)}</span></div>
      <div class="v"><span class="v-ic">${IC.flame}</span><span>الطاقة في المادة</span>
        <b>${ar(v.fuelKWh / 1000, 1)}<small>ميغاواط ساعة</small></b><span class="rng">قبل التحويل</span></div>
    </div>
    <p class="v-note">القيمة الحرارية من التحليل المنشور لهذه المادة${v.assumed ? `، مع رطوبة مفترضة ${ar(ASSUMED_MC)}٪ لأن المصدر لم ينشرها` : `، برطوبة ${ar(v.mc, 1)}٪`}. التحويل إلى كهرباء وديزل تقديري.</p>

    <div class="buyers-bar">
      <h2>مشترون مناسبون <span class="count">${ar(found.length)}</span></h2>
      ${found.length > 1 ? `<div class="seg" role="group" aria-label="ترتيب المشترين">
        <button type="button" data-sort="near" class="${sortBy === "near" ? "on" : ""}">الأقرب</button>
        <button type="button" data-sort="price" class="${sortBy === "price" ? "on" : ""}">أعلى سعر</button></div>` : ""}
    </div>
    ${found.length ? `<div class="buyers">${found.map((m, i) => buyerCard(l, m, i)).join("")}</div>`
      : `<div class="b-none">لا يوجد مشترٍ تجريبي لهذا النوع حاليًا.</div>`}`;
  if (animate) { box.classList.remove("res-in"); void box.offsetWidth; box.classList.add("res-in"); }
  else box.classList.remove("res-in");
  drawMine();
}

$("m-results").addEventListener("click", (e) => {
  const t = e.target as HTMLElement;
  const s = t.closest<HTMLButtonElement>("[data-sort]");
  if (s && current) { sortBy = s.dataset.sort as typeof sortBy; show(current, false); return; }
  const btn = t.closest<HTMLButtonElement>(".b-ask");
  if (!btn || !current || btn.classList.contains("sent")) return;
  const list = load();
  const l = list.find((x) => x.id === current!.id);
  if (!l) return;
  l.asked.push(btn.dataset.b!);
  save(list);
  current = l;
  btn.classList.add("sent");
  btn.textContent = "أُرسل الطلب ✓";
  drawMine();
  tell(notify({ type: "buyer-contact", buyer: btn.dataset.b!, demo: true, material: feedstockAr(l.name), tons: l.tons, city: l.city, phone: intlFree(l.phone), by: session.name }));
});

$("listing").addEventListener("submit", (e) => {
  e.preventDefault();
  const tons = readNum(tonsIn.value);
  const err = $("m-err");
  err.textContent = !(tons > 0) ? "أدخل الكمية بالطن." : tons > 100000 ? "الكمية كبيرة جدًا." : "";
  if (err.textContent) return;
  // Arabic-Indic and Persian digits → 0-9
  const phone = $<HTMLInputElement>("m-phone").value.trim().replace(/[٠-٩۰-۹]/g, (d) => String(d.charCodeAt(0) % 16));
  if (phone && !waLink(phone, "")) { err.textContent = "رقم التواصل غير صحيح: اكتبه بصيغة 05xxxxxxxx أو اتركه فارغًا."; return; }
  const l: Listing = {
    id: Math.random().toString(36).slice(2, 9), name: feedSel.value, tons, city: citySel.value,
    phone, at: Date.now(), asked: [],
  };
  save([l, ...load()]);
  current = l;
  sortBy = "near";
  show(l);
  if (innerWidth <= 1000) $("m-results").scrollIntoView({ behavior: "smooth", block: "start" });
  const { low, likely, high } = value(l.name, l.tons).elec;
  tell(notify({ type: "listing", material: feedstockAr(l.name), tons: l.tons, city: l.city, phone: intlFree(l.phone), by: session.name, kwh: { low, likely, high } }));
});

/** the phone as the message wants it: digits only */
const intlFree = (phone: string) => phone.replace(/\D/g, "");
/** say whether the team really got the message */
let hideNote = 0;
async function tell(sending: Promise<boolean>) {
  const note = $("m-sent");
  note.textContent = "";
  const ok = await sending;
  note.textContent = ok ? SENT_AR : FAILED_AR;
  note.classList.toggle("bad", !ok);
  clearTimeout(hideNote);
  hideNote = window.setTimeout(() => { note.textContent = ""; }, 5000);
}

drawMine();
