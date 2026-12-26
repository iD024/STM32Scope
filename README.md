# STM32Scope

A one-channel USB oscilloscope and spectrum analyzer that I designed around an STM32G474: analog front end, PCB, firmware and PC app.

![3D view of the STM32Scope board](hardware/fabrication/board_3d.png)

**Status: designed and simulated. The board has not been built yet, so nothing here is measured on real hardware.**

![The PC app in demo mode, showing a 5 kHz square wave and its spectrum](docs/images/app_demo.png)

*The PC app in demo mode. The signal is computer-made; no hardware is connected.*

**Look closer:** [how it works, in plain words](docs/HOW_IT_WORKS.md) ·
[schematic (PDF, one page)](hardware/fabrication/STM32Scope_schematic.pdf) ·
[full design document](docs/LIC_Project_Master_Current_Design.md)

> **Safety:** 30 V maximum (16 V in AC mode). Never connect it to mains.

## What it can do

| | Value | How I know |
|---|---|---|
| Sampling | 12-bit, 1 kSa/s to 2 MSa/s, 4096 samples per picture | Designed (timing calculated) |
| Bandwidth | 156 kHz (−3 dB) | Simulated |
| Unwanted signals at 1 MHz | about 1000 times smaller (60.6 dB) | Simulated |
| Input ranges, 1:1 | ±2 V, ±1 V, ±0.4 V, ±0.2 V | Simulated |
| Input ranges, 10:1 | ±20.5 V, ±10.3 V, ±4.1 V, ±2.1 V | Simulated |
| Trigger | Comparator chip; rising or falling; AUTO, NORMAL, SINGLE | Designed |
| Spectrum (FFT) | 1024 to 4096 points | PC version tested on a PC |
| USB link | Text commands, data checked with a CRC-16 | Tested on a PC, not over a real cable |

**Designed** = worked out, not tested. **Simulated** = checked by the scripts in `simulations/`.
**Measured** will be added once the board is running.

## How the signal travels

```text
 Probe
   │
 2 INPUT      AC / GND / DC switch, 1:1 / 10:1 switch
   │
 3 PROTECT    two resistors and a clamp stop too-high voltage; a buffer copies the signal
   │
 4 GAIN       makes it 1x, 2x, 5x or 10x bigger (the STM32 chooses)
   │
 5 SHIFT      moves it into 0 to 3.3 V, the only range the STM32 can measure
   ├──────►  7 TRIGGER   a comparator tells the STM32 when the signal crosses a level
 6 FILTER     removes signals too fast to sample correctly
   │
 8 STM32      a timer starts each sample, DMA stores it, USB sends it
   │
 PC app       draws the wave and its spectrum

 1 POWER      cleans the 5 V from USB and makes −5 V and a quiet 3.3 V reference
```

The numbers match the boxes on the schematic and the labels on the board.

## Try it now, without hardware

Needs Python 3.10 or newer.

```bash
cd software
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py --demo
python main.py --demo --waveform square --freq 5000    # sine|square|triangle|noisy|am|pulse
```

Demo mode replaces the board with a software copy that sends the same kind of bytes, so the app's reading, checking and drawing
code really runs. It copies the gain, shift, clipping and trigger, but **not** the 156 kHz filter.

## Problems found and fixed

Checking the first schematic against the datasheets and the real module showed it would not have worked:

| Problem | What would have happened | Fix |
|---|---|---|
| Power pins of the STM32 module were guessed | 5 V into 3.3 V parts | Used the real pinout of my module |
| Four signals were on the wrong socket pins | No signal and no trigger | Corrected, and now checked by a script |
| The −5 V chip's shutdown pin was tied to ground | Chip always off, no −5 V | Tied to +5 V, as the datasheet says |
| All 3.3 V chips were fed through a 20 Ω resistor | About 0.45 V lost, signal cut off | Direct feed; the resistor now supplies only the reference |
| One part had no valid footprint | The PCB could not be made | Replaced with a standard one |

Details: [Rev1.1_Board_Changes.md](docs/Rev1.1_Board_Changes.md).

## Known limits

- In 10:1 mode, fast signals read too low (calculated: 11 % at 10 kHz, 21 % at 100 kHz) unless the optional trimmer C305 is fitted and adjusted.
- In 1:1 mode the input is about 767 kΩ, not the usual 1 MΩ. A normal 10x probe would divide by about 12.7, so use a 1x probe or a plain cable.
- The filter does not change with the sample rate. Below about 500 kSa/s, fast signals can still show up as false slow ones.

## What has been checked

