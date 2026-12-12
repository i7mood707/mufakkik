/** Tell the team on Telegram, through our own server function (api/notify.ts). The browser never sees the bot token. */
import type { Notice } from "../api/notify";

/** true only when Telegram accepted the message */
export async function notify(notice: Notice): Promise<boolean> {
  try {
    const res = await fetch("/api/notify", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(notice),
      keepalive: true, // still sent if the visitor leaves the page at once
    });
    return res.ok && (await res.json()).ok === true;
  } catch {
    return false;
  }
}

export const SENT_AR = "وصل إشعار لفريق مُفكِّك على تليجرام ✓";
export const FAILED_AR = "تعذّر إرسال الإشعار على تليجرام.";
