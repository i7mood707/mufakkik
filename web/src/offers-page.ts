/** Offers page (analyst side): waste offers to analyse in the lab. See offers.ts for where the offers come from. */
import "./i18n";
import { requireSession, mountUserMenu } from "./session";
import { type Offer, makeOffers, savedOffers, offerCard, runnableNames, sendToLab, lastOffer } from "./offers";

const session = requireSession();
mountUserMenu(document.getElementById("user")!, session);

const host = document.getElementById("offers")!;
// generated offers only use materials whose first sample has published moisture, so a run never needs a guessed value
const runnable = runnableNames();
// a new set on every visit, except when coming back from analysing one of them in the lab (keeps "contacted" visible)
const GKEY = "mufakkik.generated";
const fromLab = document.referrer && new URL(document.referrer).pathname === "/lab.html";
const kept = (): Offer[] | null => { try { return JSON.parse(sessionStorage.getItem(GKEY) ?? "null"); } catch { return null; } };
let generated: Offer[] = (fromLab && kept()) || makeOffers(runnable, 8);
const keep = () => sessionStorage.setItem(GKEY, JSON.stringify(generated));
keep();
const all = () => [...savedOffers(), ...generated];
const draw = () => { const last = lastOffer()?.id; host.innerHTML = all().map((o) => offerCard(o, o.id === last)).join(""); };

document.getElementById("offers-new")!.addEventListener("click", () => { generated = makeOffers(runnable, 8); keep(); draw(); });
host.addEventListener("click", (e) => {
  const card = (e.target as HTMLElement).closest<HTMLElement>(".offer");
  if (!card || !(e.target as HTMLElement).closest(".of-run")) return;
  const o = all().find((x) => x.id === card.dataset.id);
  if (o) sendToLab(o);
});
draw();
