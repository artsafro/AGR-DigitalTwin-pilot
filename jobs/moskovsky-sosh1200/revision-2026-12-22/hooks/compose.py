"""Hook before export: weld, assign smoothing groups and write the four delivery meshes as flat arrays for Max.

Pattern: n/a | new-case: hand-over from job arrays to the delivered Max nodes (names, pivots, materials kept).
usage: python compose.py WORKDIR
"""
import collections
import json
import pickle
import sys
from pathlib import Path

import numpy as np

W = Path(sys.argv[1]); sys.path.insert(0, str(W / "scripts"))
from load import load  # noqa: E402

PIV = np.array([-9681.0, -7016.0, 189.7])
# run by 3dsmaxbatch 2027 after this hook: python compose.py WORKDIR writes it to WORKDIR/out/assemble.ms
ASSEMBLE = r'''-- Hook at export: put the composed meshes into a copy of the delivered scene, save a new version and the FBX.
(
 local W = "C:/x/moskovsky-rev/"; local O = W + "deliver_v007/"; local f = createFile (W + "out/assemble.txt") encoding:#utf8
 if doesFileExist (O + "scene_rev_2026-12-22_v007.max") do throw "output exists"
 loadMaxFile (W + "scene/scene_copy.max") quiet:true useFileUnits:true
 fn rd b n = (local a = #(); a[n] = 0; a)
 for p in #("Ground","GroundEl","GroundElGlass","Flora") do (
  local o = getNodeByName ("SM_77_17_0000000_12991_" + p); local tm0 = o.transform; local mt = o.material
  local b = fopen (W + "out/" + p + ".bin") "rb"; local nv = ReadLong b; local nf = ReadLong b; local nt = ReadLong b
  local m = TriMesh(); setNumVerts m nv; setNumFaces m nf
  for i=1 to nv do setVert m i [ReadFloat b, ReadFloat b, ReadFloat b]
  for i=1 to nf do (setFace m i [ReadLong b, ReadLong b, ReadLong b]; setFaceMatID m i 1; setEdgeVis m i 1 true; setEdgeVis m i 2 true; setEdgeVis m i 3 true)
  for i=1 to nf do setFaceSmoothGroup m i (ReadLong b)
  meshop.setNumMaps m 2; meshop.setMapSupport m 1 true; meshop.setNumMapVerts m 1 nt; meshop.setNumMapFaces m 1 nf
  for i=1 to nt do meshop.setMapVert m 1 i [ReadFloat b, ReadFloat b, 0]
  for i=1 to nf do meshop.setMapFace m 1 i [ReadLong b, ReadLong b, ReadLong b]
  fclose b; o.mesh = m; update o; o.transform = tm0; o.material = mt
  format "NODE|%|%|verts=%|faces=%|tm=%|mat=%\n" o.name (classof o.baseobject) o.mesh.numverts o.mesh.numfaces o.transform o.material.name to:f
 )
 for t in (getClassInstances BitmapTexture) do (local n = filenameFromPath t.filename; local g = O + "textures/" + n; format "MAP|%|%\n" n (doesFileExist g) to:f; if doesFileExist g do (t.filename = g; try (reload t) catch ()))
 for p in #("GroundEl","Flora") do (local mt = (getNodeByName ("SM_77_17_0000000_12991_" + p)).material; local b = BitmapTexture filename:(O + "textures/T_77_17_0000000_12991_" + p + "_o_1.png") name:("T_77_17_0000000_12991_" + p + "_o_1"); b.monoOutput = 0; mt.cutout_map = b; mt.cutout_map_on = true; format "CUTOUT|%|%\n" p mt.cutout_map.filename to:f)
 saveMaxFile (O + "scene_rev_2026-12-22_v007.max") quiet:true
 FBXExporterSetParam "ResetExport"
 for q in #(#("SmoothingGroups",true),#("NormalsPerPoly",false),#("TangentSpaceExport",false),#("Triangulate",true),#("Animation",false),#("Cameras",false),#("Lights",false),#("EmbedTextures",true),#("ShowWarnings",false)) do try (FBXExporterSetParam q[1] q[2]) catch (format "PARAM|%|failed\n" q[1] to:f)
 try (FBXExporterSetParam "UpAxis" "Z") catch (); try (FBXExporterSetParam "ConvertUnit" "m") catch ()
 exportFile (W + "out/max_v007.fbx") #noPrompt selectedOnly:false using:FBXEXP
 local U = "C:/Users/artsa/Desktop/!3D viz/!Weltbau/9_Московский/npm/itog_rev_2026-12-22_v2/"
 for t in (getClassInstances BitmapTexture) do (local g = U + "textures/" + (filenameFromPath t.filename); if doesFileExist g do t.filename = g)
 if not (doesFileExist (U + "scene_rev_2026-12-22_v2.max")) do format "USER|%\n" (saveMaxFile (U + "scene_rev_2026-12-22_v2.max") quiet:true) to:f
 format "DONE\n" to:f; close f
)
'''


