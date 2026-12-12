// Mufakkik deck in the app's own look (cream, ink, blue, Ramis Arabic, RTL).
// Every number here comes from ml/MODEL_CARD.md or the lab's "unseen rigs" test tab, same as the poster.
// Run: NODE_PATH=<dir with pptxgenjs, react-icons, react, react-dom, sharp> node build_deck.js
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const lu = require("react-icons/lu");

const HERE = __dirname;
const A = (f) => path.join(HERE, "assets", f);
const OUT = path.join(HERE, "Mufakkik-deck.pptx");
const APPLY_THEME = process.env.APPLY_THEME; // path to the pptx skill's scripts/apply_theme.js

const THEME = {
  name: "Mufakkik",
  headFontFace: "Ramis Arabic TRIAL Medium",
  bodyFontFace: "Ramis Arabic TRIAL Medium",
  colors: {
    dk1: "17283A", lt1: "FFFFFF", dk2: "586577", lt2: "F0EFE0",
    accent1: "4688BD", accent2: "2F6C9E", accent3: "DBE6EE",
    accent4: "2F7A57", accent5: "A26A17", accent6: "B23A2E",
    hlink: "4688BD", folHlink: "2F6C9E",
  },
};
const HEX = { ink: "17283A", muted: "586577", cream: "F0EFE0", blue: "4688BD", blueD: "2F6C9E", blueL: "DBE6EE",
  line: "D9D7C4", card: "FBFAF3", good: "2F7A57", mid: "A26A17", bad: "B23A2E", okBg: "E6EFE6", warnBg: "F8EFD9", badBg: "F6E3E0", band: "A9C8E1" };

const W = 13.333, H = 7.5, M = 0.6;
const AR = { rtlMode: true, lang: "ar-SA", align: "right" };

async function icon(Comp, color, px = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + color, size: px }));
  const buf = await sharp(Buffer.from(svg)).resize(px, px).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}
