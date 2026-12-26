# STM32Scope: Full Design Document

**Board:** Rev 1.1 (26 December 2026), one schematic page and a 2-layer PCB  
**Module:** WeAct Studio STM32G474CEU6 **Long Type** V1.0 (Robu.in SKU `R191377`)  
**Status:** designed and simulated; not built or measured yet

New to the project? Read [`HOW_IT_WORKS.md`](HOW_IT_WORKS.md) first. This document holds the exact values.
What changed from the first schematic is in [`Rev1.1_Board_Changes.md`](Rev1.1_Board_Changes.md).
The codes M0 to M8 are block names from the first design; section 2 shows which box each one is.

---

## 1. Project Scope & Modular Upgrade Strategy

**Rev 1** is a single-channel oscilloscope and FFT spectrum analyzer built from parts already bought. The STM32 pins needed by a
possible **Rev 2** (second channel, function generator, frequency counter, Bode analyzer) are kept free, so the Rev 1 circuits can be reused.

### 1.1 Feature Matrix (Rev 1 Build vs. Rev 2 Upgrade)

| Subsystem | Rev 1 (V2.1 As-Purchased) | Rev 2 (Future Upgrade) | Upgrade Action Required |
|---|---|---|---|
| **Oscilloscope** | **1 Channel (`CH1`)**, 2.0 Msps, 12-bit | **2 Simultaneous Channels (`CH1` + `CH2`)** | Copy boxes 3 to 6; connect to `PC4`, `PC10`, `PC11`. |
| **Input Switching (M1)** | Manual rocker switches (2× `RLS-103-A3`) | 4× `G6K-2P-5VDC` relays + `ULN2003A` | Replace box 2; connect to reserved `PB3–PB6`. |
| **Negative Rail (M0)** | `LM2664M6` (40 mA, SOT-23-6) | `LM2662MX` (200 mA, SOIC-8) | Replace the chip in box 1 and use `47 µF` caps. |
| **Hardware Trigger (M7A)** | `MCP6561T-E/OT` (45 ns, RRIO) | Same (`MCP6561` or `TLV3201`) | None (already complete). |
| **FFT / Spectrum** | **Active** (1024–4096 pt CMSIS-DSP RFFT) | Same | None (pure firmware). |
| **Function Gen (M6)** | Deferred *(Basic test tone via `PA5` DAC)* | `AD9833` + 25 MHz Osc + `OPA1679` out | Add a new box on reserved `PB12/13/15`, `PA10`. |
| **Freq Counter (M7B)** | Deferred *(Firmware freq via Trigger/FFT)* | `74LVC14A` + `BAT54S` (1 Hz–20 MHz) | Add a new box on reserved `PA15` (`TIM2_ETR`). |
| **Bode Analyzer** | Deferred | Automated 10 Hz–200 kHz sweep | Enable in firmware/GUI once M6 + CH2 are populated. |

---

## 2. The Boxes on the Schematic

| Box | Old code | What it holds |
|---|---|---|
| 1 POWER | M0 | USB 5 V filter, `LM2664` for −5 V, 3.3 V reference filter, ground join `NT1` |
| 2 INPUT | M1 | BNC, `SW1` (AC/GND/DC), `SW2` (1:1 / 10:1), 10:1 divider |
| 3 PROTECT + BUFFER | M2 | 2× 4.7 kΩ, `BAV199W` clamp, `OPA1679` buffer |
| 4 GAIN | M3 | `OPA1679` amplifier, `CD74HCT4052` gain switch |
| 5 SHIFT | M4 | `OPA2350` level shifter, `OPA320` reference buffer |
| 6 FILTER | M5 | `OPA2350` 4th-order Sallen-Key filter, 47 Ω + 470 pF at the ADC pin |
| 7 TRIGGER | M7A | `MCP6561` comparator |
| 8 STM32 MODULE | M8 | Two 1×24 sockets for the WeAct module |

