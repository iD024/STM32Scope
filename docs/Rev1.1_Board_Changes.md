# Rev 1.1: one-page schematic and PCB

Built only from the parts already bought, plus a BNC connector and two 1x24 female sockets.

## Faults fixed (the old five sheets would not have worked)

| # | Old design | What would have happened | Now |
|---|---|---|---|
| 1 | Module power pins were guessed | 5V went into the 3.3V parts, the 5V wire went to ground | Real pins of the WeAct **Long Type**: 5V = P1-3/4, 3.3V = P2-3/4/23, G = 1/2/24 |
| 2 | PA1, PA4, PA5, PB9 on the wrong socket pins | No signal, no trigger, gain 5x/10x not selectable | P2-18, P2-15, P2-14, P1-23 |
| 3 | LM2664 pin 4 (SD) tied to ground | Chip switched off, no -5V | Tied to +5V (TI datasheet SNVS005E) |
| 4 | All 3.3V chips fed through 20 ohm R201 | About 22 mA x 20 ohm = 0.45 V lost, signal clipped | Chips take 3.3V directly with a 4.7uF (C415). R201 feeds only the reference |
| 5 | Trimmer footprint did not exist in KiCad | PCB could not be made | Generic 5 mm two-pin footprint (part is optional) |

## Decisions

- One A2 page with numbered boxes; labels say what the wire does. The page has a table of new and old names.
- 100 x 100 mm, 2 layers, 1.6 mm, tracks 0.25 mm (power 0.5 mm; 0.2 mm next to small chip pins), holes 0.3 mm. Any low-cost factory can make it.
- Module on the right with USB at the bottom edge, BNC on the left, power along the bottom beside the USB end (short 5V path, far from
  the sensitive input).
- Ground copper on both sides. Analog and digital ground meet only at NT1, next to the module's ground pins.
- Sensitive tracks (input, pump, STM32 input) are fixed by hand in `gen_pcb.py`; Freerouting 2.6.0 did the rest.

## Limits

- **AC mode: 16V maximum**, because C301/C302 are 16V parts. Fit C303 (1uF, 63V film) *instead of* them for more. DC mode: 30V. Never mains.
- The module has a diode after its USB plug, so +5V_CLEAN is about 4.7V and -5V about -4.5V. That is normal.
- Nothing has been measured on real hardware yet.
