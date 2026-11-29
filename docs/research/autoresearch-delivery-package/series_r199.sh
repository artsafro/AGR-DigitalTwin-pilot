set -u
cd C:/Users/artsafro/agr-pilot/AGR-DigitalTwin/.worktrees/t_5d204e69
O=C:/x/ar199
mkdir -p $O
P="uv run --offline --locked python docs/research/autoresearch-delivery-package/clearance_split.py"
run() { s=$(date +%s%N); $P "$1" "$2" "$O/split_$3_r$4.json" --inject > "$O/split_$3_r$4.log" 2>&1; rc=$?; e=$(date +%s%N); echo "$3 r$4 rc=$rc wall_ms=$(( (e - s) / 1000000 ))" >> $O/series.log; }
for r in 1 2 3; do
run C:/x/ar197/in/0000_Kpp_1.zip npm kpp1npm $r
run C:/x/ar197/in/kpp1vpm/SM_Kpp_1.zip vpm kpp1vpm $r
run C:/x/ar197/in/SM_Elevatornaya_1.zip vpm elv $r
run C:/x/ar197/in/ac08v010/0000_Nku_1.zip npm ac08npm $r
run C:/x/ar197/in/ac08v010/SM_Nku_1.zip vpm ac08vpm $r
done
echo DONE >> $O/series.log