```text
BNC > SW1 AC/GND/DC > SW2 1:1/10:1 > 2x 4.7k + BAV199W > OPA1679 buffer > OPA1679 gain (4052)
                                                                                |
      PA1 (ADC1_IN2) < 47R + 470pF < OPA2350 4th-order filter < OPA2350 level shift (13k/10k)
                                                                                |
      PA8 (TIM1_CH1) < MCP6561 comparator < 10k ---------------- SHIFTED_SIGNAL-+
                             ^ PA4 (DAC1_OUT1) trigger level
```

---

## 3. Circuit Specifications & Recalculated Math (V2.1)

### 3.1 M0: Power Distribution & Negative Rail (`LM2664`)
* **Power nets:** `+5V_USB`, `+5V_CLEAN`, `-5V`, `+3.3V`, `+3.3V_REF`, `GND_ANALOG`, `GND_DIGITAL`. The two grounds meet only at `NT1`.
* **`+5V_CLEAN` filter:** $10\text{ }\mu\text{H}$ 1A inductor (`1142152`) + $22\text{ }\mu\text{F}$ 0805 MLCC (`GRM21BZ71A226ME15L`) + $100\text{ nF}$ bypass.
* **Negative rail (`-5V`):** `LM2664M6/NOPB` (SOT-23-6, 40 mA max, $R_{out} \approx 12\text{ }\Omega$) with **2× $10\text{ }\mu\text{F}$ 25V 1206 MLCC** (`CL31B106KAHNNNE`) as flying/reservoir caps, plus **$10\text{ }\mu\text{F}$ 16V DIP Tantalum** bulk output cap.
  * The shutdown pin (`SD`, pin 4) must be tied to `+5V_CLEAN`; ground turns the chip off.
  * Rev 1 `-5V` load (`OPA1679` + `CD74HCT4052`): $\approx 11\text{ mA}$.
  * Voltage droop: $\Delta V = 11\text{ mA} \times 12\text{ }\Omega = 0.132\text{ V} \implies V_- \approx -4.87\text{ V}$ from exactly 5.0 V.
  * On USB the module has a diode after its plug, so expect about +4.7 V and −4.5 V.
* **Overvoltage Shunt Clamps:** `BZX84-C5V6,215` (5.6 V, 250 mW, SOT-23) on `+5V_CLEAN` and `-5V` to absorb fault current.
* **3.3 V:** the 3.3 V chips (`U2`, `U3`, `U4`, `U7`) take `+3.3V` directly, with 4.7 µF (`C415`) and 100 nF at each chip. They draw about 22 mA.
* **`+3.3V_REF`:** `+3.3V` through 20 Ω (`R201`), with 0.47 µF + 100 nF. It feeds **only** the reference divider in box 5.

### 3.2 M1: Manual Input Coupling & 10:1 Attenuator
* **`SW1` (`RLS-103-A3`, ON-OFF-ON):** AC Coupling / GND (center-off) / DC Coupling.
  * *AC Coupling Cap:* 2× $0.47\text{ }\mu\text{F}$ in parallel ($0.94\text{ }\mu\text{F}$), **16 V maximum**. For more, fit a $1.0\text{ }\mu\text{F}$ 63 V film cap (`C303`) *instead of* them.
* **`SW2` (`RLS-103-A3`):** 1:1 Direct / 10:1 Attenuated.
* **10:1 Divider:** 6× $150\text{ k}\Omega$ 1% 600 mW axial resistors in series ($900\text{ k}\Omega$) + 1× $100\text{ k}\Omega$ 0.25W metal film shunt ($100\text{ k}\Omega$).
* **Frequency Compensation:** $15\text{ pF}$ 0805 C0G (`CC0805JRNPO9BN150`) across the $900\text{ k}\Omega$ arm (leave a parallel footprint for a $5\text{–}30\text{ pF}$ trimmer, `C305`), and $180\text{ pF}$ 0805 C0G (`MC0805N181J500CT`) across the $100\text{ k}\Omega$ shunt.
  * Without the trimmer, fast signals read low in 10:1 mode (calculated: 11 % at 10 kHz, 21 % at 100 kHz). About 4.4 pF extra makes it flat.
* **Real 10:1 ratio:** 10.27:1, because the 3.3 MΩ bias resistor sits in parallel with the 100 kΩ. The firmware and app use the real value.
* **Input resistance:** about 767 kΩ in 1:1 and 997 kΩ in 10:1.

