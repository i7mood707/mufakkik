/**
 * Waste offers for the analyst (demo). Two sources:
 *  - listings a seller saved in the market page of this browser (localStorage "mufakkik.listings"), and
 *  - generated example offers, new on every visit. These are made-up sellers, quantities and cities only:
 *    the material is always one with a published analysis AND published moisture, so the model never needs a
 *    value that is not in the data. They carry no phone number, and contacting them sends nothing.
 */
import { feedstockAr } from "../lib/feedstock-ar";
import { MATERIAL_GROUPS } from "./picker";

export interface Offer {
  id: string; name: string; tons: number; city: string; seller: string;
  at: number; phone: string; real: boolean;
}

const CITIES = ["الرياض", "القصيم", "الخرج", "الأحساء", "الدمام", "القطيف", "جدة", "مكة المكرمة", "المدينة المنورة",
  "الطائف", "تبوك", "حائل", "الجوف", "أبها", "جازان", "نجران"];
/** who would plausibly hold this material; first matching rule wins */
const SELLERS: [RegExp, string[]][] = [
  [/date palm/, ["مزرعة نخيل", "مصنع تمور"]],
  [/palm|empty fruit bunch/, ["مصنع زيوت نباتية"]],
  [/olive/, ["معصرة زيتون"]],
  [/grape|vine/, ["مزرعة عنب", "مصنع عصائر"]],
  [/orange|pineapple|peel/, ["مصنع عصائر", "سوق خضار وفواكه"]],
  [/apricot|peach|prune/, ["مصنع مربيات", "مصنع تعليب فواكه"]],
  [/cotton/, ["محلج قطن"]],
  [/sunflower|peanut|almond|hazelnut|pistachio|walnut|coconut|cacao/, ["مصنع تعبئة مكسرات", "محمصة"]],
  [/bagasse/, ["مصنع سكر"]],
  [/wheat|barley|oat/, ["مزرعة قمح وشعير", "مزرعة أعلاف"]],
  [/corn/, ["مزرعة ذرة"]],
  [/grass|bamboo|reed/, ["مزرعة أعلاف", "مشتل"]],
  [/demolition/, ["مقاول هدم", "ساحة مخلفات بناء"]],
  [/torrefied/, ["مصنع وقود حيوي"]],
  [/bark/, ["منشرة أخشاب", "مشتل أشجار"]],
  [/sawdust|wood|forest/, ["منشرة أخشاب", "ورشة نجارة", "مصنع أثاث"]],
];
const sellerFor = (name: string) => SELLERS.find(([re]) => re.test(name))?.[1] ?? ["منشأة زراعية"];
export const groupOf = (name: string) => MATERIAL_GROUPS.find((g) => g.test.test(name))?.label ?? "أخرى";

const pick = <T>(a: T[]) => a[Math.floor(Math.random() * a.length)];

/** `n` new example offers drawn from `names` (materials the lab can run without asking for moisture) */
export function makeOffers(names: string[], n: number): Offer[] {
  const pool = [...names].sort(() => Math.random() - 0.5);
  const now = Date.now();
  return Array.from({ length: Math.min(n, pool.length) }, (_, i) => {
    const name = pool[i];
    return {
      id: "g" + Math.random().toString(36).slice(2, 9), name, city: pick(CITIES), seller: pick(sellerFor(name)),
      tons: Math.round((1 + Math.random() ** 2 * 59) * 2) / 2, // mostly small lots, a few large ones
      at: now - Math.floor(Math.random() * 72 * 3600e3), phone: "", real: false,
    };
  }).sort((a, b) => b.at - a.at);
}

/* ---------- listings saved by the market page (same browser) ---------- */
interface Listing { id: string; name: string; tons: number; city: string; phone: string; at: number; asked: string[] }
const LKEY = "mufakkik.listings";
const loadListings = (): Listing[] => { try { return JSON.parse(localStorage.getItem(LKEY) ?? "[]"); } catch { return []; } };

export const savedOffers = (): Offer[] => loadListings().map((l) => ({
  id: l.id, name: l.name, tons: l.tons, city: l.city, seller: "صاحب مخلفات من السوق", at: l.at, phone: l.phone, real: true,
}));

