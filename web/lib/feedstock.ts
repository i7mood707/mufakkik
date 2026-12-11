/**
 * Feedstocks the app can recognise, and the measured data behind each one.
 *
 * Rule: no invented numbers. Every value comes from a cited measurement; anything
 * not found is `null` with a TODO naming the unit, and the UI must show "unknown".
 */

import { hhvDry, lhvWet, type UltimateDry } from "./hhv";
import { MEASURED as GIL } from "./feedstock-data";

export interface MeasuredFeedstock {
  id: string;
  name: string;
  group: string;
  ultimateDry: UltimateDry;
  proximateDry: { VM: number; FC: number };
  /** wt % of wet fuel; null when the source does not report it */
  moisturePct: number | null;
  hhvMJPerKgDry: number;
  reference: string;
}

/**
 * Date palm residues, Sukkari cultivar, Saudi Arabia.
 * Nasser, Salem, Hiziroglu, Al-Mefarrej, Mohareb, Alam, Aref (2016), "Chemical analysis
 * of different parts of date palm (Phoenix dactylifera L.) using ultimate, proximate and
 * thermo-gravimetric techniques for energy production", Energies 9(5):374,
 * doi:10.3390/en9050374. Table 3 (C, H, N, VM, ash, FC; % of dry weight) and
 * Table 5 (heating value, MJ/kg dry basis), read from the article page.
 * In the paper O = 100 − C − H − N (ash not subtracted). Here O = 100 − C − H − N − ash
 * so that C + H + O + N + S + ash = 100 like the other entries. S was not measured (0).
 * Moisture is not reported in the tables, so it is null: the app must ask for it.
 */
function nasser(id: string, name: string, C: number, H: number, N: number, VM: number, ash: number, FC: number, hhv: number): MeasuredFeedstock {
  return {
    id, name, group: "date palm",
    ultimateDry: { C, H, N, S: 0, ash, O: +(100 - C - H - N - ash).toFixed(2) },
    proximateDry: { VM, FC },
    moisturePct: null,
    hhvMJPerKgDry: hhv,
    reference: "https://doi.org/10.3390/en9050374",
  };
}
const DATE_PALM: MeasuredFeedstock[] = [
  nasser("DP_PFB", "date palm frond base", 40.48, 5.63, 0.28, 76.56, 9.81, 13.63, 15.47),
  nasser("DP_PFM", "date palm frond midrib", 45.65, 5.95, 0.27, 82.28, 3.56, 14.15, 17.57),
  nasser("DP_PL", "date palm leaflets", 46.5, 5.69, 0.66, 74.29, 15.2, 10.51, 19.6),
];

export const MEASURED: MeasuredFeedstock[] = [...GIL, ...DATE_PALM];

export interface Range {
  low: number;
  likely: number;
  high: number;
}

/** A value that is not known yet. The app must not compute with it. */
export type Todo<T> = { value: null; todo: string; unit: string } | { value: T; source: string; note?: string };

/** Bulk density depends on the form of the material, so the app asks which one. */
export interface BulkDensityOption {
  form: "chopped" | "whole";
  labelAr: string;
  /** kg/m³ of material as found (fresh mass where the source says so) */
  density: Todo<Range>;
}

/**
 * Residue mass per tree, for counting trees instead of measuring a pile.
 * Oven-dry mass, so pair it with the dry LHV (moisture 0).
 */
export interface PerTree {
  dryKgPerTree: Range;
  basis: string;
  source: string;
}

/**
 * Nasser et al. (2016) Table 1: oven-dry weight (kg/tree) of each part collected from
 * five Sukkari palms at the seasonal pruning of December 2013 (King Saud University
 * experimental station). Fronds = frond base + midrib + leaflets, per tree:
 * 5.67+14.40+8.05, 6.48+15.89+6.65, 6.08+13.02+6.30, 6.89+14.89+8.14, 6.08+15.11+7.95.
 */
const FROND_DRY_KG_PER_TREE = [
  5.67 + 14.4 + 8.05,
  6.48 + 15.89 + 6.65,
  6.08 + 13.02 + 6.3,
  6.89 + 14.89 + 8.14,
  6.08 + 15.11 + 7.95,
];

export interface FeedstockCategory {
  /** classifier label (labels.json) */
  label: string;
  /** optional: quantity from a tree count instead of a pile photo */
  perTree?: PerTree;
  nameAr: string;
  nameEn: string;
  /**
   * Measured feedstocks used as stand-ins, chosen by name/type. They are not
   * measurements of the user's exact material: say so in the UI.
   */
  proxies: string[];
  bulkDensity: BulkDensityOption[];
  note?: string;
}

const todo = (what: string): Todo<Range> => ({
  value: null,
  todo: `TODO(user): bulk density of ${what}, with source`,
  unit: "kg/m³ (low / likely / high)",
});

/**
 * Chevanan, Womac, Bitra, Igathinathane, Yang, Miu, Sokhansanj (2010), "Bulk density and
 * compaction behavior of knife mill chopped switchgrass, wheat straw, and corn stover",
 * Bioresource Technology 101(1):207–214, doi:10.1016/j.biortech.2009.07.083.
 * Abstract: mean loose-filled bulk density 36.1 ± 8.6 kg/m³ (wheat straw) and
 * 52.1 ± 10.8 kg/m³ (corn stover). Range used here: mean − SD / mean / mean + SD.
 * Knife-mill chopped material only; not valid for long, unchopped straw.
 */
