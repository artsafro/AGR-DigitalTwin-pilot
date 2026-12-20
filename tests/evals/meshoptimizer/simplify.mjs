// Pattern: new-case. Optional synthetic AGR LOD evaluation, no master writes.
import { MeshoptSimplifier as opt } from 'meshoptimizer'

// One indexed material patch at a time. Reuse all vertex streams unchanged.
export async function simplifyPatch(positions, indices, fraction = 0.1, lock = true) {
  if (!(positions instanceof Float32Array) || positions.length % 3 ||
      !positions.every(Number.isFinite) || !(indices instanceof Uint32Array) ||
      !indices.length || indices.length % 3 || indices.some(i => i >= positions.length / 3) ||
      !(fraction > 0 && fraction <= 1)) throw new TypeError('Invalid indexed XYZ patch or fraction')
  if (!opt.supported) throw new Error('WebAssembly unavailable')
  await opt.ready
  const target = 3 * Math.ceil(indices.length / 3 * fraction)
  const [output, relativeError] = opt.simplify(indices, positions, 3, target,
    0.001, lock ? ['LockBorder'] : [])
  return { indices: output, relativeError }
}
