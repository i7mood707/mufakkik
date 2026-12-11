/** One shared download of the gasifier model per page: the intro and the 3D viewer both await the same promise. */
import { GLTFLoader, type GLTF } from "three/addons/loaders/GLTFLoader.js";
import { DRACOLoader } from "three/addons/loaders/DRACOLoader.js";

const listeners = new Set<(f: number) => void>();
let fraction = 0;
let pending: Promise<GLTF> | undefined;

/** Starts the download on the first call. onProgress gets the downloaded fraction 0..1 (bytes, before decoding). */
export function loadGasifier(onProgress?: (f: number) => void): Promise<GLTF> {
  if (onProgress) { listeners.add(onProgress); onProgress(fraction); }
  pending ??= (async () => {
    const draco = new DRACOLoader().setDecoderPath("/draco/"); // decoder served locally from public/draco
    try {
      return await new GLTFLoader().setDRACOLoader(draco).loadAsync("/models/gasifier.glb", (e) => {
        // no Content-Length (compressed response): approach 1 smoothly instead of jumping
        fraction = e.lengthComputable && e.total ? e.loaded / e.total : 1 - Math.exp(-e.loaded / 3e6);
        listeners.forEach((l) => l(fraction));
      });
    } finally {
      draco.dispose();
    }
  })();
  return pending;
}
