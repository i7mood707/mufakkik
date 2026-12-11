/**
 * Plastics by resin identification code (ASTM D7611). The code is read from the
 * triangle on the item; the classifier only says "plastic", so the app asks for it.
 *
 * Heating values and Cl content: Moliner, Pasquale & Arato (2024), "Municipal plastic
 * waste recycling through pyrogasification", Energies 17(5):1206, doi:10.3390/en17051206,
 * table of plastic properties (HHV in MJ/kg; ultimate analysis wt % dry ash-free).
 * Those values are compiled from the paper's cited references, one value per polymer.
 * Real waste plastics vary (fillers, dirt, moisture), so show them as typical values.
 * Code 7 is a mixture: no value.
 */
export const PLASTICS_SOURCE = "Moliner, Pasquale & Arato 2024, Energies 17:1206, doi:10.3390/en17051206";

export interface Resin {
  code: 1 | 2 | 3 | 4 | 5 | 6 | 7;
  abbr: string;
  nameEn: string;
  nameAr: string;
  /** contains chlorine: thermal treatment releases HCl and can form dioxins/furans */
  chlorinated: boolean;
  /** typical higher heating value, MJ/kg (PLASTICS_SOURCE); null = unknown */
  hhvMJPerKg: number | null;
  /** chlorine, wt % (PLASTICS_SOURCE); null = unknown */
  clPct: number | null;
  warningAr?: string;
}

export const RESINS: Resin[] = [
  { code: 1, abbr: "PET", nameEn: "Polyethylene terephthalate", nameAr: "بولي إيثيلين تيريفثالات", chlorinated: false, hhvMJPerKg: 22.8, clPct: 0 },
  { code: 2, abbr: "HDPE", nameEn: "High-density polyethylene", nameAr: "بولي إيثيلين عالي الكثافة", chlorinated: false, hhvMJPerKg: 44.6, clPct: 0 },
  {
    code: 3,
    abbr: "PVC",
    nameEn: "Polyvinyl chloride",
    nameAr: "بولي فينيل كلورايد",
    chlorinated: true,
    hhvMJPerKg: 20.1, clPct: 56.5,
    warningAr:
      "تحذير: PVC يحتوي على الكلور. حرقه أو تغويزه أو تحلله الحراري يطلق غاز HCl الأكّال وقد يكوّن الديوكسينات. لا ترسله لمعالج حراري إلا إذا كان عنده تنقية غازات مخصصة للكلور، وافصله عن باقي البلاستيك.",
  },
  { code: 4, abbr: "LDPE", nameEn: "Low-density polyethylene", nameAr: "بولي إيثيلين منخفض الكثافة", chlorinated: false, hhvMJPerKg: 45.5, clPct: 0 },
  { code: 5, abbr: "PP", nameEn: "Polypropylene", nameAr: "بولي بروبيلين", chlorinated: false, hhvMJPerKg: 45.6, clPct: 0.5 },
  { code: 6, abbr: "PS", nameEn: "Polystyrene", nameAr: "بوليسترين", chlorinated: false, hhvMJPerKg: 41.5, clPct: 0 },
  {
    code: 7,
    abbr: "O",
    nameEn: "Other / mixed",
    nameAr: "أخرى أو مخلوطة",
    chlorinated: false,
    hhvMJPerKg: null, clPct: null,
    warningAr: "الرمز 7 خليط غير معروف وقد يحتوي على مواد مكلورة أو مضافات. يلزم تحليل قبل أي معالجة حرارية.",
  },
];

export function resin(code: number): Resin | undefined {
  return RESINS.find((r) => r.code === code);
}

/** Any warning the app must show before recommending thermal treatment. */
export function thermalWarnings(codes: number[]): string[] {
  return codes.map(resin).filter((r): r is Resin => !!r?.warningAr).map((r) => r.warningAr!);
}