### 3.3 M2: Overvoltage Protection & High-Z Buffer
* **Current Limiter:** 2× $4.7\text{ k}\Omega$ 1/8W axial resistors in series ($R_{total} = 9.4\text{ k}\Omega$, $0.25\text{ W}$ combined).
  * **Continuous 1:1 Rating:** $\pm 30\text{ V}$ max ($I_{fault} = 2.59\text{ mA}$, $P = 31.5\text{ mW}$ per resistor, 25% of rating). **Do not apply mains voltage (NO CAT rating).**
* **Clamp Diodes:** `BAV199W` (**SOT-323** package) clamping to `+5V_CLEAN` and `-5V`.
* **DC Bias Return (`R403`):** $3.3\text{ M}\Omega$ to `GND_ANALOG`.
* **Unity-Gain Buffer:** Channel A of **`OPA1679IPWR`** (Quad FET-input, $I_B = 10\text{ pA}$, 16 MHz GBW, TSSOP-14). Unused channels C & D must be wired as unity-gain followers with `+IN` tied to `GND_ANALOG`.

### 3.4 M3: Selectable Programmable Gain Amplifier (PGA)
* **Op-Amp:** Channel B of **`OPA1679IPWR`** (inverting, on `+5V_CLEAN` and `-5V`).
* **Analog Switch:** **`CD74HCT4052M96`** (SOIC-16, VCC = `+5V_CLEAN`, VEE = `-5V`, GND = `GND_ANALOG`).
* **Gain Resistors (1%):** $R_{in} = 10\text{ k}\Omega$; $R_f \in \{10\text{ k}\Omega\ (-1\times),\ 20\text{ k}\Omega\ (-2\times),\ 49.9\text{ k}\Omega\ (-4.99\times),\ 100\text{ k}\Omega\ (-10\times)\}$.
* **Full-Scale Input Ranges:**
  * 1:1 Mode: $\pm 2.0\text{ V}, \pm 1.0\text{ V}, \pm 0.4\text{ V}, \pm 0.2\text{ V}$
  * 10:1 Mode: $\pm 20.5\text{ V}, \pm 10.3\text{ V}, \pm 4.1\text{ V}, \pm 2.1\text{ V}$

### 3.5 M4: Level Shifter & Reference Buffer ($13\text{ k}\Omega$ Recalculation)
* **Reference Divider:** $R_8 = 49.9\text{ k}\Omega$ (0603), $R_9 = 20\text{ k}\Omega$ (axial) from `+3.3V_REF` $\implies V_1 = 0.9442\text{ V}$.
* **Reference Buffer:** **`OPA320AIDBVR`** (SOT-23-5, 20 MHz, 0.2 pA).
* **Summing Stage:** Channel B of `OPA2350EA` (single `+3.3V` supply) with $R_6 = 13.0\text{ k}\Omega$ (`MF25 13K`) and $R_7 = 10.0\text{ k}\Omega$:
  $$V_{ADC} = 1.6705\text{ V} - 0.76923 \cdot V_{PGA}$$
  * $V_{PGA} = +2.00\text{ V} \implies V_{ADC} = \mathbf{0.132\text{ V}}$ ($+132\text{ mV}$ margin above GND)
  * $V_{PGA} = 0.00\text{ V} \implies V_{ADC} = \mathbf{1.671\text{ V}}$ (Mid-scale DC zero)
  * $V_{PGA} = -2.00\text{ V} \implies V_{ADC} = \mathbf{3.209\text{ V}}$ ($-91\text{ mV}$ margin below 3.3 V)

