"""Read-only probe: round-trip identity + geometry degree histograms for the fixtures (#217)."""
import io, sys, zipfile, hashlib, json
sys.path.insert(0, __file__.rsplit('\\', 1)[0].rsplit('/', 1)[0])
import fbx_tri as F

for zpath in sys.argv[1:]:
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            if not info.filename.lower().endswith('.fbx'):
                continue
            data = z.read(info)
            doc = F.parse(data)
            again = F.serialise(doc)
            rows = []
            for g in F.geometries(doc):
                _, pvi, _ = F.array(F.child(g, b'PolygonVertexIndex').props[0])
                h = {}
                for p in F.polygons(pvi):
                    h[len(p)] = h.get(len(p), 0) + 1
                if set(h) != {3}:
                    rows.append((F.geometry_name(g), h))
            print(zpath.split('/')[-2], info.filename, doc['version'], 'roundtrip_identical=', again == data,
                  len(data), len(again), 'geoms', len(F.geometries(doc)), 'non_tri', rows[:8])
