// Pattern: new-case. Optional synthetic AGR LOD evaluation, no master writes.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { simplifyPatch } from './simplify.mjs'

// Two independently indexed 4 m panels with one shared 2 x 2 m opening.
const cellsPerMetre = 8
const panelCells = 4 * cellsPerMetre
const opening = {left:3, right:5, bottom:1, top:3}
function panel(start) {
  const xyz = [], faces = [], ids = new Map()
  function vertex(x, y) {
    const key = x + (2 * panelCells + 1) * y
    if (!ids.has(key)) {
      ids.set(key, xyz.length / 3)
      xyz.push(x / cellsPerMetre, y / cellsPerMetre, 0)
    }
    return ids.get(key)
  }
  for (let y = 0; y < panelCells; y++) for (let x = start; x < start + panelCells; x++) {
    if (x >= opening.left*cellsPerMetre && x < opening.right*cellsPerMetre &&
        y >= opening.bottom*cellsPerMetre && y < opening.top*cellsPerMetre) continue
    const a = vertex(x,y), b = vertex(x+1,y), c = vertex(x+1,y+1), d = vertex(x,y+1)
    faces.push(a,b,c, a,c,d)
  }
  return { positions: Float32Array.from(xyz), indices: Uint32Array.from(faces) }
}

function inspect(p, ids) {
  const edges = new Map(), xs = [], ys = []
  let area = 0, bad = 0
  for (let t = 0; t < ids.length; t += 3) {
    const [a,b,c] = ids.slice(t,t+3)
    const x = i => p[3*i], y = i => p[3*i+1]
    const signed = ((x(b)-x(a))*(y(c)-y(a)) - (y(b)-y(a))*(x(c)-x(a))) / 2
    if (!(signed > 0)) bad++
    area += signed
    for (const [i,j] of [[a,b],[b,c],[c,a]]) {
      xs.push(x(i))
      ys.push(y(i))
      const key = [i,j].sort((a,b)=>a-b).join(',')
      const e = edges.get(key) ?? { count: 0, balance: 0, seam: x(i) === 4 && x(j) === 4,
        opening: ((x(i) === x(j) && [3,5].includes(x(i)) && [y(i),y(j)].every(v=>v>=1 && v<=3)) ||
          (y(i) === y(j) && [1,3].includes(y(i)) && [x(i),x(j)].every(v=>v>=3 && v<=5))) }
      e.count++
      e.balance += i < j ? 1 : -1
      edges.set(key,e)
    }
  }
  const border = new Map()
  for (const [key,e] of edges) {
    if (e.count === 1) border.set(key,e)
    else if (e.count !== 2 || e.balance !== 0) bad++
  }
  return { border, area, bad, boundsXY: [Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)] }
}

const patches = [panel(0),panel(panelCells)]
const before = patches.map(p => inspect(p.positions,p.indices))
const results = []
for (const [fraction, lock] of [[0.1,false],[0.1,true],[0.01,true]]) {
  const hashes = new Set()
  let out
  for (let i=0; i<10; i++) {
    out = await Promise.all(patches.map(p=>simplifyPatch(p.positions,p.indices,fraction,lock)))
    const hash = createHash('sha256')
    for (const p of out) hash.update(p.indices)
    hashes.add(hash.digest('hex'))
  }
  assert.equal(hashes.size,1)
  const after = out.map((p,i)=>inspect(patches[i].positions,p.indices))
  const missing = before.flatMap((p,i)=>[...p.border].filter(([key,e])=>after[i].border.get(key)?.balance !== e.balance))
  const extra = after.flatMap((p,i)=>[...p.border.keys()].filter(k=>!before[i].border.has(k)))
  const seamNodes = after.map((p,i) => new Set([...p.border].filter(([,e])=>e.seam)
    .flatMap(([key])=>key.split(',').map(v=>patches[i].positions[3*v+1]))))
  const unmatchedSeamNodes = seamNodes.flatMap((nodes,i)=>[...nodes].filter(y=>!seamNodes[1-i].has(y)))
  if (lock) {
    assert.equal(unmatchedSeamNodes.length,0)
    assert.equal(missing.length + extra.length,0)
    after.forEach((p,i)=>{
      assert.deepEqual(p.boundsXY,before[i].boundsXY)
      assert.equal(p.bad,0)
      assert.equal(p.area,14)
    })
  }
  results.push({fraction,lock, triangles:out.map(p=>p.indices.length/3),
    unmatchedSeamNodes, missingBorderEdges:missing.length,extraBorderEdges:extra.length,
    missingSeamEdges:missing.filter(([,e])=>e.seam).length,
    missingOpeningEdges:missing.filter(([,e])=>e.opening).length,
    panels:after.map(({border,...stats})=>stats),
    relativeError:out.map(p=>p.relativeError), distinctHashes:hashes.size, sha256:[...hashes][0]})
}
// The AGR adapter must enforce LockBorder, even if the caller requests a lower budget.
const { derive } = await import('./lod.mjs')
const vertices = []
const triangles = []
const material_ids = []
for (const {positions, indices} of patches) {
  const base = vertices.length
  for (let i = 0; i < positions.length; i += 3) vertices.push(Array.from(positions.slice(i,i+3)))
  for (let i = 0; i < indices.length; i += 3) {
    triangles.push(Array.from(indices.slice(i,i+3), n => n + base))
    material_ids.push(base === 0 ? 1 : 2)
  }
}
const body = { name: 'body', vertices, triangles, material_ids }
const source = {source:'from_spec', units:'m', meshes:[body], helpers:[]}
const lod = await derive(source, 0.1)
assert.equal(lod.meshes[0].triangles.length,360)
assert.equal(lod.meshes[0].material_ids.filter(i=>i===1).length,180)
assert.equal(body.triangles.length,3584)
await assert.rejects(derive({...source, meshes:[{...body,uv:[]}]}))
await assert.rejects(derive({...source, meshes:[{...body,material_ids:[]}]}))
await assert.rejects(derive(source,0))
assert.equal(new Set(lod.meshes[0].triangles.flat()).size,lod.meshes[0].vertices.length)
await assert.rejects(derive({...source, meshes:[{...body, triangles:[[0,1,2],[0,1,2]], material_ids:[1,1]}]}))
console.log(JSON.stringify({node:process.version, runsPerCase:10,
  trianglesIn:patches.map(p=>p.indices.length/3),borderEdgesIn:before.map(p=>p.border.size),results},null,2))