/* ---------- contact requests ---------- */
const CKEY = "mufakkik.contacted";
const contactedIds = (): string[] => { try { return JSON.parse(sessionStorage.getItem(CKEY) ?? "[]"); } catch { return []; } };
export const isContacted = (o: Offer) => contactedIds().includes(o.id);
/** remember the request; for a real listing also add it to the listing so the seller sees it in the market page */
export function contact(o: Offer, analyst: string) {
  if (isContacted(o)) return;
  sessionStorage.setItem(CKEY, JSON.stringify([...contactedIds(), o.id]));
  if (!o.real) return;
  const list = loadListings();
  const l = list.find((x) => x.id === o.id);
  if (l && !l.asked.includes(`محلل: ${analyst}`)) { l.asked.push(`محلل: ${analyst}`); localStorage.setItem(LKEY, JSON.stringify(list)); }
}
/** WhatsApp link for a Saudi mobile typed as 05xxxxxxxx (or already 9665…); null when there is no usable number */
export function waLink(phone: string, text: string) {
  const d = phone.replace(/\D/g, "");
  const intl = /^05\d{8}$/.test(d) ? "966" + d.slice(1) : /^9665\d{8}$/.test(d) ? d : null;
  return intl ? `https://wa.me/${intl}?text=${encodeURIComponent(text)}` : null;
}

/* ---------- drawing ---------- */
const esc = (t: string) => t.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
export const tonsText = (t: number) => `${Number.isInteger(t) ? t : t.toFixed(1)} طن`;
export function ago(at: number) {
  const h = Math.floor((Date.now() - at) / 3600e3);
  if (h < 1) return "قبل دقائق";
  if (h < 24) return h === 1 ? "قبل ساعة" : h === 2 ? "قبل ساعتين" : h <= 10 ? `قبل ${h} ساعات` : `قبل ${h} ساعة`;
  const d = Math.floor(h / 24);
  return d === 1 ? "قبل يوم" : d === 2 ? "قبل يومين" : `قبل ${d} أيام`;
}

export function offerCard(o: Offer, active: boolean) {
  const done = isContacted(o);
  return `
    <article class="offer${active ? " on" : ""}" data-id="${o.id}">
      <div class="of-top">
        <span class="of-group">${groupOf(o.name)}</span>
        <span class="of-ago">${o.real ? "من السوق · " : ""}${ago(o.at)}</span>
      </div>
      <h3>${feedstockAr(o.name)}</h3>
      <p class="of-en" dir="ltr">${esc(o.name)}</p>
      <dl class="of-facts">
        <div><dt>الكمية</dt><dd>${tonsText(o.tons)}</dd></div>
        <div><dt>المدينة</dt><dd>${esc(o.city)}</dd></div>
        <div><dt>العارض</dt><dd>${esc(o.seller)}</dd></div>
      </dl>
      <div class="of-act">
        <button type="button" class="of-run">حلّل هذا العرض</button>
        ${done ? `<span class="of-done">تم طلب التواصل</span>` : ""}
      </div>
    </article>`;
}

/** strip shown above the results when they belong to an offer */
export function offerHead(o: Offer) {
  const done = isContacted(o);
  return `
    <div class="offer-head" data-id="${o.id}">
      <div class="oh-t">
        <span>تحليل عرض ${o.real ? "من السوق" : "تجريبي"}</span>
        <b>${feedstockAr(o.name)} · ${tonsText(o.tons)}</b>
        <small>${esc(o.seller)} في ${esc(o.city)}</small>
      </div>
      <button type="button" class="oh-contact"${done ? " disabled" : ""}>${done ? "تم طلب التواصل" : "تواصل مع العارض"}</button>
    </div>
    <div class="oh-sent"${done ? "" : " hidden"}>${contactNote(o)}</div>`;
}
export function contactNote(o: Offer) {
  if (!o.real) return "أُرسل طلب التواصل. هذا عرض تجريبي، فلم يُرسل شيء فعليًا.";
  const link = waLink(o.phone, `السلام عليكم، شفت عرضك في مُفكِّك: ${feedstockAr(o.name)}، ${tonsText(o.tons)} في ${o.city}. حاب أتواصل معك بخصوصه.`);
  return `أُرسل طلب التواصل، ويظهر للعارض في صفحة السوق.${link ? ` <a href="${link}" target="_blank" rel="noopener">راسله على واتساب</a>` : o.phone ? ` رقمه: <bdi dir="ltr">${esc(o.phone)}</bdi>` : ""}`;
}
