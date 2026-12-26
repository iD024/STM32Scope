# STM32Scope Rev 1.1: Assembly and Bring-Up Checklist

Companion to `bom_rev1_purchased.csv` and the schematic in `../kicad/`.
Spec: `docs/LIC_Project_Master_Current_Design.md` section 6.

---

## 0. Check before you order (10 minutes)

Print `../fabrication/STM32Scope_board_print_1to1.pdf` at **100 %** (not "fit to page"). The board outline must measure 100 mm.

| # | Check |
|---|---|
| 0.1 | **BNC:** push your real connector's pins through the print. The footprint is Amphenol B6252HB-NPP3G-50. Cheap BNCs often differ. |
| 0.2 | **STM32 module:** pins must land on both socket rows (15.24 mm apart), USB at the bottom edge. |
| 0.3 | **L201 and C206:** legs 4 mm and 2.5 mm apart. |
| 0.4 | **Switches:** SW1 and SW2 are 3-pin headers for wires. Find the middle (common) terminal with a multimeter; it goes to `MID`. |

Factory settings: 2 layers, 100 x 100 mm, 1.6 mm, 1 oz copper, any colour. Upload `../fabrication/STM32Scope_gerbers.zip`.

## 1-3. Layout

Done in `STM32Scope.kicad_pcb`; decisions are in `docs/Rev1.1_Board_Changes.md`.

## 4. Package & assembly warnings

| Package | Parts | Warning |
|---|---|---|
| **SOT-323** (2.0 × 1.25 mm, 0.65 mm pitch) | D401 BAV199W | Smallest part on the board. Use fine tip + flux; verify pin 1 orientation with a loupe. |
| **SOT-23-6** | U8 LM2664M6 | Pin 1 dot is tiny; wrong orientation reverses V+/GND and destroys the part. |
| **TSSOP-14** (0.65 mm) | U1 OPA1679IPWR | Drag-solder + wick; check for bridges between pins 4/5 and 10/11 (supply pins next to inputs). |
| **MSOP-8** (0.65 mm) | U2, U3 OPA2350EA | Same technique as TSSOP. |
| **SOT-23-5** | U4 OPA320, U7 MCP6561 | Identical packages; do not swap them. |
| **SOIC-16** | U6 CD74HCT4052M96 | Easiest IC, solder it first to warm up. |
| **0402** | all 100 nF bypass caps | Use 0402 pads with thermal relief; tweezers + flux. |
| **Axial THT** | all purchased leaded resistors | Footprints sized per body: DIN0204 (4.7 k 1/8 W), DIN0207 (0.25/0.6 W), DIN0309 (3.3 M 0.5 W). |

Suggested assembly order: U6 → U1 → U2/U3 → U4/U7 → U8 → D401/DZ1/DZ2 → 0402/0603/0805/1206 → THT resistors → L201, C206 → sockets → switches/BNC.

## 5. Bring-up (V2.1 §7, extended)

Do each step **without the core board plugged in** until step 4.

1. **Visual / continuity:** no shorts between +5V_CLEAN, -5V, +3.3V and ground. Check C206 polarity.
2. **Power only:** feed 5 V into P1-3 (`5V`), ground on P1-1 (`G`), from a current-limited bench supply (100 mA limit).
   - `+5V_CLEAN` = the voltage you feed in (about 4.7 V later, on USB)
   - `-5V` = about 0.1 to 0.2 V closer to zero than `+5V_CLEAN`
   - `+3.3V_REF` = 3.30 V ± 1 % (feed 3.3 V into P2-3 for this test)
   - Current: about 12 mA from 5 V and about 22 mA from 3.3 V.
