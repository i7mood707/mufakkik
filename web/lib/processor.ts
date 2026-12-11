/**
 * Process options for a processor (/processor page): which of gasification,
 * pyrolysis and combustion they can run on this feedstock, and what each gives.
 *
 * No invented numbers. Things that depend on the processor's own plant are inputs:
 *   - which equipment they have
 *   - conversion efficiency to electricity or heat (if they know it)
 *   - their gasifier conditions (T, SR, SBR)
 * Without an efficiency, energy is shown as chemical energy (an upper limit), and the
 * options are listed but not ranked against each other.
 */

import type { Range } from "./feedstock";
import { thermalWarnings } from "./plastics";
import { predictProducts, type GasifierConditions, type ProductsMeta, type RunModel, type ProductsResult } from "./products";
import { equilibrium, stoichO2PerKg, type GasifierResult } from "./equilibrium";
import type { MeasuredFeedstock } from "./feedstock";
import { lhvWet } from "./hhv";
import { predictPyrolysis, type PyrolysisConditions, type PyrolysisMeta, type PyrolysisResult } from "./pyrolysis";

export type Process = "gasification" | "pyrolysis" | "combustion";

export interface ProcessorInput {
  feedstock: MeasuredFeedstock;
  /** mass as found, kg (low / likely / high) */
  massKg: Range;
  /** moisture of the material as found, wt % */
  moisturePct: number;
  equipment: Process[];
  /** resin codes if the material is plastic */
  resinCodes?: number[];
  /** processor's own conversion efficiency, 0..1, per process (optional) */
  efficiency?: Partial<Record<Process, Range>>;
  gasifier?: GasifierConditions;
  pyrolyzer?: PyrolysisConditions;
}

export interface ProcessOption {
  process: Process;
  available: boolean;
  reasonsAr: string[];
  /** chemical energy entering the process, kWh */
  feedEnergyKWh: Range;
  /** energy after the processor's efficiency, kWh, when they gave one */
  usefulKWh?: Range;
  gas?: ProductsResult & { totalGasKWh: Range; equilibriumCeiling?: GasifierResult };
  pyrolysis?: PyrolysisResult;
}

const scale = (r: Range, k: Range | number): Range =>
  typeof k === "number"
    ? { low: r.low * k, likely: r.likely * k, high: r.high * k }
    : { low: r.low * k.low, likely: r.likely * k.likely, high: r.high * k.high };

/** Each ONNX model has its own runner (one InferenceSession per file in the browser). */
export interface Models {
  products?: { run: RunModel; meta: ProductsMeta };
  pyrolysis?: { run: RunModel; meta: PyrolysisMeta };
}

export async function processOptions(inp: ProcessorInput, models?: Models): Promise<ProcessOption[]> {
  const f = inp.feedstock;
  const lhv = lhvWet(f.ultimateDry, inp.moisturePct, f.hhvMJPerKgDry); // MJ/kg as found
  const feedEnergyKWh = scale(inp.massKg, lhv / 3.6);
  const warnings = thermalWarnings(inp.resinCodes ?? []);
  const options: ProcessOption[] = [];

  for (const process of ["gasification", "pyrolysis", "combustion"] as Process[]) {
    const reasonsAr: string[] = [...warnings];
    let available = inp.equipment.includes(process);
    if (!available) reasonsAr.push("لا يوجد لديك جهاز لهذه العملية");
    if (warnings.length) available = false;

    const opt: ProcessOption = { process, available, reasonsAr, feedEnergyKWh };
    const eff = inp.efficiency?.[process];
    if (eff) opt.usefulKWh = scale(feedEnergyKWh, eff);

    if (process === "gasification" && available) {
      if (!models?.products || !inp.gasifier) {
        reasonsAr.push("أدخل ظروف المغوّز (الحرارة، نسبة الأكسجين، البخار) لتوقّع الغاز");
      } else if (inp.gasifier.SR <= 0) {
        // ml/eval_steam_model.py: 100 steam-only runs from 17 articles (Moreno 2024); on unseen articles no model
        // predicted H2, CO2 or CH4 better than the average of the other articles -> no number is shown.
        reasonsAr.push("التغويز بالبخار فقط (بدون هواء أو أكسجين) لا نعطي له رقمًا: اختبرنا 100 تجربة من 17 بحثًا، وعلى أبحاث لم يرها النموذج لم يتوقع H2 ولا CO2 ولا CH4 أفضل من المتوسط");
      } else {
        const p = await predictProducts(models.products.run, models.products.meta, f, inp.gasifier, inp.moisturePct);
        if (p.outOfRange.length) reasonsAr.push(`خارج نطاق بيانات التدريب: ${p.outOfRange.join("، ")}`);
        // dry mass: model yields are per kg biomass as in the dataset
        const dryMass = scale(inp.massKg, 1 - inp.moisturePct / 100);
        let ceiling: GasifierResult | undefined;
        try {
          ceiling = equilibrium({
            fuel: f.ultimateDry, moisturePct: inp.moisturePct, T: inp.gasifier.T_K,
            o2PerKg: inp.gasifier.SR * stoichO2PerKg(f.ultimateDry), // same SR definition as the dataset
            steamPerKg: inp.gasifier.SBR,
          });
        } catch {
          ceiling = undefined;
        }
        if (p.noteAr) reasonsAr.push(p.noteAr);
        // Energy conservation: the cold gas cannot hold more energy than the fuel fed. In a 1-million-input
        // stress test (ml/stress_test.py) 0.2 % of cases exceeded it (very high steam, little O2: such runs need
        // outside heat), so cap each bound at the feed energy and say so.
        const gasKWh = scale(dryMass, p.gasKWhPerKg);
        const capped = (["low", "likely", "high"] as const).some((k) => gasKWh[k] > feedEnergyKWh[k]);
        for (const k of ["low", "likely", "high"] as const) gasKWh[k] = Math.min(gasKWh[k], feedEnergyKWh[k]);
        if (capped) reasonsAr.push("طاقة الغاز المتوقعة تجاوزت طاقة الوقود نفسه فحُدّت بها؛ هذه الظروف (بخار كثير وأكسجين قليل) تحتاج حرارة خارجية");
        opt.gas = { ...p, totalGasKWh: gasKWh, equilibriumCeiling: ceiling };
      }
    }
    if (process === "pyrolysis" && available) {
      if (!models?.pyrolysis || !inp.pyrolyzer) {
        reasonsAr.push("أدخل ظروف التحلل الحراري (الحرارة على الأقل) لتوقّع الفحم والزيت");
      } else {
        const p = await predictPyrolysis(models.pyrolysis.run, models.pyrolysis.meta, f, inp.pyrolyzer, inp.moisturePct, inp.massKg);
        if (p.outOfRange.length) reasonsAr.push(`خارج نطاق بيانات التدريب: ${p.outOfRange.join("، ")}`);
        reasonsAr.push(...p.notesAr);
        opt.pyrolysis = p;
      }
    }
    options.push(opt);
  }
  return options;
}