def weld(P, key):
    """key: (n, 3) hashable corner ids -> vertex table"""
    _, first, inv = np.unique(key.reshape(-1), return_index=True, return_inverse=True)
    return P.reshape(-1, 3)[first], inv.reshape(-1, 3)


def posid(P, chunk, base):
    k = np.c_[np.repeat(chunk, 3), np.round(P.reshape(-1, 3), 4)]; _, i = np.unique(k, axis=0, return_inverse=True)
    return i.reshape(-1, 3) + base


def groups(V, F, N=None, has=None):
    """smoothing groups: patches joined over coplanar edges or over edges the delivered normals smoothed"""
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); fn /= np.maximum(np.linalg.norm(fn, axis=1), 1e-15)[:, None]
    ed = collections.defaultdict(list)
    for i, t in enumerate(F.tolist()):
        for k in range(3):
            a, b = t[k], t[(k + 1) % 3]; ed[(a, b) if a < b else (b, a)].append(i)
    p = list(range(len(F)))

    def f(x):
        while p[x] != x:
            p[x] = p[p[x]]; x = p[x]
        return x
    for (a, b), fs in ed.items():
        for j in fs[1:]:
            i = fs[0]; ok = fn[i] @ fn[j] > .99985
            if not ok and N is not None and has[i] and has[j]:
                na = {v: N[i][k] for k, v in enumerate(F[i])}; nb = {v: N[j][k] for k, v in enumerate(F[j])}
                ok = min(na[a] @ nb[a], na[b] @ nb[b]) > .9995
            if ok:
                p[f(i)] = f(j)
    r = np.array([f(i) for i in range(len(F))]); vp = collections.defaultdict(set)
    for i, t in enumerate(F.tolist()):
        for v in t:
            vp[v].add(int(r[i]))
    adj = collections.defaultdict(set)
    for s in vp.values():
        for a in s:
            adj[a] |= s
    col = {}
    for a in sorted(adj, key=lambda a: -len(adj[a])):
        used = {col[b] for b in adj[a] if b in col}; col[a] = next((c for c in range(32) if c not in used), 31)
    return np.array([1 << col[x] for x in r.tolist()], dtype=np.uint32), len(col), max(col.values()) + 1


def apart(V, F, tol=.0023):
    """vertices of different bodies closer than 2 mm count as doubles in SINTEZ 2.3.7: move one of them 3 mm in plan"""
    V = V.copy(); n = 0
    for _ in range(4):
        g = collections.defaultdict(list); c = np.floor(V / tol).astype(np.int64); hit = []
        for i, k in enumerate(map(tuple, c)):
            g[k].append(i)
        off = [(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)]
        for k, a in g.items():
            for o in off:
                for j in g.get((k[0] + o[0], k[1] + o[1], k[2] + o[2]), ()):
                    for i in a:
                        if i < j and np.linalg.norm(V[i] - V[j]) < tol:
                            hit.append((i, j))
        if not hit:
            break
        for q, (i, j) in enumerate(hit):
            t = q * 2.4; V[j, :2] += .0032 * np.array([np.cos(t), np.sin(t)]); n += 1
    print("moved apart", n, "left", len(hit)); return V


def unfold(UV, side):
    """give zero-area UV faces a 1.5 px triangle at the same place, so the colour stays"""
    a = np.abs((UV[:, 1, 0] - UV[:, 0, 0]) * (UV[:, 2, 1] - UV[:, 0, 1]) - (UV[:, 1, 1] - UV[:, 0, 1]) * (UV[:, 2, 0] - UV[:, 0, 0])) / 2; z = a < 1e-9
    m = UV[z].mean(1); s = 1.5 / side; UV = UV.copy(); UV[z] = np.stack([m + [-s / 3, -s / 3], m + [2 * s / 3, -s / 3], m + [-s / 3, 2 * s / 3]], 1); print("unfolded", int(z.sum())); return UV


def density(V, F, UV, side=2048):
    """swatch faces of the ground: keep 11-38 px/m after vertices were moved"""
    p = V[F]; A = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / 2; c = UV.mean(1); UV = UV.copy()
    a = np.abs((UV[:, 1, 0] - UV[:, 0, 0]) * (UV[:, 2, 1] - UV[:, 0, 1]) - (UV[:, 1, 1] - UV[:, 0, 1]) * (UV[:, 2, 0] - UV[:, 0, 0])) / 2; td = side * np.sqrt(a / A)
    bad = (c[:, 0] > .75) & (c[:, 1] < .25) & ((td < 11) | (td > 38)); k = (20 / td[bad])[:, None, None]; o = UV[bad].min(1, keepdims=True); UV[bad] = o + (UV[bad] - o) * k; print("density fixed", int(bad.sum())); return UV


