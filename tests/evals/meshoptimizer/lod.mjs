// Pattern: new-case. Optional synthetic AGR LOD evaluation, no master writes.
// Synthetic from_spec mesh dumps only. Keep the master, derive a separate triangle LOD.
import { readFile, writeFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'
import { simplifyPatch } from './simplify.mjs'

function check(ok, reason) {
  if (!ok) throw new Error(reason)
}

// Measure on the original doubles, even though meshoptimizer selects indices in float32.
function measure(vertices, axis, indices) {
  const x = (axis+1)%3, y = (axis+2)%3
  let area = 0
  const edges = new Map()
  for (let i = 0; i < indices.length; i += 3) {
    const a = indices[i], b = indices[i+1], c = indices[i+2]
    const p = vertices[a], q = vertices[b], r = vertices[c]
    const cross = (q[x]-p[x])*(r[y]-p[y]) - (q[y]-p[y])*(r[x]-p[x])
    check(Number.isFinite(cross) && cross !== 0 && cross*area >= 0, 'Degenerate or inverted patch')
    area += cross/2
    for (const [u,v] of [[a,b],[b,c],[c,a]]) {
      const key = u < v ? u+','+v : v+','+u
      const direction = u < v ? 1 : -1
      if (edges.has(key)) check(edges.get(key) === -direction, 'Non-manifold patch')
      edges.set(key, (edges.get(key) ?? 0) + direction)
    }
  }
  return {area, border: new Map([...edges].filter(([,balance]) => balance !== 0))}
}

// Map to the smallest indexed stream for each patch, then compact the final LOD.
function compact(indices) {
  const originals = [...new Set(indices)]
  const local = new Map(originals.map((v,i)=>[v,i]))
  return { originals, indices: Uint32Array.from(indices, n=>local.get(n)) }
}

async function reduceMesh(mesh, fraction) {
  const {name, vertices, triangles, material_ids: ids} = mesh
  const fields = ['name','vertices','triangles','material_ids','polygon_sizes','polygons']
  check(Object.keys(mesh).every(k=>fields.includes(k)), 'Unsupported mesh attributes')
  check(vertices.every(v=>v.length===3 && v.every(Number.isFinite)), 'Invalid XYZ')
  check(triangles.length && ids.length === triangles.length, 'Missing material IDs')
  const groups = new Map()
  const output = {name, vertices, triangles:[], material_ids:[]}
  for (const [i, tri] of triangles.entries()) {
    const id = ids[i]
    check(Number.isInteger(id) && id > 0, 'Invalid material')
    check(tri.length === 3 && tri.every(n=>Number.isInteger(n) && n>=0 && n<vertices.length), 'Invalid triangle')
    const [p,q,r] = tri.map(n=>vertices[n])
    const axis = [0,1,2].find(k=>p[k]===q[k] && p[k]===r[k])
    if (axis === undefined) {
      output.triangles.push(tri)
      output.material_ids.push(id)
      continue
    }
    const key = [id,axis,p[axis]].join(':')
    if (!groups.has(key)) groups.set(key, {axis,id,indices:[]})
    groups.get(key).indices.push(...tri)
  }
  for (const {axis,id,indices} of groups.values()) {
    const before = measure(vertices,axis,indices)
    const patch = compact(indices)
    const positions = Float32Array.from(patch.originals.flatMap(n=>vertices[n]))
    const result = await simplifyPatch(positions, patch.indices, fraction)
    const reduced = result.indices.map(n=>patch.originals[n])
    const after = measure(vertices,axis,reduced)
    check(Math.abs(after.area-before.area) <= 1e-9*Math.abs(before.area), 'Changed winding or area')
    check(after.border.size === before.border.size && [...before.border].every(
      ([k,v])=>after.border.get(k)===v), 'Changed patch boundary')
    for (let i = 0; i < reduced.length; i += 3) {
      output.triangles.push(Array.from(reduced.subarray(i,i+3)))
      output.material_ids.push(id)
    }
  }
  const used = compact(output.triangles.flat())
  output.vertices = used.originals.map(n=>vertices[n])
  output.triangles = output.triangles.map((_,i)=>Array.from(used.indices.subarray(3*i,3*i+3)))
  return output
}

export async function derive(source, fraction=0.1) {
  check(Number.isFinite(fraction) && fraction > 0 && fraction <= 1, 'Invalid target ratio')
  check(source.source==='from_spec' && source.units==='m' && source.meshes.length, 'Expected AGR from_spec dump')
  const meshes = []
  for (const mesh of source.meshes) meshes.push(await reduceMesh(mesh,fraction))
  return {source:'meshoptimizer-lod', units:'m', helpers:source.helpers, meshes}
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [input, output, target='0.1'] = process.argv.slice(2)
  check(input && output, 'node lod.mjs mesh.json new-lod.json [fraction]')
  const lod = await derive(JSON.parse(await readFile(input,'utf8')),Number(target))
  await writeFile(output, JSON.stringify(lod), {flag:'wx'})
}
