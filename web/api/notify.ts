/**
 * Telegram notification for the team: a new waste listing, or a request to get in touch.
 * Runs on the server (a Vercel function in production, a Vite middleware locally; see vite.config.ts), because the bot
 * token must never reach the browser: anyone holding it controls the bot.
 * Needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in the environment (web/.env.local locally, never committed).
 * The message is built here from checked fields, so a caller cannot send free text.
 */
declare const process: { env: Record<string, string | undefined> };

export interface Notice {
  type: "listing" | "buyer-contact" | "offer-contact";
  material: string;
  tons: number;
  city: string;
  /** who did it (account name, or ضيف) */
  by: string;
  phone?: string;
  /** buyer-contact: which buyer */
  buyer?: string;
  /** offer-contact: who offers the waste */
  seller?: string;
  /** an example offer or buyer, not a real person */
  demo?: boolean;
  /** listing: estimated electricity, kWh */
  kwh?: { low: number; likely: number; high: number };
}

const TITLES: Record<Notice["type"], string> = {
  "listing": "🆕 عرض مخلفات جديد",
  "buyer-contact": "📨 صاحب مخلفات يطلب التواصل مع مشترٍ",
  "offer-contact": "🤝 طلب تواصل على عرض مخلفات",
};

/** one short line of plain text: no line breaks, links or @mentions that could ride in through a name */
const clean = (v: unknown, max = 60) => (typeof v === "string" ? v : "")
  .replace(/[\u0000-\u001f\u007f\u2028\u2029]+/g, " ")
  .replace(/(?:https?:\/\/|www\.|t\.me\/)\S*|\b[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}\b\S*|@/gi, "")
  .replace(/\s+/g, " ").trim().slice(0, max);
const num = (n: number) => n.toLocaleString("ar-SA", { maximumFractionDigits: 1 });
const amount = (v: unknown, max: number) => (typeof v === "number" && v > 0 && v <= max ? v : null);

/** the Arabic message for a notice, or null when the notice is not valid */
export function message(input: unknown): string | null {
  const n = (input ?? {}) as Partial<Notice>;
  if (!n.type || !Object.hasOwn(TITLES, n.type)) return null;
  const material = clean(n.material), city = clean(n.city, 30), by = clean(n.by, 40) || "بدون اسم";
  const tons = amount(n.tons, 100000);
  if (!material || !city || tons == null) return null;
  // phone numbers stay in 0-9 so Telegram makes them tappable
  const phone = typeof n.phone === "string" && /^(05\d{8}|9665\d{8})$/.test(n.phone) ? n.phone : "";

  const lines = [`${TITLES[n.type]} — مُفكِّك`, ""];
  if (n.type === "buyer-contact") lines.push(`🏭 المشتري: ${clean(n.buyer)}${n.demo ? " (مثال توضيحي)" : ""}`);
  lines.push(`📦 المادة: ${material}`, `⚖️ الكمية: ${num(tons)} طن`, `📍 المدينة: ${city}`);
  if (n.type === "offer-contact") lines.push(`🏷 العارض: ${clean(n.seller, 40)}`, `👤 طالب التواصل: ${by}`);
  else lines.push(`👤 صاحب المخلفات: ${by}`);
  if (phone) lines.push(`📞 للتواصل: ${phone}`);
  const k = n.kwh;
  if (k && amount(k.low, 1e12) && amount(k.likely, 1e12) && amount(k.high, 1e12))
    lines.push(`⚡ كهرباء تقريبية: ${num(Math.round(k.likely))} كيلوواط ساعة (من ${num(Math.round(k.low))} إلى ${num(Math.round(k.high))})`);
  if (n.type === "offer-contact" && n.demo) lines.push("", "ℹ️ عرض تجريبي، ما وراه عارض حقيقي.");
  lines.push("", `🕒 ${new Date().toLocaleString("ar-SA-u-ca-gregory", { timeZone: "Asia/Riyadh", dateStyle: "medium", timeStyle: "short" })}`);
  return lines.join("\n");
}

/* a public endpoint: cap how fast it can fill the chat (per server instance) */
const sent: number[] = [];
const PER_MINUTE = 20;

const reply = (status: number, ok: boolean, error?: string) => Response.json({ ok, error }, { status });

export async function POST(request: Request): Promise<Response> {
  // only pages of this site: a browser always states the origin of a POST
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  let origin = "";
  try { origin = new URL(request.headers.get("origin") ?? "").host; } catch { /* missing or malformed */ }
  if (!host || origin !== host) return reply(403, false, "origin");
  if (!request.headers.get("content-type")?.startsWith("application/json")) return reply(415, false, "type");

  const token = process.env.TELEGRAM_BOT_TOKEN, chat = process.env.TELEGRAM_CHAT_ID;
  if (!token || !chat) return reply(503, false, "not-configured");

  const raw = await request.text();
  if (raw.length > 4000) return reply(413, false, "size");
  let text: string | null = null;
  try { text = message(JSON.parse(raw)); } catch { /* not JSON */ }
  if (!text) return reply(400, false, "fields");

  const now = Date.now();
  while (sent.length && now - sent[0] > 60_000) sent.shift();
  if (sent.length >= PER_MINUTE) return reply(429, false, "busy");
  sent.push(now);

  try {
    const res = await fetch(`https://api.telegram.org/bot${token}/sendMessage`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ chat_id: chat, text, link_preview_options: { is_disabled: true } }),
      signal: AbortSignal.timeout(8000),
    });
    return res.ok ? reply(200, true) : reply(502, false, `telegram-${res.status}`);
  } catch {
    return reply(502, false, "telegram-unreachable");
  }
}
