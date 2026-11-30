set -u
# Round 201 resumed series (budget amendment) (OBSERVE). Read-only on fixtures; outputs to $O. See ../autoresearch-delivery-package-r201.md
cd "$(dirname "$0")/../../.."
O=${O:-C:/x/ar201}
STAR=${STAR:-C:/x/staropetrovskiy-maf-claude}
EV=${EV:-"G:/Мой диск/AGR-evidence"}
H=docs/research/autoresearch-delivery-package
mkdir -p "$O/in/vpm" "$O/in/npm" "$O/in/ac08"
pin() { cp -n "$1" "$2"; got=$(sha256sum "$2" | cut -d' ' -f1); [ "$got" = "$3" ] || { echo "HASH DRIFT $2 $got" | tee -a "$O/series.log"; exit 3; }; }
pin "$STAR/final_2026-11-20/VPM/SM_ProezdStaropetrovskyi_ZU_7_A_Ground.zip" "$O/in/vpm/SM_ProezdStaropetrovskyi_ZU_7_A_Ground.zip" 32e415f872c58caaa8ab1b941ef96103027222664e27291ac6ab9225ff338bf0
pin "$STAR/final_2026-11-20/NPM/0205_ProezdStaropetrovskyi_ZU_7_A.zip" "$O/in/npm/0205_ProezdStaropetrovskyi_ZU_7_A.zip" 5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f
pin "$EV/559-tec26-oks-ac08-pilot-v010/0000_Nku_1.zip" "$O/in/ac08/0000_Nku_1.zip" 8f0cb8b7e922850eab15198d0bd40cf2ca1e2bfed12e9c4912173b4aef565ab3
UV="uv run --offline --locked python"
t() { s=$(date +%s%N); "$@"; rc=$?; e=$(date +%s%N); echo "$TAG rc=$rc wall_ms=$(( (e - s) / 1000000 ))" >> "$O/series.log"; }
one() {  # zip profile tag
  z=$1; p=$2; g=$3
  for r in 1 2 3; do TAG="official_${g}_r$r" t sh -c "$UV tools/qa/validate_package.py '$z' --scene --profile $p --json > '$O/official_${g}_r$r.json' 2> '$O/official_${g}_r$r.err'"; done
  TAG="topo_$g" t sh -c "$UV $H/topo_breakdown.py '$z' '$O/topo_$g.json' > '$O/topo_$g.log' 2>&1"
  for r in 1 2 3; do
    TAG="decompose_${g}_r$r" t sh -c "$UV $H/decompose.py '$z' '$O/decompose_${g}_r$r.json' --official '$O/topo_$g.json' --inject > '$O/decompose_${g}_r$r.log' 2>&1"
    TAG="clearance_${g}_r$r" t sh -c "$UV $H/clearance_split.py '$z' $p '$O/clearance_${g}_r$r.json' --inject > '$O/clearance_${g}_r$r.log' 2>&1"
  done
}
# official r1 of starvpm and the whole starnpm block are from series.sh; r2/r3 + splits here
z="$O/in/vpm/SM_ProezdStaropetrovskyi_ZU_7_A_Ground.zip"; p=vpm; g=starvpm
echo "RESUME start" >> "$O/series.log"
for r in 2 3; do TAG="official_${g}_r$r" t sh -c "$UV tools/qa/validate_package.py '$z' --scene --profile $p --json > '$O/official_${g}_r$r.json' 2> '$O/official_${g}_r$r.err'"; done
TAG="topo_$g" t sh -c "$UV $H/topo_breakdown.py '$z' '$O/topo_$g.json' > '$O/topo_$g.log' 2>&1"
for r in 1 2 3; do
  TAG="decompose_${g}_r$r" t sh -c "$UV $H/decompose.py '$z' '$O/decompose_${g}_r$r.json' --official '$O/topo_$g.json' --inject > '$O/decompose_${g}_r$r.log' 2>&1"
  TAG="clearance_${g}_r$r" t sh -c "$UV $H/clearance_split.py '$z' $p '$O/clearance_${g}_r$r.json' --inject > '$O/clearance_${g}_r$r.log' 2>&1"
done
one "$O/in/ac08/0000_Nku_1.zip" npm ac08npm
echo DONE >> "$O/series.log"