| Part | Result |
|---|---|
| Schematic and PCB | Script checks electrical rules, layout rules, every connection, the chip pins against datasheets, and the module fit |
| Filter and level-shift math | All simulation checks pass |
| PC app | 13 tests pass on Python 3.12 and 3.13 |
| Firmware command parser and CRC | Tests pass on a PC |
| Rest of the firmware | Compiles for the STM32's processor with no warnings (clang). **Not yet built with the real ARM toolchain or run on a board** |
| Hardware | Not built yet |

Run the checks yourself:

```bash
python simulations/filter_sim.py
python simulations/level_shifter_check.py
python -m pytest software/tests
make -C firmware/tests
python3 hardware/kicad/tools/check_design.py            # needs KiCad 10
```

## Next steps

1. Print the board 1:1 and check that the real parts fit
2. Build the firmware with the ARM toolchain
3. Order and solder the PCB
4. Power it up step by step with the [bring-up checklist](hardware/bom/pcb_layout_checklist.md)
5. Measure the filter and compare it with the simulation

Ideas for a second version (two channels, signal generator, frequency counter) are in the
[design document](docs/LIC_Project_Master_Current_Design.md).

## What is in each folder

| Folder | Contents |
|---|---|
| `docs/` | How it works, full design, board changes |
| `hardware/kicad/` | KiCad 10 schematic and PCB, and the scripts that draw and check them |
| `hardware/fabrication/` | Files for the PCB factory, PDFs, pictures |
| `hardware/bom/` | Parts list, assembly and bring-up checklist |
| `firmware/` | C code for the STM32G474 |
| `software/` | Python app (PySide6, pyqtgraph) |
| `simulations/` | Filter and level-shift checks |

<details>
<summary><b>Build the firmware</b></summary>

Needs the [Arm GNU Toolchain](https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads) (12 or newer) and CMake 3.20 or newer.

```bash
cd firmware
./scripts/fetch_drivers.sh                 # downloads the ST and ARM libraries, fixed versions
cmake -B build -DCMAKE_TOOLCHAIN_FILE=cmake/arm-none-eabi.cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
cmake --build build --target flash         # needs an ST-LINK
```

Then run `python main.py` in `software/`. It finds the board by itself, or use `--port COM5`.
Set **SW2 atten.** in the app to match the real switch.

</details>

<details>
<summary><b>Change the board</b></summary>

Open `hardware/kicad/STM32Scope.kicad_pro` in KiCad 10. The first version was drawn by `gen_schematics.py` and `gen_pcb.py`.
**Running those scripts again replaces any edits made by hand in KiCad.**

`hardware/kicad/tools/export_outputs.sh` checks the design, then writes the factory files. It stops if a check fails.

</details>

<details>
<summary><b>USB commands</b></summary>

| Command | What it does |
|---|---|
| `*IDN?` | Returns `STM32SCOPE,STM32G474,V2.1,FW1.0` |
| `*RST`, `*CLS`, `*OPC?`, `SYST:ERR?` | Reset, clear errors, done?, read errors |
| `ACQ:START`, `ACQ:STOP`, `ACQ:STATE?` | Run and stop |
| `ACQ:RATE <Hz>`, `ACQ:RATE?` | Sample rate, 1 k to 2 M (`500k` and `2MHz` also work) |
| `CH1:GAIN <1\|2\|5\|10>` | Gain |
| `TRIG:LEVEL <V>` | Trigger level at the comparator, 0.13 to 3.21 V |
| `TRIG:SLOPE <RISING\|FALLING>` | Trigger direction |
| `TRIG:MODE <AUTO\|NORMAL\|SINGLE>` | Trigger mode |
| `TRIG:POS <0-100>`, `TRIG:FORCE` | How much to show before the trigger (%), trigger now |
| `WAVE:PRE?` | Settings of the next picture: rate, gain, scaling |
| `WAVE:GET? CH1` | `#48192` + 4096 samples (uint16, low byte first) + CRC-16 + newline |
| `FFT:SIZE <1024\|2048\|4096>`, `FFT:GET? CH1` | Spectrum calculated on the STM32 |
| `MEAS? CH1` | Peak-to-peak, RMS, mean, min, max, frequency |
| `CAL:ZERO` | Store the current average as 0 V |
| `CAL:DAC <V>`, `CAL:TONE <Hz\|OFF>` | Test voltage or sine wave on PA5 |
| `CH2:*` | Returns `-241,"Hardware missing"` (kept for a second version) |

Volts at the input = `(code − MID) × VPC × attenuation`.

</details>

## Who did what

**My work:** I designed the circuit and drew the original schematic. The first plan was bigger (two channels, a signal generator and a
frequency counter). I scaled it down to one channel that I could build with the parts I had.

**AI help:** I used an AI assistant (Claude Code) to make the PCB, redraw my schematic on one page, check it against the datasheets
(which found the problems listed above), and write these documents.

## License

MIT, see [LICENSE](LICENSE). Libraries downloaded into `firmware/third_party/` keep their own licenses.