3. **DC chain:** short the BNC, SW1 = DC, SW2 = 1:1. Without the core board the 4052 select inputs float, so jumper `PB7` and `PB9` (P1-22 / P1-23) to ground (= 1× gain).
   - `SHIFT_REF` (U4 pin 1) ≈ 0.944 V
   - `BUFFERED_SIGNAL` (U1 pin 1) ≈ 0 V, `AMPLIFIED_SIGNAL` (U1 pin 7) ≈ 0 V
   - `SIGNAL_TO_STM32` (PA1, P2-18) ≈ **1.67 V**
4. **Flash firmware** (`firmware/`, ST-LINK on the core board's SWD header), plug in the core board, connect USB.
   - `python software/main.py --list-ports` shows the VCP; `*IDN?` → `STM32SCOPE,STM32G474,V2.1,FW1.0`.
5. **Offset calibration:** BNC shorted → `CAL:ZERO` for each `CH1:GAIN 1|2|5|10`.
6. **Trigger:** sweep `TRIG:LEVEL 0.2` … `3.1` with a 1 kHz sine applied; PA8 must show clean 0 / 3.3 V edges, and frames report `TRIGD=1` in `WAVE:PRE?`.
7. **Loopback self-test:** link TP101 (PA5) to the BNC, `CAL:TONE 1000` → the GUI shows a 1 kHz, ~2 Vpp sine; `CAL:DAC 2.5` → +2.5 V DC.
8. **2.0 Msps capture:** `ACQ:RATE 2000000`, signal generator 100 kHz sine → FFT peak at 100 kHz, harmonics > 50 dB down.
9. **Filter response:** sweep 10 kHz … 1 MHz at 1 Vpp; −3 dB should fall around **156 kHz** (Option A), ≥ 60 dB down at 1 MHz.
10. **10:1 range:** SW2 = 10:1, set the GUI to 10:1 and adjust C305 for a flat 1 kHz square wave. Without C305, fast signals read low (calculated: 11 % at 10 kHz, 21 % at 100 kHz).

## 6. Design-review notes found while building this repository

- **Option A filter corner is 156 kHz, not 165 kHz.** 165 kHz is f₀ of section 2; the cascade −3 dB point is lower (`simulations/filter_sim.py`). Stop-band claims (> 30 dB @ 500 kHz, > 45 dB @ 1 MHz) hold with margin (36.9 dB / 60.6 dB).
- **10:1 ratio is 10.27:1, not 10:1.** The DC bias resistor (R403, 3.3 MΩ) is permanently in parallel with the 100 kΩ shunt. The firmware/GUI use the real factor; the trimmer handles the compensation shift. (A 1.0 MΩ bias resistor would make the error 9 %, which is why 3.3 MΩ is used.)
- **1:1 input impedance is ≈ 767 kΩ** (1 MΩ divider ∥ 3.3 MΩ bias), not 1 MΩ. A normal 10× probe expects 1 MΩ, so it would divide by about 12.7 instead of 10. Its trimmer cannot fix that; use a 1× probe or a plain cable.
- **ADC clock is 56.67 MHz, not 60 MHz** (60 MHz is unreachable from the 8 MHz HSE / 340 MHz VCO plan that gives 170 MHz SYSCLK). 12.5-cycle sampling still settles to 10 τ, and the ADC still reaches 2.27 Msps.
- **DAC buffer linearity:** STM32G4 DAC1 with output buffer is linear from ≈ 0.2 V to VREF − 0.2 V, so trigger levels in the outer 0.13–0.2 V / 3.1–3.21 V band are approximate.
- **Trigger timing skew:** the comparator taps the signal before the anti-aliasing filter, so it fires ≈ 2.56 µs before the ADC sees the edge. The firmware compensates (`SCOPE_AAF_GROUP_DELAY_NS`).
- **Tolerance headroom:** with all-1 % resistors the worst case `V_ADC(−2 V)` reaches 3.273 V (27 mV from the rail). Firmware `CAL:ZERO` absorbs the offset part; do not exceed ±2 V at the PGA output.
- **C204/C205 use both purchased 10 µF 1206 parts** — there is no spare. Order two more if you want margin.
