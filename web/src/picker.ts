/**
 * Clean, searchable replacement for a <select>. The native select stays in the page (hidden) as the source of truth:
 * picking an option sets its value and fires "change", so the rest of the app keeps listening to the select as before.
 * Option text "عربي — English" is shown as an Arabic title with the English name beside it.
 */
export interface PickerGroup { label: string; test: RegExp }

/** Material groups, matched on the English feedstock name (the option value). */
export const MATERIAL_GROUPS: PickerGroup[] = [
  { label: "النخيل", test: /palm|empty fruit bunch/ },
  { label: "الخشب والنشارة", test: /wood|sawdust|torrefied/ },
  { label: "اللحاء", test: /bark/ },
  { label: "مخلفات الفاكهة", test: /peel|pineapple/ },
  { label: "القشور والنوى", test: /shell|husk|hull|pit|seed|kernel/ },
  { label: "مخلفات المحاصيل", test: /straw|stalk|stover|bagasse|grass|bamboo|vine|reed/ },
];

export function enhanceSelect(sel: HTMLSelectElement, opts: { search?: boolean; groups?: PickerGroup[]; placeholder?: string } = {}) {
  const root = document.createElement("div");
  root.className = "pk";
  root.innerHTML = `
    <button type="button" class="pk-btn" aria-haspopup="listbox" aria-expanded="false">
      <span class="pk-val"><b></b><small></small></span>
      <svg class="pk-chev" viewBox="0 0 20 20" aria-hidden="true"><path d="M5 8l5 5 5-5" /></svg>
    </button>
    <div class="pk-pop" hidden>
      ${opts.search ? `<div class="pk-search">
        <svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="9" cy="9" r="5.5" /><path d="M13.2 13.2 17 17" /></svg>
        <input type="text" placeholder="${opts.placeholder ?? "ابحث بالعربية أو بالإنجليزية…"}" autocomplete="off" />
        <span class="pk-count"></span>
      </div>` : ""}
      <div class="pk-list" role="listbox"></div>
    </div>`;
  sel.after(root);
  sel.classList.add("pk-native");
  sel.tabIndex = -1;
  sel.setAttribute("aria-hidden", "true");

  const btn = root.querySelector<HTMLButtonElement>(".pk-btn")!;
  const pop = root.querySelector<HTMLDivElement>(".pk-pop")!;
  const list = root.querySelector<HTMLDivElement>(".pk-list")!;
  const input = root.querySelector<HTMLInputElement>(".pk-search input");
  const count = root.querySelector<HTMLSpanElement>(".pk-count");
  // the label wrapping the select would forward clicks to the hidden select; point it at the button instead
  const label = sel.closest("label");
  label?.addEventListener("click", (e) => { if (!root.contains(e.target as Node)) { e.preventDefault(); btn.focus(); } });

  const split = (t: string) => {
    const [ar, en] = t.split(" — ");
    return { ar: ar.trim(), en: (en ?? "").trim() };
  };
  const norm = (s: string) => s.toLowerCase().replace(/[ًٌٍَُِّْـ]/g, "").replace(/[أإآ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي");

  let active = -1;
  let shown: HTMLElement[] = [];

  function syncButton() {
    const o = sel.selectedOptions[0];
    const { ar, en } = split(o?.text ?? "");
    btn.querySelector("b")!.textContent = ar;
    btn.querySelector("small")!.textContent = en;
  }

  // every typed word must be found in the name: as a substring, or (3+ letters) as letters in order inside one word,
  // so «نخل» finds «النخيل» and «قشر» finds «قشور»
  const inOrder = (word: string, q: string) => { let i = 0; for (const ch of word) if (ch === q[i]) i++; return i === q.length; };
  const matches = (hay: string, q: string) => {
    const words = hay.split(/[\s()—-]+/).map((w) => w.replace(/^ال/, ""));
    return q.split(/\s+/).every((p) => hay.includes(p) || (p.length >= 3 && words.some((w) => w[0] === p[0] && inOrder(w, p))));
  };
  const groupOf = (v: string) => opts.groups?.find((g) => g.test.test(v))?.label ?? "";

  function build() {
    const q = norm(input?.value.trim() ?? "");
    const items = [...sel.options].map((o) => ({ o, ...split(o.text) }))
      .filter((x) => !q || matches(norm(`${x.ar} ${x.en} ${x.o.value} ${groupOf(x.o.value)}`), q));
    const groups = opts.groups && !q ? opts.groups : null;
    const buckets = new Map<string, typeof items>();
    for (const it of items) {
      const g = groups ? groups.find((g) => g.test.test(it.o.value))?.label ?? "أخرى" : "";
      buckets.set(g, [...(buckets.get(g) ?? []), it]);
    }
    const order = groups ? [...groups.map((g) => g.label), "أخرى"] : [""];
    list.innerHTML = order.filter((g) => buckets.has(g)).map((g) => `
      ${g ? `<div class="pk-group">${g}<span>${buckets.get(g)!.length.toLocaleString("ar-SA")}</span></div>` : ""}
      ${buckets.get(g)!.map((it) => `
        <div class="pk-opt${it.o.value === sel.value ? " sel" : ""}" role="option" data-v="${it.o.value}" aria-selected="${it.o.value === sel.value}">
          <span class="pk-ar">${it.ar}</span>${it.en ? `<span class="pk-en">${it.en}</span>` : ""}
          <svg class="pk-tick" viewBox="0 0 20 20" aria-hidden="true"><path d="M5 10.5l3.2 3.2L15 7" /></svg>
        </div>`).join("")}`).join("")
      || `<div class="pk-empty">لا توجد مادة بهذا الاسم</div>`;
    if (count) count.textContent = q ? items.length.toLocaleString("ar-SA") : "";
    shown = [...list.querySelectorAll<HTMLElement>(".pk-opt")];
    active = Math.max(0, shown.findIndex((el) => el.dataset.v === sel.value));
    if (q) active = 0;
    mark();
  }

  /** scroll the list only (scrollIntoView would also move the page) */
  function reveal(el: HTMLElement | undefined, center = false) {
    if (!el) return;
    const top = el.offsetTop - list.offsetTop, h = el.offsetHeight;
    if (center) list.scrollTop = top - (list.clientHeight - h) / 2;
    else if (top < list.scrollTop + 6) list.scrollTop = top - 6;
    else if (top + h > list.scrollTop + list.clientHeight - 6) list.scrollTop = top + h - list.clientHeight + 6;
  }
  function mark(scroll = true) {
    shown.forEach((el, i) => el.classList.toggle("act", i === active));
    if (scroll) reveal(shown[active]);
  }

  function open() {
    if (!pop.hidden) return;
    if (input) input.value = "";
    build();
    pop.hidden = false;
    root.classList.add("open");
    btn.setAttribute("aria-expanded", "true");
    requestAnimationFrame(() => {
      root.classList.add("shown");
      (input ?? list).focus({ preventScroll: true });
      reveal(shown[active], true);
    });
  }
  function close(focus = true) {
    if (pop.hidden) return;
    root.classList.remove("open", "shown");
    btn.setAttribute("aria-expanded", "false");
    pop.hidden = true;
    if (focus) btn.focus();
  }
  function choose(v: string) {
    if (v !== sel.value) {
      sel.value = v;
      sel.dispatchEvent(new Event("change", { bubbles: true }));
    }
    syncButton();
    close();
  }

  btn.addEventListener("click", () => (pop.hidden ? open() : close()));
  btn.addEventListener("keydown", (e) => {
    if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) { e.preventDefault(); open(); }
  });
  list.addEventListener("click", (e) => {
    const o = (e.target as HTMLElement).closest<HTMLElement>(".pk-opt");
    if (o) choose(o.dataset.v!);
  });
  list.addEventListener("mousemove", (e) => {
    const o = (e.target as HTMLElement).closest<HTMLElement>(".pk-opt");
    const i = o ? shown.indexOf(o) : -1;
    if (i >= 0 && i !== active) { active = i; mark(false); }
  });
  input?.addEventListener("input", build);
  pop.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); active = Math.min(shown.length - 1, active + 1); mark(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); active = Math.max(0, active - 1); mark(); }
    else if (e.key === "Enter") { e.preventDefault(); if (shown[active]) choose(shown[active].dataset.v!); }
    else if (e.key === "Escape") { e.preventDefault(); close(); }
    else if (e.key === "Tab") close(false);
  });
  document.addEventListener("pointerdown", (e) => { if (!root.contains(e.target as Node)) close(false); });

  // keep the button right when the app changes the select itself
  sel.addEventListener("change", syncButton);
  const desc = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value")!;
  Object.defineProperty(sel, "value", {
    get() { return desc.get!.call(this); },
    set(v) { desc.set!.call(this, v); syncButton(); },
  });
  new MutationObserver(syncButton).observe(sel, { childList: true });
  syncButton();
}
