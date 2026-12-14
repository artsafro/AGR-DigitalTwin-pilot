"""new-case: TEC26 copy of jobs/KPP1/scripts/package_vpm.py (KPP1 recipe, card #559). Assemble a TEC26 VPM OKS package (TEC26 copy of jobs/KPP1/scripts/package_vpm.py; spec not needed, TEC26 values): FBX + external PNG set + GeoJSON -> SM_<Address>.zip.

Usage: py -3 package_vpm.py <package_dir> <textures_dir> [--no-geojson]
--no-geojson: user decision 2026-10-07 [D224] (GeoJSON, coordinates and district code deferred) -> ZIP holds
FBX + PNG only; the GeoJSON checks are reported as excluded, not passed.
<package_dir> holds SM_<Address>.fbx (export_vpm.py); its parent holds export_meta.json and
thumbnail_256.jpg. GeoJSON follows reg App.3 (p.51-55): literal ObjectFeature, exact key order.
Values are written only when the source supports them; unknown OKS values stay "" (numbers) or
null (coordinates) and are listed in package_report.json as blockers - never invented
(docs/domain/conflicts.md #2, ADR: review, never invent).
"""
import base64, json, os, shutil, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from adapters.max.agr_tools import package_core

pkg, tex = sys.argv[1:3]
NO_GEOJSON = "--no-geojson" in sys.argv
meta = json.load(open(os.path.join(pkg, "..", "export_meta.json")))
A = meta["address"]
stem = f"SM_{A}"

if package_core.member_problem(stem + ".zip"):
    raise SystemExit("invalid package address")
folder = Path(pkg).absolute()
zpath = folder.parent / (stem + ".zip")
report_path = folder.parent / "package_report.json"
gpath = folder / (stem + ".geojson")
fbx = folder / (stem + ".fbx")
textures = sorted(f for f in Path(tex).iterdir() if f.name.startswith(f"T_{A}_") and f.suffix == ".png")
package_core.check_oks_stage(zpath, [report_path, gpath, *(folder / f.name for f in textures)],
                             [fbx, *folder.iterdir(), *textures])
expected = dict(meta.get("exported_sha256", {}))
for name, record in meta.get("fbx_records", {}).items():
    digest = record["fbx_sha256"]
    if expected.setdefault(name, digest) != digest:
        raise ValueError("conflicting export hashes")
for f in textures:
    shutil.copy2(f, folder / f.name)

H_RELIEF = 170.50  # AC08 DWG note 1ADF: project zero 170.50 (jobs/TEC26-OKS/AC08/MATERIALS.md)
h_otn = meta["h_otn_model_max_z_m"]
img = base64.b64encode(open(meta["thumbnail"], "rb").read()).decode("ascii")
props = {
    "address": "", "okrug": "", "rajon": "",
    "name": "Контейнер низковольтных комплектных устройств (НКУ)",  # AC08 DWG title block
    "developer": "", "designer": "", "cadNum": "", "FNO_code": "", "FNO_name": "", "ZU_area": "",
    "h_relief": H_RELIEF, "h_otn": h_otn, "h_abs": round(H_RELIEF + h_otn, 2),
    "s_obsh": "", "s_naz": "", "s_podz": "", "spp_gns": "", "act_AGR": "",
    "imageBase64": img, "other": "",
}
glasses = {f"M_{A}_MainGlass_1": {  # Revit: ADSK_Стекло_Прозрачное бесцветное (clear); values are proposals
    "color_RGB": {"Red": 225, "Green": 235, "Blue": 235},
    "transparency": 0.2, "refraction": 1.5, "roughness": 0.05, "metallicity": 0.0}}
geo = {"type": "FeatureCollection", "features": [{
    "type": "ObjectFeature", "properties": props,
    "geometry": {"type": "Point", "coordinates": [None, None]},
    "Glasses": [glasses]}]}  # list with one object keyed by glass material (reg p.51-52 example)
if not NO_GEOJSON:
    with gpath.open("x", encoding="utf-8") as stream:
        json.dump(geo, stream, ensure_ascii=False, indent=2)

members = sorted(os.listdir(pkg))
package_core.write_oks_archive(pkg, stem, members, "vpm_oks", expected)

blockers = ([k for k, v in props.items() if v == "" and k != "other"] + ["geometry.coordinates (MSK-77)"]
            if not NO_GEOJSON else ["GeoJSON deferred by the user (2026-10-07, KPP; TEC26 card #559 out of scope) [D224]"])
report = {"zip": os.path.abspath(zpath), "zip_bytes": os.path.getsize(zpath),
          "files": members, "geojson_blockers_unknown_in_source": blockers,
          "geojson_proposals": ["Glasses values (colour/transparency/refraction/roughness/metallicity)"],
          "address_placeholder": A}
with report_path.open("x", encoding="utf-8") as stream:
    json.dump(report, stream, ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in report.items() if k != "files"}, ensure_ascii=False, indent=1), len(report["files"]), "files")