def write(name, V, F, UV, sg):
    nrm = lambda v: np.cross(v[F[:, 1]] - v[F[:, 0]], v[F[:, 2]] - v[F[:, 0]])
    V1 = apart(V, F); turned = int(((nrm(V) * nrm(V1)).sum(1) <= 0).sum()); assert turned == 0, f"{name}: {turned} faces turned over by moving vertices apart"
    V = V1; UV = unfold(UV, {"GroundEl": 512}.get(name, 2048)) if name != "Ground" else density(V, F, UV)
    p = V[F]; f0 = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]); print(name, "flat bodies flipped", int(((np.abs(p[:, :, 2] - p[:, :1, 2]).max(1) < 1e-4) & (np.abs(p[:, 0, 2] - 189.70816) < 5e-4) & (f0[:, 2] < 0)).sum()))
    uv, ui = np.unique(np.round(UV.reshape(-1, 2), 7), axis=0, return_inverse=True); ui = ui.reshape(-1, 3)
    with open(W / f"out/{name}.bin", "wb") as f:
        np.array([len(V), len(F), len(uv)], "<i4").tofile(f); (V - PIV).astype("<f4").tofile(f); (F + 1).astype("<i4").tofile(f); sg.astype("<u4").view("<i4").tofile(f); uv.astype("<f4").tofile(f); (ui + 1).astype("<i4").tofile(f)
    p = V[F]; a = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / 2; bad = (F[:, 0] == F[:, 1]) | (F[:, 1] == F[:, 2]) | (F[:, 0] == F[:, 2])
    return dict(verts=len(V), tris=len(F), uv=len(uv), min_area=float(a.min()), degenerate=int(bad.sum()), box=np.round([V.min(0), V.max(0)], 3).tolist(), uv_box=[UV.min((0, 1)).round(4).tolist(), UV.max((0, 1)).round(4).tolist()])


rep = {}
parts = pickle.load(open(W / "out/ground_parts.pkl", "rb")); P, U, K, b = [], [], [], 0
for n, v, f, u in parts:
    P.append(v[f]); U.append(u); K.append(f + b); b += len(v)
V, F = weld(np.concatenate(P), np.concatenate(K)); sg, np_, nc = groups(V, F); rep["Ground"] = write("Ground", V, F, np.concatenate(U), sg) | {"patches": np_, "colours": nc}

E = pickle.load(open(W / "out/el_parts.pkl", "rb")); P3, UV, keep, cuts = E["el"]; V0, F0, *_ = load(3); ch = np.zeros(len(P3) - len(keep), int)
for c in cuts:
    ch[c:] += 1
key = np.concatenate([F0[keep], posid(P3[len(keep):], ch, len(V0))]); V, F = weld(P3, key); N0 = np.load(W / "data/old_el_normals.npz")["n"]; N = np.zeros((len(P3), 3, 3)); has = np.zeros(len(P3), bool); N[:len(keep)] = N0[keep]; has[:len(keep)] = True
# rotated bodies: compare angles inside one body only, so the old normals still tell which edges were smooth
sg, np_, nc = groups(V, F, N, has); rep["GroundEl"] = write("GroundEl", V, F, UV, sg) | {"patches": np_, "colours": nc}

G, GU = E["glass"]; VG, FG, *_ = load(4); V, F = weld(G, FG); sg, np_, nc = groups(V, F); rep["GroundElGlass"] = write("GroundElGlass", V, F, GU, sg) | {"patches": np_, "colours": nc}

A, B, km, cut = pickle.load(open(W / "out/flora_parts_new.pkl", "rb")); V1, F1, *_ = load(1); ch = np.zeros(len(A) - len(km), int); ch[cut] = 1; ch = np.cumsum(ch)
V, F = weld(A, np.concatenate([F1[km], posid(A[len(km):], ch, len(V1))])); sg, np_, nc = groups(V, F); rep["Flora"] = write("Flora", V, F, B, sg) | {"patches": np_, "colours": nc}
(W / "out/assemble.ms").write_text(ASSEMBLE, encoding="utf-8-sig", newline="\n")
json.dump(rep, open(W / "out/compose.json", "w"), indent=1); print(json.dumps(rep, indent=0)); print("total tris", sum(r["tris"] for r in rep.values()))