async function logoPng() {
  const buf = await sharp(path.join(HERE, "..", "web", "public", "favicon.svg")).resize(256, 256).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE";
  pres.title = "مُفكِّك";
  pres.author = "Mufakkik";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;
  const LOGO = await logoPng();

  // ---------- layouts ----------
  pres.defineSlideMaster({
    title: "DARK",
    background: { color: C.text1 },
    objects: [{ image: { data: LOGO, x: W - M - 0.55, y: 0.45, w: 0.55, h: 0.55 } }],
  });
  pres.defineSlideMaster({
    title: "CONTENT",
    background: { color: C.background2 },
    margin: [0.5, M, 0.5, M],
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: M, y: 0.4, w: W - 2 * M - 0.8, h: 0.8, fontSize: 32, bold: false, color: C.text1, align: "right", valign: "middle", rtlMode: true, margin: 0 }, text: "" } },
      { image: { data: LOGO, x: W - M - 0.5, y: 0.55, w: 0.5, h: 0.5 } },
      { text: { text: "مُفكِّك", options: { x: M, y: H - 0.5, w: 2, h: 0.3, fontSize: 11, color: C.text2, align: "left", margin: 0 } } },
    ],
    slideNumber: { x: W - M - 0.6, y: H - 0.5, w: 0.6, h: 0.3, fontSize: 11, color: "586577", align: "right" },
  });

  // ---------- helpers ----------
  const card = (s, x, y, w, h, fill = "FFFFFF", name = "card") =>
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.16, fill: { color: fill }, line: { color: HEX.line, width: 0.75 }, objectName: name });
  const txt = (s, text, o) => s.addText(text, { isTextBox: true, margin: 0, ...AR, color: C.text1, fontSize: 16, valign: "top", ...o });
  const iconTile = async (s, Comp, x, y, size = 0.62, bg = C.accent1, fg = "FFFFFF") => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: size, h: size, rectRadius: 0.14, fill: { color: bg }, line: { type: "none" }, objectName: "icon tile" });
    s.addImage({ data: await icon(Comp, fg), x: x + size * 0.22, y: y + size * 0.22, w: size * 0.56, h: size * 0.56 });
  };
  // the app's signature: a range bar (light track, blue band low..high, tick at likely)
  const rangeBar = (s, x, y, w, lo, mid, hi, max, h = 0.16) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: h / 2, fill: { color: "ECEADB" }, line: { type: "none" }, objectName: "range track" });
    // RTL: 0 at the right edge
    const X = (v) => x + w - (v / max) * w;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: X(hi), y, w: X(lo) - X(hi), h, rectRadius: h / 2, fill: { color: C.accent1 }, line: { type: "none" }, objectName: "range band" });
    s.addShape(pres.shapes.RECTANGLE, { x: X(mid) - 0.015, y: y - 0.04, w: 0.03, h: h + 0.08, fill: { color: "1F4F78" }, line: { type: "none" }, objectName: "likely tick" });
  };
  const chip = (s, text, x, y, w, kind) => {
    const map = { ok: [HEX.okBg, HEX.good], mid: [HEX.warnBg, HEX.mid], bad: [HEX.badBg, HEX.bad], blue: [HEX.blueL, HEX.blueD] };
    const [bg, fg] = map[kind];
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 0.36, rectRadius: 0.18, fill: { color: bg }, line: { type: "none" }, objectName: "chip" });
    s.addText(text, { isTextBox: true, x, y, w, h: 0.36, margin: 0, align: "center", valign: "middle", fontSize: 13, bold: true, color: fg, rtlMode: true, lang: "ar-SA" });
  };
  const content = (sec, title) => {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
    s.addText(title, { placeholder: "title", rtlMode: true, lang: "ar-SA" });
    return s;
  };

  // ===== 1. Title =====
  pres.addSection({ title: "البداية" });
  let s = pres.addSlide({ masterName: "DARK", sectionTitle: "البداية" });
  txt(s, "مُفكِّك", { x: M, y: 1.35, w: W - 2 * M, h: 1.2, fontSize: 66, color: C.background2 });
  txt(s, "نفاياتك مصدر طاقة، بأرقام يمكن الوثوق بها", { x: M, y: 2.65, w: W - 2 * M, h: 0.8, fontSize: 30, color: "FFFFFF" });
  txt(s, "محرك فيزياء + XGBoost يتوقع غاز التخليق من المخلفات الزراعية، يعمل كاملًا داخل المتصفح، ومُختبَر على أجهزة لم يرها", { x: 4.2, y: 3.55, w: W - M - 4.2, h: 0.9, fontSize: 17, color: "C9D3DD" });
  // decorative result card in app style (numbers are the app's real output for almond shells, 14 t)
  {
    const x = M, y = 4.75, w = 5.6;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 2.05, rectRadius: 0.16, fill: { color: "22364B" }, line: { color: "2E465E", width: 0.75 }, objectName: "sample card" });
    txt(s, "تركيب الغاز المتوقع (٪ حجمي، نطاق ثقة نحو 80٪)", { x: x + 0.3, y: y + 0.2, w: w - 0.6, h: 0.3, fontSize: 12, color: "9FB0C2" });
    const rows = [["H₂", 20.3, 29.0, 37.3], ["CO", 18.7, 26.7, 37.8], ["CO₂", 22.6, 34.4, 47.6], ["CH₄", 5.7, 10.0, 11.0]];
    rows.forEach(([g, lo, mid, hi], i) => {
      const yy = y + 0.65 + i * 0.33;
      s.addText(g, { isTextBox: true, x: x + w - 0.85, y: yy - 0.08, w: 0.55, h: 0.3, margin: 0, fontSize: 12, color: "FFFFFF", align: "right" });
      rangeBar(s, x + 1.0, yy, w - 2.0, lo, mid, hi, 50, 0.13);
      s.addText(mid.toFixed(1), { isTextBox: true, x: x + 0.3, y: yy - 0.08, w: 0.6, h: 0.3, margin: 0, fontSize: 12, color: "FFFFFF", align: "left" });
    });
  }
  txt(s, "أولمبياد الموهبة الوطني · مسار الطاقة", { x: 6.6, y: 6.45, w: W - M - 6.6, h: 0.35, fontSize: 14, color: "9FB0C2" });
  s.addNotes("مُفكِّك يقول لأي صاحب مخلفات كم تعطي مخلفاته من طاقة، ويقترح أفضل ظروف تشغيل، وكل رقم يطلع كمدى (منخفض / مرجح / مرتفع) مع مستوى ثقة. كل الحسابات داخل المتصفح.");

  // ===== 2. Problem =====
  pres.addSection({ title: "المشكلة والحل" });
  s = content("المشكلة والحل", "المخلفات فيها طاقة، لكن لا أحد يعرف كم");
  const probs = [
    [lu.LuWheat, "صاحب المخلفات", "مزارع، مصنع تمور، منشرة: عنده أطنان من المخلفات ولا يعرف قيمتها كطاقة، فتُحرق أو تُرمى."],
    [lu.LuGauge, "مشغّل المغوّز", "يضبط الحرارة ونسبة الهواء بالتجربة والخطأ، وكل تجربة تكلف وقت مفاعل ووقود."],
    [lu.LuDatabase, "البيانات قليلة", "قياس غاز كل مادة عند كل إعداد مكلف، والبيانات المنشورة المفتوحة محدودة."],
  ];
  for (let i = 0; i < 3; i++) {
    const [ic, h, b] = probs[i];
    const cw = 3.6, x = W - M - (i + 1) * cw - i * 0.35, y = 1.6;
    card(s, x, y, cw, 3.0);
    await iconTile(s, ic, x + cw - 0.3 - 0.62, y + 0.3);
    txt(s, h, { x: x + 0.3, y: y + 1.1, w: cw - 0.6, h: 0.45, fontSize: 21, bold: true });
    txt(s, b, { x: x + 0.3, y: y + 1.6, w: cw - 0.6, h: 1.3, fontSize: 15, color: C.text2 });
  }
  card(s, M, 4.95, W - 2 * M, 1.6, HEX.blueL, "stat band");
  txt(s, "2,619", { x: W - M - 3.3, y: 5.15, w: 3.0, h: 0.85, fontSize: 48, color: C.accent2, align: "right" });
  txt(s, "ورقة علمية مفتوحة فحصناها بحثًا عن بيانات", { x: W - M - 3.3, y: 5.95, w: 3.0, h: 0.4, fontSize: 13, color: C.text2 });
  txt(s, "ومع ذلك، التدريب يقوم على 62 تجربة فقط من 21 مجموعة بحثية. لهذا لا نعطي رقمًا واحدًا، بل مدى ونقول بصراحة متى يكون التوقع ضعيفًا.", { x: M + 0.35, y: 5.3, w: 8.1, h: 1.0, fontSize: 17, valign: "middle" });
  s.addNotes("المشكلة ثلاث جهات: صاحب المخلفات، المشغّل، وندرة البيانات. فحصنا 2619 ورقة ومع ذلك عندنا 62 تجربة صالحة للتدريب، وهذا سبب أننا نعرض مدى وليس رقمًا.");

  // ===== 3. Solution: 3 steps =====
  s = content("المشكلة والحل", "الحل: ثلاث خطوات داخل المتصفح");
  const steps = [
    [lu.LuLeaf, "أدخل المادة والكمية", "اختر المخلف (54 مادة بتحاليلها المنشورة) ونوع المغوّز وكمية المادة بالكيلو."],
    [lu.LuZap, "المحرك يقترح ويحسب", "يجرب مئات الإعدادات ضمن نطاق بياناته، ويعطي الطاقة بالـ kWh وتركيب الغاز كمدى بثقة نحو 80٪."],
    [lu.LuHandshake, "اربط العرض بالطلب", "صفحة المعروضات والسوق تربط صاحب المخلفات بمن يقدر يحوّلها."],
  ];
  for (let i = 0; i < 3; i++) {
    const [ic, h, b] = steps[i];
    const cw = 3.75, x = W - M - (i + 1) * cw - i * 0.3, y = 1.75;
    card(s, x, y, cw, 3.9);
    txt(s, String(i + 1), { x: x + 0.3, y: y + 0.25, w: 0.8, h: 0.8, fontSize: 40, color: C.accent1, align: "left", rtlMode: false });
    await iconTile(s, ic, x + cw - 0.3 - 0.75, y + 0.3, 0.75);
    txt(s, h, { x: x + 0.3, y: y + 1.45, w: cw - 0.6, h: 0.5, fontSize: 22, bold: true });
    txt(s, b, { x: x + 0.3, y: y + 2.05, w: cw - 0.6, h: 1.7, fontSize: 16, color: C.text2 });
    if (i < 2) s.addImage({ data: await icon(lu.LuArrowLeft, HEX.blue), x: x - 0.27, y: y + 1.75, w: 0.24, h: 0.24 });
  }
  txt(s, "لا خادم، ولا ذكاء اصطناعي خارجي: النماذج تُشغَّل بـ onnxruntime-web على جهاز المستخدم.", { x: M, y: 6.0, w: W - 2 * M, h: 0.4, fontSize: 15, color: C.text2 });
  s.addNotes("ثلاث خطوات: إدخال، توقع، ربط. أهم نقطة تقنية: كل شيء في المتصفح، فالموقع يشتغل على Vercel بدون أي خادم.");

  // ===== 4. Lab screenshot =====
  s = content("المشكلة والحل", "من المختبر: نتيجة حقيقية لعرض 14 طن قشر لوز");
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: M, y: 1.45, w: 6.55, h: 5.45, rectRadius: 0.12, fill: { color: "FFFFFF" }, line: { color: HEX.line, width: 0.75 }, shadow: { type: "outer", color: "17283A", opacity: 0.12, blur: 10, offset: 3, angle: 90 }, objectName: "screenshot frame" });
  { const ih = 5.25, iw = ih * 1506 / 1490; s.addImage({ path: A("app_lab_result.png"), x: M + 0.1 + (6.35 - iw) / 2, y: 1.55, w: iw, h: ih }); }
  const calls = [
    ["أفضل إعدادات للطاقة", "850°C · نسبة هواء 0.25 · بدون بخار"],
    ["الطاقة الكيميائية في الغاز", "31,693 kWh (المدى 22,811 – 41,925)"],
    ["الغاز الكلي", "11,327 Nm³ (المدى 8,152 – 14,983)"],
    ["مستوى الثقة", "نحو 80٪، مع تحذير خارج نطاق التدريب"],
  ];
  calls.forEach(([h, b], i) => {
    const y = 1.55 + i * 1.3;
    card(s, 7.55, y, W - M - 7.55, 1.1);
    txt(s, h, { x: 7.8, y: y + 0.15, w: W - M - 8.05, h: 0.35, fontSize: 14, color: C.text2 });
    txt(s, b, { x: 7.8, y: y + 0.5, w: W - M - 8.05, h: 0.5, fontSize: 18, bold: true });
  });
  s.addNotes("هذه شاشة المختبر بعد تحليل عرض من صفحة المعروضات. الرقم الكبير هو المرجح وتحته المدى. لاحظوا التحذير الأصفر: المحرك يقول بنفسه متى يكون خارج بياناته. الطاقة هنا طاقة كيميائية في الغاز قبل كفاءة المحرك أو المولد.");

  // ===== 5. Engine =====
  pres.addSection({ title: "المحرك والاختبار" });
  s = content("المحرك والاختبار", "كيف يعمل المحرك");
  const pipe = [
    ["توازن العناصر", "6 ميزات فيزيائية: H/C و O/C وأكسجين العامل والماء ومجموع O و H لكل كربون"],
    ["ثلاثة أرقام لا رقم", "نماذج XGBoost للمنخفض والمرجح والمرتفع، مع معايرة conformal لثقة نحو 80٪"],
    ["اختبار صارم", "نخفي دراسة أو جهازًا كاملًا، ثم 35 تجربة خارجية لم تدخل التدريب"],
    ["داخل المتصفح", "نماذج ONNX، وبحث يجرّب الحرارة من 700 إلى 900 درجة ونسبة الهواء من 0.10 إلى 0.50"],
  ];
  pipe.forEach(([h, b], i) => {
    const cw = 2.85, x = W - M - (i + 1) * cw - i * 0.2, y = 1.55;
    card(s, x, y, cw, 2.75);
    s.addShape(pres.shapes.OVAL, { x: x + cw - 0.3 - 0.5, y: y + 0.3, w: 0.5, h: 0.5, fill: { color: C.accent1 }, line: { type: "none" }, objectName: "step dot" });
    s.addText(String(i + 1), { isTextBox: true, x: x + cw - 0.8, y: y + 0.3, w: 0.5, h: 0.5, margin: 0, align: "center", valign: "middle", fontSize: 18, bold: true, color: "FFFFFF" });
    txt(s, h, { x: x + 0.25, y: y + 0.95, w: cw - 0.5, h: 0.45, fontSize: 18, bold: true });
    txt(s, b, { x: x + 0.25, y: y + 1.45, w: cw - 0.5, h: 1.25, fontSize: 14, color: C.text2 });
  });
  const nums = [["62", "تجربة تدريب من 21 مجموعة"], ["35", "تجربة خارجية من 10 أجهزة"], ["1,000,000", "مدخل عشوائي، صفر نتائج غير صالحة"]];
  nums.forEach(([n, l], i) => {
    const cw = 3.85, x = W - M - (i + 1) * cw - i * 0.22, y = 4.6;
    card(s, x, y, cw, 1.75, HEX.blueL, "stat");
    txt(s, n, { x: x + 0.3, y: y + 0.2, w: cw - 0.6, h: 0.85, fontSize: 40, color: C.accent2 });
    txt(s, l, { x: x + 0.3, y: y + 1.1, w: cw - 0.6, h: 0.45, fontSize: 15, color: C.text1 });
  });
  s.addNotes("المحرك هجين: ميزات من توازن العناصر (فيزياء) ثم XGBoost يعطي ثلاثة أرقام. الاختبار ليس على صفوف عشوائية بل نخفي جهازًا كاملًا. واختبار الضغط بمليون مدخل عشوائي ما طلّع ولا قيمة سالبة أو NaN أو مدى مقلوب.");

  // ===== 6. Unseen rigs: coverage chart =====
  s = content("المحرك والاختبار", "امتحان على أجهزة لم يرها: هل الحقيقة داخل المدى؟");
  card(s, M, 1.45, 8.2, 5.4);
  s.addChart([
    { type: pres.charts.BAR, data: [{ name: "داخل المدى", labels: ["H₂", "CO", "CO₂", "CH₄", "كمية الغاز*"], values: [83, 89, 86, 77, 0] }],
      options: { chartColors: [HEX.blue], barGapWidthPct: 70, showValue: true, dataLabelPosition: "outEnd" } },
    { type: pres.charts.LINE, data: [{ name: "الهدف ~80٪", labels: ["H₂", "CO", "CO₂", "CH₄", "كمية الغاز*"], values: [80, 80, 80, 80, 80] }],
      options: { chartColors: [HEX.mid], lineSize: 2, lineDash: "dash", lineDataSymbol: "none", showValue: false, dataLabelPosition: "t" } },
  ], {
    x: M + 0.25, y: 1.65, w: 7.7, h: 5.0,
    showTitle: true, title: "نسبة التجارب التي وقع قياسها داخل المدى المتوقع (٪)", titleFontSize: 14, titleColor: HEX.ink, titleFontFace: "+mn-lt",
    showValue: true, dataLabelFontSize: 13, dataLabelColor: HEX.ink, dataLabelFontFace: "+mn-lt", dataLabelFormatCode: "0",
    valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 20, valAxisLabelColor: HEX.muted, valAxisLabelFontSize: 12, valAxisLabelFontFace: "+mn-lt",
    catAxisLabelColor: HEX.ink, catAxisLabelFontSize: 14, catAxisLabelFontFace: "+mn-lt",
    valGridLine: { color: "E6E4D4", size: 0.75 }, catGridLine: { style: "none" },
    showLegend: true, legendPos: "b", legendFontSize: 12, legendColor: HEX.muted, legendFontFace: "+mn-lt",
  });
  card(s, 9.15, 1.45, W - M - 9.15, 2.55, HEX.blueL, "stat");
  txt(s, "89٪", { x: 9.4, y: 1.6, w: W - M - 9.65, h: 0.9, fontSize: 48, color: C.accent2 });
  txt(s, "من التجارب كان قياس CO فيها داخل المدى (31 من 35)", { x: 9.4, y: 2.55, w: W - M - 9.65, h: 0.9, fontSize: 15 });
  card(s, 9.15, 4.2, W - M - 9.15, 2.65);
  txt(s, "35 تجربة · 11 دراسة · 10 أجهزة", { x: 9.4, y: 4.4, w: W - M - 9.65, h: 0.45, fontSize: 16, bold: true });
  txt(s, "لم يدخل منها شيء في التدريب. الغازات الأربعة قريبة من هدف 80٪ أو فوقه.\n* كمية الغاز: 7 تجارب من جهاز واحد، والمحرك أعلى من القياس فيها كلها.", { x: 9.4, y: 4.9, w: W - M - 9.65, h: 1.85, fontSize: 13.5, color: C.text2, paraSpaceAfter: 6 });
  s.addNotes("هذا أهم سلايد: أخذنا 35 تجربة من 10 أجهزة ما شافها المحرك أبدًا. المدى احتوى القياس الحقيقي في 83 إلى 89٪ للغازات، و77٪ للميثان. كمية الغاز فشلت (0٪) لكنها من جهاز واحد فقط حوّل نحو 67٪ من الكربون، ونقولها بصراحة.");

  // ===== 7. vs guessing =====
  s = content("المحرك والاختبار", "مقارنة صادقة: هل نتفوق على «تخمين المتوسط»؟");
  const hdr = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: HEX.ink }, align: "center", rtlMode: true, lang: "ar-SA" } });
  const cell = (t, o = {}) => ({ text: t, options: { align: "center", color: HEX.ink, rtlMode: true, lang: "ar-SA", ...o } });
  const verdict = (t, k) => cell(t, { bold: true, color: { ok: HEX.good, mid: HEX.mid, bad: HEX.bad }[k] });
  const rowsT = [
    [hdr("الحكم"), hdr("خطأ تخمين المتوسط"), hdr("خطأ المحرك"), hdr("داخل المدى"), hdr("المخرج")],
    [verdict("أفضل بوضوح", "ok"), cell("6.9"), cell("4.1", { bold: true }), cell("89٪"), cell("CO (٪ حجمي)", { align: "right" })],
    [verdict("قريب من التخمين", "mid"), cell("5.2"), cell("5.1"), cell("83٪"), cell("H₂ (٪ حجمي)", { align: "right" })],
    [verdict("قريب من التخمين", "mid"), cell("7.6"), cell("7.5"), cell("86٪"), cell("CO₂ (٪ حجمي)", { align: "right" })],
    [verdict("أسوأ", "bad"), cell("2.0"), cell("2.4"), cell("77٪"), cell("CH₄ (٪ حجمي)", { align: "right" })],
    [verdict("قريب من التخمين", "mid"), cell("0.32"), cell("0.34"), cell("0٪"), cell("كمية الغاز* (Nm³/kg)", { align: "right" })],
  ];
  s.addTable(rowsT, { x: M, y: 1.55, w: 8.4, colW: [1.9, 1.75, 1.45, 1.35, 1.95], rowH: 0.62, fontSize: 15, fontFace: "Ramis Arabic TRIAL Medium", valign: "middle",
    border: { type: "solid", pt: 0.75, color: HEX.line }, fill: { color: "FFFFFF" } });
  txt(s, "الخطأ = متوسط الخطأ المطلق على الأجهزة التي لم يرها المحرك (نقاط ٪ حجمي، و Nm³/kg لكمية الغاز). *جهاز واحد، 7 تجارب.", { x: M, y: 5.55, w: 8.4, h: 0.6, fontSize: 12, color: C.text2 });
  card(s, 9.35, 1.55, W - M - 9.35, 2.4, HEX.okBg, "stat");
  txt(s, "4.1 مقابل 6.9", { x: 9.6, y: 1.75, w: W - M - 9.85, h: 0.75, fontSize: 32, color: C.accent4 });
  txt(s, "خطأ CO: المحرك مقابل تخمين المتوسط", { x: 9.6, y: 2.55, w: W - M - 9.85, h: 0.8, fontSize: 15 });
  card(s, 9.35, 4.15, W - M - 9.35, 2.0, HEX.okBg, "stat");
  txt(s, "5.8 مقابل 8.6", { x: 9.6, y: 4.3, w: W - M - 9.85, h: 0.75, fontSize: 32, color: C.accent4 });
  txt(s, "خطأ الفحم الحيوي (wt٪) في الانحلال الحراري", { x: 9.6, y: 5.1, w: W - M - 9.85, h: 0.8, fontSize: 15 });
  s.addNotes("لا نخفي شيئًا: CO والفحم الحيوي أفضل من التخمين بفرق واضح. H2 و CO2 قريبة من التخمين، والميثان أسوأ. المدى صادق لكن الرقم المرجح ليس دائمًا أفضل من المتوسط.");

  // ===== 8. Kept / rejected =====
  s = content("المحرك والاختبار", "كل تعديل يُقبل فقط إذا ثبت أنه يحسّن");
  const col = async (x, title, kind, items) => {
    const cw = (W - 2 * M - 0.4) / 2;
    card(s, x, 1.55, cw, 3.85);
    await iconTile(s, kind === "ok" ? lu.LuCheck : lu.LuX, x + cw - 0.3 - 0.55, 1.8, 0.55, kind === "ok" ? C.accent4 : C.accent6);
    txt(s, title, { x: x + 0.3, y: 1.85, w: cw - 1.2, h: 0.5, fontSize: 22, bold: true });
    items.forEach(([h, b], i) => {
      const y = 2.65 + i * 1.3;
      txt(s, h, { x: x + 0.3, y, w: cw - 0.6, h: 0.4, fontSize: 17, bold: true });
      txt(s, b, { x: x + 0.3, y: y + 0.42, w: cw - 0.6, h: 0.7, fontSize: 15, color: C.text2 });
    });
  };
  const cw2 = (W - 2 * M - 0.4) / 2;
  await col(W - M - cw2, "أبقيناه", "ok", [
    ["تصحيح CO للمغوّز السفلي (+4.99)", "خطأ CO نزل من 4.94 إلى 1.66 على 4 أجهزة"],
    ["توسيع مدى CO₂ (±4.98)", "التغطية ارتفعت من 40٪ إلى 86٪ مع إخفاء الجهاز"],
  ]);
  await col(M, "رفضناه", "bad", [
    ["دمج عدة نماذج لـ H₂ و CO₂", "خطأ H₂ الخارجي ساء من 2.56 إلى 3.00"],
    ["إضافة بيانات McCaffrey 2019", "أضرّت CO و CO₂، فنقلناها إلى الاختبار"],
  ]);
  card(s, M, 5.65, W - 2 * M, 1.05, HEX.blueL, "rule");
  txt(s, "قاعدة البيانات: أي دراسة جديدة تدخل التدريب فقط إذا خفّضت الخطأ على البيانات المخفية بثقة 95٪، وإلا تصبح بيانات اختبار.", { x: M + 0.35, y: 5.7, w: W - 2 * M - 0.7, h: 0.95, fontSize: 17, valign: "middle" });
  s.addNotes("هنا منهجيتنا: كل فكرة تحسين تمر باختبار على بيانات مخفية. بعض الأفكار نجحت فأبقيناها، وبعضها خرّب النتائج فرفضناها، حتى لو كانت تبدو ذكية.");

  // ===== 9. Market =====
  pres.addSection({ title: "المنتج" });
  s = content("المنتج", "من الرقم إلى الصفقة: المعروضات والسوق");
  const shot = (p, x, y, w, h, cap) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.1, fill: { color: "FFFFFF" }, line: { color: HEX.line, width: 0.75 }, shadow: { type: "outer", color: "17283A", opacity: 0.12, blur: 10, offset: 3, angle: 90 }, objectName: "screenshot frame" });
    s.addImage({ path: p, x: x + 0.08, y: y + 0.08, w: w - 0.16, h: (w - 0.16) * 1600 / 2560 });
    txt(s, cap, { x, y: y + h + 0.15, w, h: 0.5, fontSize: 15, color: C.text2 });
  };
  const sw = (W - 2 * M - 0.4) / 2, sh = (sw - 0.16) * 1600 / 2560 + 0.16;
  shot(A("app_offers.png"), W - M - sw, 1.6, sw, sh, "المعروضات: عروض أصحاب المخلفات، وكل عرض يُحلَّل في المختبر بضغطة");
  shot(A("app_market.png"), M, 1.6, sw, sh, "سوق المخلفات: أضف مخلفاتك واعرف كم تساوي من طاقة وتواصل مع المشترين");
  chip(s, "نموذج تجريبي داخل المتصفح، بدون حسابات حقيقية بعد", W / 2 - 2.6, 6.45, 5.2, "mid");
  s.addNotes("هنا الجانب العملي: صاحب المخلفات يضيف إعلانه، والمحلل أو المشتري يفتح العرض ويحلّله في المختبر ثم يتواصل. حاليًا هو نموذج تجريبي يحفظ في المتصفح.");

  // ===== 10. Limits =====
  pres.addSection({ title: "الخلاصة" });
  s = content("الخلاصة", "حدود نقولها بصراحة");
  const lim = [
    [lu.LuFlaskConical, "كمية الغاز", "قيست على جهاز واحد فقط، والمحرك كان أعلى من القياس في التجارب السبع."],
    [lu.LuFlame, "الميثان CH₄", "أسوأ من تخمين المتوسط على الأجهزة التي لم يرها (2.4 مقابل 2.0)."],
    [lu.LuFactory, "المغوّز السفلي", "4 أجهزة فقط في البيانات، فالتصحيح مبني على عيّنة صغيرة."],
    [lu.LuDroplets, "التغويز بالبخار فقط", "لا يوجد نموذج له، والتطبيق يرفض إعطاء رقم بدل أن يخمّن."],
  ];
  for (let i = 0; i < 4; i++) {
    const [ic, h, b] = lim[i];
    const cw = (W - 2 * M - 0.35) / 2, ch = 2.35;
    const x = i % 2 === 0 ? W - M - cw : M, y = 1.55 + Math.floor(i / 2) * (ch + 0.3);
    card(s, x, y, cw, ch);
    await iconTile(s, ic, x + cw - 0.3 - 0.62, y + 0.3, 0.62, HEX.warnBg, HEX.mid);
    txt(s, h, { x: x + 0.3, y: y + 0.38, w: cw - 1.2, h: 0.5, fontSize: 21, bold: true });
    txt(s, b, { x: x + 0.3, y: y + 1.1, w: cw - 0.6, h: 1.1, fontSize: 16, color: C.text2 });
  }
  s.addNotes("نعرف حدود المحرك ونعرضها داخل التطبيق نفسه. أي رقم خارج نطاق البيانات يظهر عليه تحذير.");

  // ===== 11. Objectives =====
  s = content("الخلاصة", "هل حققنا الأهداف؟");
  const objs = [
    ["O1", "نطاق ثقة نحو 80٪ على أجهزة لم يرها", "H₂ 83٪ · CO 89٪ · CO₂ 86٪ · CH₄ 77٪ (كمية الغاز 0٪)", "تحقق للغازات", "ok"],
    ["O2", "التفوق على تخمين المتوسط", "CO فقط بوضوح: 4.1 مقابل 6.9", "جزئي", "mid"],
    ["O3", "أفضل إعدادات ضمن نطاق البيانات", "بحث شبكي داخل النطاق؛ 213 تشغيلًا كاملًا بلا مشاكل", "تحقق", "ok"],
    ["O4", "يعمل كاملًا داخل المتصفح", "نماذج ONNX، بلا خادم ولا ذكاء اصطناعي خارجي", "تحقق", "ok"],
    ["O5", "ربط أصحاب المخلفات بالمشترين", "صفحات السوق والمعروضات كنموذج تجريبي", "جزئي", "mid"],
  ];
  objs.forEach(([id, h, b, st, k], i) => {
    const y = 1.5 + i * 1.02;
    card(s, M, y, W - 2 * M, 0.88);
    txt(s, id, { x: W - M - 0.95, y: y + 0.2, w: 0.7, h: 0.48, fontSize: 20, bold: true, color: C.accent1, rtlMode: false });
    txt(s, h, { x: 5.0, y: y + 0.08, w: W - M - 1.05 - 5.0, h: 0.4, fontSize: 18, bold: true });
    txt(s, b, { x: 5.0, y: y + 0.47, w: W - M - 1.05 - 5.0, h: 0.35, fontSize: 14, color: C.text2 });
    chip(s, st, M + 0.3, y + 0.26, 1.9, k);
  });
  txt(s, "الفرضية مدعومة جزئيًا: المدى صادق للغازات الأربعة، لكن CO وحده يتفوق بوضوح على المتوسط.", { x: M, y: 6.65, w: W - 2 * M, h: 0.4, fontSize: 15, color: C.text2 });
  s.addNotes("ثلاثة أهداف تحققت واثنان جزئيًا. النتيجة الصادقة: المدى موثوق، والرقم المرجح يحتاج بيانات أكثر.");

  // ===== 12. Next + thanks =====
  s = pres.addSlide({ masterName: "DARK", sectionTitle: "الخلاصة" });
  txt(s, "الخطوة القادمة", { x: M, y: 1.0, w: W - 2 * M - 0.9, h: 0.7, fontSize: 32, color: "FFFFFF" });
  const nx = [
    [lu.LuTestTube, "قياس محلي", "نقيس كمية الغاز ورطوبة جريد النخيل على مغوّز محلي"],
    [lu.LuFactory, "أجهزة أكثر", "نضيف بيانات مغوّزات سفلية أكثر ونعيد الاختبار"],
    [lu.LuUsers, "سوق حقيقي", "حسابات ورسائل حقيقية بدل النموذج التجريبي"],
  ];
  for (let i = 0; i < 3; i++) {
    const [ic, h, b] = nx[i];
    const cw = 3.75, x = W - M - (i + 1) * cw - i * 0.3, y = 2.05;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: cw, h: 2.5, rectRadius: 0.16, fill: { color: "22364B" }, line: { color: "2E465E", width: 0.75 }, objectName: "next card" });
    await iconTile(s, ic, x + cw - 0.3 - 0.62, y + 0.3);
    txt(s, h, { x: x + 0.3, y: y + 1.1, w: cw - 0.6, h: 0.45, fontSize: 20, bold: true, color: "FFFFFF" });
    txt(s, b, { x: x + 0.3, y: y + 1.6, w: cw - 0.6, h: 0.8, fontSize: 15, color: "C9D3DD" });
  }
  txt(s, "نحتاج: الوصول إلى مغوّز لتجارب تحقق.", { x: M, y: 4.8, w: W - 2 * M, h: 0.45, fontSize: 17, color: "C9D3DD" });
  txt(s, "شكرًا", { x: M, y: 5.5, w: W - 2 * M, h: 1.0, fontSize: 54, color: C.background2 });
  s.addNotes("نختم بالخطوة القادمة: قياس محلي على مغوّز، خصوصًا لجريد النخيل لأن رطوبته غير منشورة. شكرًا، ونقدر نجرب المختبر مباشرة قدامكم.");

  await pres.writeFile({ fileName: OUT });
  if (APPLY_THEME) { const { applyTheme } = require(APPLY_THEME); await applyTheme(OUT, THEME); }
  console.log("wrote", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
