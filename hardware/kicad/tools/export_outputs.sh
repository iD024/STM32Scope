#!/bin/sh
# Make the files for the PCB factory, the PDFs and the pictures.  Usage: tools/export_outputs.sh
set -eu
cd "$(dirname "$0")/.."
OUT=../fabrication; TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
mkdir -p "$OUT"
python3 tools/check_design.py            # never export a board that fails the checks
P=STM32Scope.kicad_pcb
( kicad-cli pcb export gerbers -l F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts --subtract-soldermask -o "$TMP/" $P >/dev/null
  kicad-cli pcb export drill --format excellon --excellon-separate-th -o "$TMP/" $P >/dev/null
  python3 -c "import sys,zipfile,pathlib as p
z=zipfile.ZipFile(sys.argv[2],'w',zipfile.ZIP_DEFLATED)
[z.write(f,f.name) for f in sorted(p.Path(sys.argv[1]).iterdir())]; z.close()" "$TMP" "$OUT/STM32Scope_gerbers.zip" ) &
kicad-cli sch export pdf -o "$OUT/STM32Scope_schematic.pdf" STM32Scope.kicad_sch >/dev/null &
kicad-cli pcb export pdf --mode-single --drill-shape-opt 2 --black-and-white -l F.Fab,F.Silkscreen,F.Mask,Edge.Cuts -o "$OUT/STM32Scope_board_print_1to1.pdf" $P >/dev/null &
kicad-cli pcb render --side top -w 1600 --height 1600 --zoom 0.9 -o "$OUT/board_top.png" $P >/dev/null &
kicad-cli pcb render --side bottom -w 1600 --height 1600 --zoom 0.9 -o "$OUT/board_bottom.png" $P >/dev/null &
kicad-cli pcb render --rotate "-45,0,30" --perspective -w 1800 --height 1300 --zoom 0.7 -o "$OUT/board_3d.png" $P >/dev/null &
wait
ls -l "$OUT"