### 3.6 M5: 4th-Order Sallen–Key Anti-Aliasing Filter & ADC Interface
* **Op-Amp:** **`OPA2350EA/250`** (Dual 38 MHz RRIO, MSOP-8, single `+3.3V` supply).
* **ADC Charge Reservoir:** $R_{10} = 47\text{ }\Omega$ (`583942`) + $C_5 = 470\text{ pF}$ C0G (`885012007038`) directly at `PA1` ($\tau = 22.1\text{ ns}$; settled to 12-bit within 12.5 ADC cycles at 56.67 MHz).
* **Filter Passive Options:**
  * **Option A (used on this board, $f_{-3\text{dB}} = 156\text{ kHz}$):**
    * Section 1: $R_1 = R_2 = 4.7\text{ k}\Omega$, $C_1 = 180\text{ pF}$, $C_2 = 180\text{ pF}$ ($f_{01} = 188.1\text{ kHz}, Q_1 = 0.500$).
    * Section 2: $R_3 = R_4 = 4.7\text{ k}\Omega$, $C_3 = 470\text{ pF}$, $C_4 = 90\text{ pF}$ (2× `180 pF` in series) ($f_{02} = 164.6\text{ kHz}, Q_2 = 1.143$).
    * Attenuation (simulated): $36.9\text{ dB}$ at $500\text{ kHz}$ and $60.6\text{ dB}$ at $1.0\text{ MHz}$, half of 1 MSa/s and 2 MSa/s.
  * **Option B (not used, $f_{-3\text{dB}} = 306\text{ kHz}$, needs 4 values not in stock):**
    * Section 1: $R = 1.00\text{ k}\Omega$, $C_1 = 560\text{ pF}$, $C_2 = 470\text{ pF}$.
    * Section 2: $R = 1.13\text{ k}\Omega$, $C_3 = 1.20\text{ nF}$, $C_4 = 180\text{ pF}$.

### 3.7 M7A: Hardware Trigger Comparator
* **IC:** **`MCP6561T-E/OT`** (SOT-23-5, 45 ns delay, RRIO, push-pull output, `+3.3V` supply).
* **Inputs:** `+IN` from post-M4 conditioned `CH1` via $10\text{ k}\Omega$; `-IN` from `PA4` (`DAC1_OUT1`).
* **Hysteresis:** $3.3\text{ M}\Omega$ (`MCF 0.5W 3M3`) from `OUT` to `+IN` ($\approx 10\text{ mV}$ hysteresis).
* **Output:** Directly to `PA8` (`TIM1_CH1`).

---

## 4. Frozen MCU Pin Allocation (Rev 1 Active + Rev 2 Reserved)

**Hard Invariants:** `PA11/PA12` = USB CDC; `PA13/PA14` = SWD; `PB0, PB1, PB10, PB11, PA6, PA7` = Onboard W25Q64 Flash (**NEVER CONNECT**).

| Pin | Header | Signal Name | Peripheral / AF | Rev 1 Status | Rev 2 Role |
|---|---|---|---|---|---|
| `PA1` | P2-18 | `SIGNAL_TO_STM32` | `ADC1_IN2` | **ACTIVE** | CH1 Scope Input |
| `PA4` | P2-15 | `TRIGGER_LEVEL` | `DAC1_OUT1` | **ACTIVE** | Trigger Threshold |
| `PA5` | P2-14 | `TEST_SIGNAL` | `DAC1_OUT2` | **ACTIVE** | Auto-Cal / Basic Test Tone |
| `PA8` | P1-10 | `TRIGGER_TO_STM32` | `TIM1_CH1` (AF6) | **ACTIVE** | Hardware Trigger Edge |
| `PA11/12` | P1-13/14 | `USB_DM` / `USB_DP` | `USB` (AF14) | **INVARIANT** | Native USB CDC |
| `PA13/14` | 4-pin SWD header | `SWDIO` / `SWCLK` | `SWD` (AF0) | **INVARIANT** | Debug / Flashing |
| `PB7` | P1-22 | `GAIN_SELECT_0` | `GPIO_Output` | **ACTIVE** | CH1 PGA Select Bit 0 |
| `PB9` | P1-23 | `GAIN_SELECT_1` | `GPIO_Output` | **ACTIVE** | CH1 PGA Select Bit 1 |
| `PC6 / PC13` | P1-9 / P2-21 | `LED_USER` / `KEY_USER` | `GPIO` | **ACTIVE** | Status LED / Button |
| `PC4` | P2-11 | `CH2_ADC_IN` | `ADC2_IN5` | *Reserved NC* | CH2 Scope Input |
| `PC10 / PC11` | P1-16/17 | `PGA_CH2_S0/S1` | `GPIO_Output` | *Reserved NC* | CH2 PGA Select |
| `PB3–PB6` | P1-18..21 | `RELAY_CH1/2_*` | `GPIO_Output` | *Reserved NC* | Input Relays (ULN2003A) |
| `PB12/13/15` | P1-5/6/8 | `AD9833_CS/SCK/DATA` | `SPI2` (AF5) | *Reserved NC* | AD9833 DDS |
| `PA10` | P1-12 | `GEN_OUT_ENABLE` | `GPIO_Output` | *Reserved NC* | Generator Mute |
| `PA15` | P1-15 | `FREQ_CNT_IN` | `TIM2_ETR` (AF1) | *Reserved NC* | 20 MHz Freq Counter |