const CHEVANAN = "Chevanan et al. 2010, Bioresour. Technol. 101:207, doi:10.1016/j.biortech.2009.07.083";

/**
 * Den Boer, Dyjakon, Den Boer, García-Galindo, Bosona, Gebresenbet (2020), "Life-cycle
 * assessment of the use of peach pruning residues for electricity generation",
 * Energies 13(11):2734, doi:10.3390/en13112734. Table 2: bulk density of the chipped
 * prunings stored in piles, 175 kg FM/m³ at storage begin (20.6 % moisture) and
 * 166 kg FM/m³ at storage end (16.1 % moisture). Chips only; not whole branches.
 */
const DEN_BOER = "Den Boer et al. 2020, Energies 13:2734, doi:10.3390/en13112734";

export const CATEGORIES: FeedstockCategory[] = [
  {
    label: "palm_fronds",
    nameAr: "سعف النخيل",
    nameEn: "Date palm fronds",
    proxies: ["DP_PFB", "DP_PFM", "DP_PL"],
    perTree: {
      dryKgPerTree: spread(FROND_DRY_KG_PER_TREE),
      basis: "oven-dry fronds (base + midrib + leaflets) from one seasonal pruning; 5 Sukkari palms, Riyadh region, Dec 2013 (low = min, likely = median, high = max)",
      source: "Nasser et al. 2016, Energies 9:374, Table 1, doi:10.3390/en9050374",
    },
    bulkDensity: [
      { form: "chopped", labelAr: "سعف مفروم", density: todo("a loose pile of chopped date palm fronds") },
      { form: "whole", labelAr: "سعف كامل", density: todo("a loose pile of whole date palm fronds") },
    ],
    note: "Composition from frond base, midrib and leaflets (Nasser et al. 2016). Moisture must be entered by the user.",
  },
  {
    label: "straw",
    nameAr: "قش وتبن",
    nameEn: "Cereal straw",
    proxies: ["WHE", "BAR", "OAT"],
    bulkDensity: [
      { form: "chopped", labelAr: "قش مفروم", density: { value: { low: 27.5, likely: 36.1, high: 44.7 }, source: CHEVANAN, note: "wheat straw, knife-mill chopped, loose-filled" } },
      { form: "whole", labelAr: "قش طويل غير مفروم", density: todo("a loose pile of long (unchopped, unbaled) straw") },
    ],
  },
  {
    label: "crop_residue",
    nameAr: "بقايا محاصيل",
    nameEn: "Crop residue",
    proxies: ["COST", "COTS"],
    bulkDensity: [
      { form: "chopped", labelAr: "بقايا مفرومة", density: { value: { low: 41.3, likely: 52.1, high: 62.9 }, source: CHEVANAN, note: "corn stover, knife-mill chopped, loose-filled" } },
      { form: "whole", labelAr: "بقايا كاملة", density: todo("a loose pile of whole crop residue (stalks)") },
    ],
  },
  {
    label: "wood",
    nameAr: "خشب وتقليم",
    nameEn: "Wood and prunings",
    proxies: ["VIN", "FRW", "OAKW", "PINW1", "PINW2"],
    bulkDensity: [
      { form: "chopped", labelAr: "تقليم مفروم (رقائق)", density: { value: { low: 166, likely: 170.5, high: 175 }, source: DEN_BOER, note: "chipped peach prunings in storage piles, fresh mass, 16–21 % moisture; likely = mean of the two values" } },
      { form: "whole", labelAr: "أغصان كاملة", density: todo("a loose pile of whole branches / prunings") },
    ],
  },
];

const BY_ID = new Map(MEASURED.map((m) => [m.id, m]));

export function category(label: string): FeedstockCategory | undefined {
  return CATEGORIES.find((c) => c.label === label);
}

export function proxiesOf(c: FeedstockCategory): MeasuredFeedstock[] {
  return c.proxies.map((id) => {
    const m = BY_ID.get(id);
    if (!m) throw new Error(`unknown feedstock id ${id}`);
    return m;
  });
}

/** Bulk density range for a form, or null while it is a TODO. */
export function bulkDensity(c: FeedstockCategory, form: BulkDensityOption["form"]): Range | null {
  return c.bulkDensity.find((b) => b.form === form)?.density.value ?? null;
}

/** low = min, likely = median, high = max over a list. */
export function spread(values: number[]): Range {
  const v = [...values].sort((a, b) => a - b);
  const mid = v.length % 2 ? v[(v.length - 1) / 2] : (v[v.length / 2 - 1] + v[v.length / 2]) / 2;
  return { low: v[0], likely: mid, high: v[v.length - 1] };
}

/**
 * LHV of the fuel as received, MJ/kg, across the category's proxies, using each
 * proxy's measured HHV. Moisture: the user's value, else each proxy's listed value.
 * Returns null when there is no data or a proxy has no moisture and none was given.
 */
export function lhvRange(c: FeedstockCategory, moisturePct?: number): Range | null {
  const ps = proxiesOf(c);
  if (!ps.length) return null;
  const vals: number[] = [];
  for (const p of ps) {
    const m = moisturePct ?? p.moisturePct;
    if (m == null) return null;
    vals.push(lhvWet(p.ultimateDry, m, p.hhvMJPerKgDry));
  }
  return spread(vals);
}

/** Measured HHV vs the Channiwala–Parikh estimate, to check a feedstock entry. */
export function hhvCheck(p: MeasuredFeedstock) {
  return { measured: p.hhvMJPerKgDry, correlation: hhvDry(p.ultimateDry) };
}
