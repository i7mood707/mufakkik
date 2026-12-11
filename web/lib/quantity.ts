/**
 * Pile quantity from one photo with a reference object (reference-object method).
 *
 * The user places an object of known length next to the pile (same distance from
 * the camera) and marks its two ends, the pile's width and its height on the photo.
 * Scale = real length / pixel length. A single photo cannot show depth, so the user
 * gives depth as a multiple of width, or marks it on a second photo.
 *
 * Volume uses three textbook solid shapes over an elliptical base of width w and
 * depth d, and height h. They bracket real piles; the result is a range, not a
 * measurement:
 *   cone            V = π w d h / 12   (pointed pile)       -> low
 *   paraboloid      V = π w d h / 8    (rounded heap)       -> likely
 *   half-ellipsoid  V = π w d h / 6    (full, dome-shaped)  -> high
 *
 * Mass = volume × bulk density. Bulk density is a TODO per feedstock (feedstock.ts),
 * so mass returns null until it is known.
 */

import type { Range } from "./feedstock";

export interface PixelLine {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export const pixelLength = (l: PixelLine) => Math.hypot(l.x2 - l.x1, l.y2 - l.y1);

export interface PileMarks {
  /** real length of the reference object, metres (user enters or picks it) */
  referenceLengthM: number;
  reference: PixelLine;
  width: PixelLine;
  height: PixelLine;
  /** depth as a multiple of width: [low, high]. Default [1, 1] = round base. */
  depthToWidth?: [number, number];
}

export interface PileSize {
  metresPerPixel: number;
  widthM: number;
  heightM: number;
  depthM: [number, number];
  volumeM3: Range;
}

export function pileSize(m: PileMarks): PileSize {
  const refPx = pixelLength(m.reference);
  if (refPx < 20) throw new Error("Reference object is too small in the photo: move closer or use a larger object");
  const s = m.referenceLengthM / refPx;
  const w = pixelLength(m.width) * s;
  const h = pixelLength(m.height) * s;
  const [kLo, kHi] = m.depthToWidth ?? [1, 1];
  const dLo = w * kLo;
  const dHi = w * kHi;
  const dMid = (dLo + dHi) / 2;
  return {
    metresPerPixel: s,
    widthM: w,
    heightM: h,
    depthM: [dLo, dHi],
    volumeM3: {
      low: (Math.PI * w * dLo * h) / 12,
      likely: (Math.PI * w * dMid * h) / 8,
      high: (Math.PI * w * dHi * h) / 6,
    },
  };
}

/** Mass range in kg, or null while bulk density is unknown. */
export function pileMassKg(volume: Range, bulkDensity: Range | null): Range | null {
  if (!bulkDensity) return null;
  return {
    low: volume.low * bulkDensity.low,
    likely: volume.likely * bulkDensity.likely,
    high: volume.high * bulkDensity.high,
  };
}

/** Energy range in kWh from a mass range and an LHV range (MJ/kg as received). */
export function energyKWh(massKg: Range, lhv: Range): Range {
  return {
    low: (massKg.low * lhv.low) / 3.6,
    likely: (massKg.likely * lhv.likely) / 3.6,
    high: (massKg.high * lhv.high) / 3.6,
  };
}

/** Dry residue mass from a tree count (e.g. palms at the seasonal pruning), kg. */
export function massFromTrees(trees: number, dryKgPerTree: Range): Range {
  return { low: trees * dryKgPerTree.low, likely: trees * dryKgPerTree.likely, high: trees * dryKgPerTree.high };
}