---

## 5. Firmware Architecture & USB CDC SCPI Protocol

### 5.1 Acquisition Pipeline (170 MHz Core)
* **Timebase (`TIM8`):** Generates `TRGO` at programmable sample rates up to **2.0 Msps** (85 ticks @ 170 MHz).
* **ADC1 + DMA1 Ch1:** 12-bit, one conversion of `PA1` (`ADC1_IN2`) per timer tick, 12.5-cycle sampling at a 56.67 MHz ADC clock, circular buffer of 8192 samples (16 KiB).
* **Trigger (`TIM1_CH1` on `PA8`):** Captures the time of the edge. The firmware turns it into a sample number, corrects for its own delay and for the filter's 2.56 µs delay, then cuts out the samples before and after it.
* **DSP:** CMSIS-DSP `arm_rfft_fast_f32` (1024–4096 points, Hann window) for on-board or host-assisted spectrum analysis.

### 5.2 USB CDC SCPI Command Set (Rev 1 Subset, Rev 2 Compatible)
* `*IDN?` $\to$ `STM32SCOPE,STM32G474,V2.1,FW1.0`
* `ACQ:START` | `ACQ:STOP`
* `ACQ:RATE <HZ>` (`1000` to `2000000`)
* `CH1:GAIN <1|2|5|10>` (sets `PB7`/`PB9`)
* `TRIG:LEVEL <VOLTS>` (sets `DAC1_OUT1` on `PA4`, 0.13 V – 3.21 V)
* `TRIG:SLOPE <RISING|FALLING>`
* `TRIG:MODE <AUTO|NORMAL|SINGLE>`
* `WAVE:GET? CH1` $\to$ Binary block `#48192<8192 bytes little-endian uint16><CRC16>`
* `CAL:DAC <VOLTS>` (optional test tone / DC calibration output on `PA5`)

---

## 6. As-Purchased BOM & Exact PCB Footprints

