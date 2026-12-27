#!/bin/bash
# burst.sh KIND SEED CELLS FRAMES THICK GAMMA: simulates one burst and bakes its pictures into bursts/KIND-SEED-THIN.npz, three
# thicknesses of smoke, and KIND-SEED.png to look at. KIND is one of sim.py's, or spout, the sea's column, which throw.py throws.
cd "$(dirname "$0")"; kind=$1 seed=$2 thick=$5; work=$(mktemp -d); mkdir -p bursts
if [ "$kind" = spout ]; then python3 throw.py "$seed" "$4" "$work"; lit="1 0.9 1"
else blender --background --python sim.py -- "$kind" "$seed" "$3" "$4" "$work" 2>&1 | grep -vE "^Fra|^$|Blender 5|WARN" | tail -8; lit="1.5 0.1 $6"; fi
for thin in 0.6 1 1.7; do python3 bake.py "$work" "$kind-$seed" "bursts/$kind-$seed-$thin.npz" "$(python3 -c "print($thick*$thin)")" $lit & done
python3 bake.py "$work" "$kind-$seed" "bursts/$kind-$seed.png" "$thick" $lit & wait