| RefDes | Part Number | SKU | Qty | Exact Footprint | Block |
|---|---|---|---|---|---|
| `P1, P2` | WeAct STM32G474CEU6 Long Type V1.0 | `R191377` | 1 | two 1×24 2.54 mm sockets, 15.24 mm apart | M8 |
| `U1` | `OPA1679IPWR` (Quad Audio Op-Amp) | `R225939` | 1 | **TSSOP-14** | M2/M3 |
| `U2, U3` | `OPA2350EA/250` (Dual 38 MHz RRIO) | `R201961` | 2 | **MSOP-8** | M4/M5 |
| `U4` | `OPA320AIDBVR` (Single 20 MHz 0.2 pA) | `R239374` | 1 | **SOT-23-5** | M4 ($V_{ref}$) |
| `U5` | `MCP6022T-E/ST` (Dual 10 MHz RRIO) | `R194770` | 1 | **TSSOP-8** | Spare / Aux |
| `U6` | `CD74HCT4052M96` (Dual 4:1 Mux) | `1090335` | 1 | **SOIC-16** | M3 |
| `U7` | `MCP6561T-E/OT` (45 ns Comparator) | `R111045` | 1 | **SOT-23-5** | M7A |
| `U8` | `LM2664M6/NOPB` (Charge Pump Inverter) | `R213484` | 2 | **SOT-23-6** | M0 (+1 spare) |
| `D401` | `BAV199W` (Dual Series Clamp) | `R193070` | 10 | **SOT-323** | M2 |
| `DZ1, DZ2` | `BZX84-C5V6,215` (5.6V Zener) | `R155482` | 10 | **SOT-23** | M0 |
| `SW1, SW2` | `RLS-103-A3` (ON-OFF-ON Rocker) | `R133072` | 2 | Panel / 3-Pin THT | M1 |
| `L201` | `10 uH 1A` Inductor | `1142152` | 1 | Radial 6×8 mm | M0 |
| `C_BYP` | `100 nF` 50V X7R (`TCC0402X7R104J500AT`) | `R148998` | 50 | **0402** | Global |
| `C_AC` | `0.47 uF` 16V (`MC0603X474K160CT`) | `1547240` | 10 | **0603** | M1/M0 |
| `C_CP` | `10 uF` 25V (`CL31B106KAHNNNE`) | `1544920` | 2 | **1206** | M0 |
| `C_PI` | `22 uF` 10V (`GRM21BZ71A226ME15L`) | `R233496` | 1 | **0805** | M0 |
| `C415` | `4.7 uF` 50V X5R (`0805X475K500NT`) | `R136796` | 10 | **0805** | M0 |
| `C_BULK` | `10 uF` 16V Tantalum DIP | `1089857` | 1 | Radial THT | M0 |
| `C_10N` | `10 nF` 50V C0G (`GRM3195C1H103JA01D`) | `R180184` | 5 | **1206** | Bypass/Filter |
| `C_470P` | `470 pF` 25V C0G (`885012007038`) | `R120704` | 10 | **0805** | M5 |
| `C_180P` | `180 pF` 50V C0G (`MC0805N181J500CT`) | `R109498` | 10 | **0805** | M1/M5 |
| `C_15P` | `15 pF` 50V C0G (`CC0805JRNPO9BN150`) | `R109768` | 10 | **0805** | M1 |
| `R_150K` | `150 kΩ` 1% 600 mW (`MF0207FTE52-150K`) | `R203021` | 10 | Axial THT | M1 |
| `R_100K` | `100 kΩ` 0.25W Metal Film | `582231` | 25 | Axial THT | M1/M3 |
| `R_49K9` | `49.9 kΩ` 1% (`ERJ3EKF4992V`) | `R251719` | 11 | **0603** | M3/M4 |
| `R_20K` | `20 kΩ` 1% 250 mW (`MF25 20K`) | `R225310` | 10 | Axial THT | M3/M4 |
| `R_13K` | `13 kΩ` 1% 250 mW (`MF25 13K`) | `R225181` | 10 | Axial THT | M4 |
| `R_10K` | `10 kΩ` 1% 250 mW (`MFR-25FRF52-10K`) | `R227457` | 10 | Axial THT | M3/M4/M7A |
| `R_4K7` | `4.7 kΩ` 1/8W Through-Hole | `662913` | 50 | Axial THT | M2/M5 |
| `R_3M3` | `3.3 MΩ` 5% 500 mW (`MCF 0.5W 3M3`) | `R225860` | 10 | Axial THT | M2/M7A |
| `R_300/270` | `300 Ω` / `270 Ω` 1% 250 mW | `R225224/72` | 10 ea | Axial THT | Spare/Tuning |
| `R_47` | `47 Ω` 0.25W Metal Film | `583942` | 30 | Axial THT | M5 |
| `R_20` | `20 Ω` 1% 250 mW (`MCMF0W4FF200JA50`) | `R225275` | 10 | Axial THT | M0 (`+3.3V_REF`) |

**External Mechanicals Needed Before Soldering:** 1× BNC Female connector, 2× 1×24-pin 2.54 mm female headers, optional 1× `1.0 µF` 63V film cap, optional 1× `5–30 pF` trimmer cap.

---

## 7. PCB and Bring-Up

* 100 × 100 mm, 2 layers. BNC on the left, module on the right with USB at the bottom edge, power along the bottom near the USB end.
* The reasons are in [`Rev1.1_Board_Changes.md`](Rev1.1_Board_Changes.md).
* Assembly and first power-up, step by step: [`pcb_layout_checklist.md`](../hardware/bom/pcb_layout_checklist.md).
