# How STM32Scope works

This guide explains the whole project in eight short sessions. Do one at a time:

1. Read the session with the [schematic](../hardware/fabrication/STM32Scope_schematic.pdf) open next to it.
2. Answer the questions **out loud** before you open the answers.
3. Move on when you can explain it without looking.

The numbers come from the simulations, the datasheets and the code. **None of them is measured on real hardware yet.**

| Session | Topic | The question you must be able to answer |
|---|---|---|
| [1](#1-the-whole-path) | The whole path | What happens between the probe and the PC screen? |
| [2](#2-input-and-protection) | Input and protection | What happens if someone connects 30 V? |
| [3](#3-gain-and-shift) | Gain and shift | Why does 0 V at the probe become 1.67 V at the STM32? |
| [4](#4-the-filter) | Filter | What is aliasing, and why 156 kHz? |
| [5](#5-power-and-pcb) | Power and PCB | How is −5 V made from +5 V? |
| [6](#6-sampling) | Sampling | Why a timer and DMA instead of a loop? |
| [7](#7-the-trigger) | Trigger | Why a comparator chip instead of software? |
| [8](#8-usb-and-the-pc-app) | USB and PC app | How does the PC know the data is not damaged? |

---

## 1. The whole path

An oscilloscope draws voltage against time. The STM32 can measure voltage, but only from 0 to 3.3 V. Real signals can be negative, too
big, too small or too fast. So most of the board has one job: **turn the probe signal into something the STM32 can measure safely.**

Follow a signal of +1 V, with SW1 on DC, SW2 on 1:1 and gain 1x:

| Step | Box | Wire name | Voltage |
|---|---|---|---|
| Probe | 2 | `PROBE_IN` | +1.00 V |
| After protection and buffer | 3 | `BUFFERED_SIGNAL` | +1.00 V |
| After the gain stage (it flips the sign) | 4 | `AMPLIFIED_SIGNAL` | −1.00 V |
| After the shift stage (it flips the sign back) | 5 | `SHIFTED_SIGNAL` | about 2.44 V |
| After the filter | 6 | `SIGNAL_TO_STM32` | about 2.44 V |

The STM32 turns 2.44 V into a number near 3030 (out of 4095). The PC app does the math backwards and shows +1 V.

**Look at:** the whole schematic page, then `software/main.py --demo`.

<details><summary><b>Q: Explain your project in 30 seconds.</b></summary>

It is a one-channel USB oscilloscope. An analog front end protects the input, sets the gain, moves the signal into 0 to 3.3 V and
filters it. An STM32G474 samples it at up to 2 million samples per second. A comparator finds the trigger point, and a Python app draws
the wave and its spectrum. It is designed and simulated; building and measuring the board is the next step.
</details>

<details><summary><b>Q: Why not connect the probe straight to the STM32?</b></summary>

The STM32 pin only accepts about 0 to 3.3 V. Negative voltages could damage it, small signals would use only a few of the 4096 steps, and
fast signals would show up as false slow ones.
</details>

---

## 2. Input and protection

**SW1** picks how the signal enters:

- **DC:** straight through.
- **AC:** through two capacitors. They block a steady voltage and pass changes, so you can see small ripple on top of a big DC voltage.
  They are 16 V parts, so AC mode is limited to 16 V.
- **GND (middle):** the switch is open, and resistors pull the input to 0 V. The probe is disconnected, not shorted.

**SW2** picks 1:1 or 10:1. In 10:1 the signal passes through 900 kΩ (six 150 kΩ resistors) into 100 kΩ, so only about a tenth is left.
The real ratio is **10.27**, because the 3.3 MΩ resistor R403 sits in parallel with the 100 kΩ. The app uses 10.27.

**Protection** is two parts working together:

- R401 + R402 (9.4 kΩ) limit the **current**.
- D401 (two diodes) limits the **voltage**. If the wire goes above +5 V or below −5 V, a diode opens and sends the current into the supply.

With 30 V in 1:1 mode the wire is held near 5.3 V, so the current is (30 − 5.3) / 9.4 kΩ ≈ **2.6 mA**, and each resistor heats by about
32 mW. They are rated for 125 mW.

**The buffer** (U1, part A) copies the voltage without loading it. Its input takes almost no current, so it does not disturb the
high-value resistors before it.

**Look at:** boxes 2 and 3, and `simulations/level_shifter_check.py`.

<details><summary><b>Q: What happens if I connect 30 V?</b></summary>

In 1:1 mode the clamp diode opens and holds the wire near 5.3 V. The 9.4 kΩ limits the current to about 2.6 mA, so nothing burns. The
screen shows a flat, cut-off line. In 10:1 mode the buffer sees only about 2.9 V. That is safe, but it is still outside the ±20.5 V range.
</details>

<details><summary><b>Q: Why is mains not allowed, even in 10:1 mode?</b></summary>

Mains peaks are far above 30 V, and the parts and board spacing are not rated for them. The board's ground is also connected to
the PC through USB, so a mistake could put mains on the PC or on a person.
</details>

<details><summary><b>Q: Why are the resistors needed? Are the diodes not enough?</b></summary>

Diodes alone would let a very large current flow and burn. The resistors set the current; the diodes only decide where it goes.
</details>

<details><summary><b>Q: Why is there a small capacitor across the 900 kΩ?</b></summary>

The 100 kΩ side has 180 pF across it. For fast signals the capacitors do the dividing, not the resistors. Both must give the same ratio.
With 15 pF the capacitors divide by 13 instead of 10.27, so fast signals read about 21 % low. The optional trimmer C305 adds
the missing 4 to 5 pF.
</details>

---

## 3. Gain and shift

**Gain (box 4).** An op-amp amplifies by −Rf / 10 kΩ. U6, an electronic switch, picks which Rf is used:

| Rf | Gain | Range in 1:1 | One ADC step |
|---|---|---|---|
| 10 kΩ | 1x | ±2 V | 1.05 mV |
| 20 kΩ | 2x | ±1 V | 0.52 mV |
| 49.9 kΩ | 5x | ±0.4 V | 0.21 mV |
| 100 kΩ | 10x | ±0.2 V | 0.105 mV |

The STM32 chooses with two pins, PB7 and PB9. The switch itself adds about 70 Ω, so the real gains are 1.007, 2.007, 4.997 and 10.007.
The firmware uses these real values.

**Shift (box 5).** The signal is now −2 to +2 V, but the STM32 needs 0 to 3.3 V. This stage makes it smaller and adds an offset:

> V_ADC = 1.6705 − 0.769 × V_amplified

| V_amplified | V_ADC |
|---|---|
| +2 V | 0.13 V |
| 0 V | 1.67 V |
| −2 V | 3.21 V |

- 0.769 is R412 / R411 = 10 kΩ / 13 kΩ.
- 1.6705 V starts as 0.944 V, made from 3.3 V by R409 and R410. The op-amp multiplies it by (1 + 10/13).
- A small gap is left at both ends so the op-amp never reaches its limits.

Both stages flip the sign, so the signal ends up the right way round.

**Look at:** boxes 4 and 5, and `firmware/Core/Src/scope_pga.c`.

<details><summary><b>Q: Why does 0 V become 1.67 V?</b></summary>

The STM32 cannot measure negative voltages. Putting 0 V near the middle of its 0 to 3.3 V range leaves equal room for positive and
negative signals.
</details>

<details><summary><b>Q: Why have gain at all?</b></summary>

The ADC has a fixed step of 0.8 mV. A 50 mV signal at gain 1x covers only about 50 steps and looks rough. At 10x it covers about 480.
</details>

<details><summary><b>Q: The resistors are 1 %. How do you handle the error?</b></summary>

Short the input and send `CAL:ZERO`. The firmware averages the reading and stores it as the new 0 V. That removes the offset error for that
gain. A small gain error stays.
</details>

---

## 4. The filter

**Aliasing** is when a fast signal looks like a slow one because you sample too rarely. It is like a wheel in a film that seems
to turn backwards. Example: at 1 MSa/s, a 990 kHz signal looks exactly like a 10 kHz one. **Software cannot fix this later**, so the fast
signal must be removed *before* the ADC.

The rule: only signals below **half the sample rate** can be drawn correctly.

Box 6 is a low-pass filter: it passes slow signals and blocks fast ones. It has two stages, each with one op-amp, two 4.7 kΩ resistors and
capacitors. Together they are called a "4th-order Sallen-Key" filter.

| Frequency | What is left |
|---|---|
| 100 kHz | 94 % |
| 156 kHz | 71 % (this point is called −3 dB) |
| 500 kHz | about 1/70 |
| 1 MHz | about 1/1000 |

**Why 156 kHz?** It comes from the parts already owned: 4.7 kΩ, 180 pF and 470 pF. It is a good match, because at 2 MSa/s the limit is
1 MHz, and by then the signal is about 1000 times smaller. There are also about 13 samples in each wave at 156 kHz, so the shape is clear.

After the filter, R417 (47 Ω) and C407 (470 pF) feed the ADC. The ADC takes a quick gulp of charge for each sample, and C407 supplies it.

**Look at:** box 6. Run `python simulations/filter_sim.py --plot`.

<details><summary><b>Q: What is aliasing?</b></summary>

When a signal is faster than half the sample rate, its samples look the same as those of a slower signal. After sampling you cannot tell
them apart. An analog filter before the ADC prevents it.
</details>

<details><summary><b>Q: Does your filter prevent aliasing at every sample rate?</b></summary>

No, and this is a real limit of the design. The filter is fixed at 156 kHz. At 2 MSa/s it works well. At 100 kSa/s the limit is
50 kHz, but signals from 50 to 156 kHz still pass and can alias. A fix would be to always sample fast and reduce the data in
firmware with a digital filter.
</details>

<details><summary><b>Q: What does the filter do to a square wave?</b></summary>

It rounds the edges. A square wave contains many higher frequencies, and those above 156 kHz are removed. The simulation shows a rise time
of about 2.4 µs and an overshoot of about 8 %.
</details>

---

## 5. Power and PCB

| Supply | Made by | Used for |
|---|---|---|
| `+5V_CLEAN` | USB 5 V through L201 and C202 | Buffer, gain, gain switch |
| `-5V` | U8 (LM2664) | Same chips, so they can handle negative signals |
| `+3.3V` | The STM32 module | Shift, filter, trigger |
| `+3.3V_REF` | `+3.3V` through R201 (20 Ω) and capacitors | Only the offset voltage in box 5 |

**How −5 V is made.** U8 is a "charge pump". It charges capacitor C204 between +5 V and ground. Then it disconnects C204 and connects it
again upside down: the end that was +5 V is now at ground, so the other end is at −5 V. It repeats this very quickly, and C205 and C206
store the result.

The module has a diode after its USB plug, so expect about +4.7 V and −4.5 V. That is enough, because the signal there is only ±2 V.

**Grounds.** The analog and digital parts have separate ground areas that join at one point, NT1. Digital chips send fast pulses of
current into ground. With one join, those pulses do not flow under the sensitive input.

**The board** is 100 × 100 mm with 2 copper layers. The input is on the left and the module on the right. The power parts are at the
bottom, away from the input. Each chip has a 100 nF capacitor close to its power pin, which supplies short bursts of current.

**Look at:** box 1, the PCB in KiCad, and [Rev1.1_Board_Changes.md](Rev1.1_Board_Changes.md).

<details><summary><b>Q: How do you get −5 V from +5 V without a transformer?</b></summary>

With a charge pump: charge a capacitor from +5 V, then flip its connections. The side that was positive goes to ground, so the other side is
5 V below ground.
</details>

<details><summary><b>Q: Why join the grounds at one point only?</b></summary>

Current always returns to its source. With several joins, noisy digital current could flow through the analog ground. Even a small voltage
there would be added to the signal.
</details>

<details><summary><b>Q: Tell me about a mistake you fixed.</b></summary>

The 3.3 V chips were first fed through a 20 Ω resistor to keep noise out. But they draw about 22 mA, and 22 mA × 20 Ω = 0.45 V. They would
have had only about 2.85 V, and the signal needs to reach 3.21 V, so its top would be cut off. Now the chips take 3.3 V directly, and only
the reference, which draws almost nothing, goes through the resistor.
</details>

---

## 6. Sampling

Three parts of the STM32 work together, and the processor does almost nothing:

```text
 TIM8 (timer) ──start──► ADC1 (measures PA1) ──number──► DMA ──► memory ring, 8192 samples
```

- **TIM8** ticks at the sample rate. At 2 MSa/s it ticks every 85 clock cycles of the 170 MHz clock, so every 500 ns.
- **ADC1** turns the voltage into a number from 0 to 4095. One measurement takes about 441 ns, so it fits.
- **DMA** copies each number into memory without the processor.
- The memory is a **ring**: at the end it starts again at the beginning. It always holds the last 8192 samples, which is about 4 ms at
  2 MSa/s.

Sampling never stops while the scope runs. This is why it can show what happened *before* the trigger.

**Look at:** `firmware/Core/Src/scope_adc.c`.

<details><summary><b>Q: Why not read the ADC in a loop?</b></summary>

At 2 MSa/s there are only 85 clock cycles per sample. A loop would be late whenever an interrupt or USB needed the processor. The
samples would then not be evenly spaced, and the wave and spectrum would be wrong. The timer is exact and DMA needs no processor time.
</details>

<details><summary><b>Q: How do you know which sample is the newest?</b></summary>

The firmware counts how many times the ring has filled and reads how far the DMA is now. Total samples = full rings × 8192 + position.
It also handles the moment when the ring has just wrapped but the counter has not been updated yet.
</details>

<details><summary><b>Q: What does 12-bit mean here?</b></summary>

The ADC splits 0 to 3.3 V into 4096 steps of about 0.8 mV. In the ±2 V range that is about 1 mV at the probe.
</details>

---

## 7. The trigger

Without a trigger the wave would start at a random place each time and jump around. The trigger makes every picture start at the same
point of the wave.

- The STM32 sets the wanted level with its DAC on PA4 (`TRIGGER_LEVEL`).
- U7, a **comparator**, compares the signal with that level. Its output goes high or low.
- That output goes to PA8, where timer TIM1 stores the exact time of the edge in hardware.

R502 adds **hysteresis** of about 10 mV: the signal must move back a little before the trigger can fire again. Otherwise noise near the
level would fire it many times.

The firmware then makes two corrections:

1. **Its own delay.** The interrupt runs a little after the edge. TIM1 stored the real time, so the firmware subtracts the difference.
2. **The filter's delay.** The comparator sees the signal before the filter, but the ADC sees it 2.56 µs later. The firmware adds this.

Then it waits for enough samples and copies 4096 from the ring, by default half before the trigger and half after.

| Mode | What it does |
|---|---|
| AUTO | Shows a picture even if no trigger comes |
| NORMAL | Shows a picture only when triggered |
| SINGLE | Takes one picture, then stops |

**Look at:** box 7, and `firmware/Core/Src/scope_trigger.c`.

<details><summary><b>Q: Why a comparator chip and not software?</b></summary>

Software would have to check every sample, up to 2 million per second. The comparator watches all the time, reacts in about 45 ns and costs
no processor time. The timer then stores the exact moment.
</details>

<details><summary><b>Q: How can the scope show what happened before the trigger?</b></summary>

It is always recording into the ring. When the trigger comes, the earlier samples are already in memory.
</details>

<details><summary><b>Q: Why does the trigger take the signal before the filter?</b></summary>

It reacts sooner there, but the filter's 2.56 µs delay then has to be corrected in firmware. One downside is that fast noise the filter
would remove can still reach the comparator. The hysteresis helps with small noise.
</details>

---

## 8. USB and the PC app

The board looks like a serial port to the PC. The app sends short text commands, for example `TRIG:MODE AUTO`. To get a picture it asks twice:

1. `WAVE:PRE?` returns the settings: sample rate, trigger position and scaling.
2. `WAVE:GET? CH1` returns the data:

```text
 #48192  | 8192 bytes: 4096 samples, 2 bytes each | CRC-16, 2 bytes | newline
```

`#48192` means "the length has 4 digits, and the length is 8192".

**The CRC** is a check number calculated from all the data. The board calculates it and sends it. The app calculates it again. If the two
differ, the picture is thrown away.

**Back to volts:** `volts = (number − MID) × VPC × attenuation`. MID is the number for 0 V, and VPC is volts per step.

**The FFT** splits a wave into the frequencies inside it. A pure sine gives one peak. A square wave of 5 kHz gives peaks at 5, 15, 25 kHz and
so on. With 4096 points at 1 MSa/s, the frequency steps are 244 Hz apart. Before the FFT the data is multiplied by a **window**, which fades
both ends to zero. Without it, the sudden cut at the ends would smear the peaks.

**Demo mode** replaces only the USB port with a software copy of the board that sends the same kind of bytes. Everything after that is the
real app code. The copy does not include the 156 kHz filter.

**Look at:** `software/stm32scope_gui/serial_driver.py` and `firmware/Core/Src/crc16.c`.

<details><summary><b>Q: How does the PC know the data is not damaged?</b></summary>

By the CRC-16. If any bytes change on the way, the check number almost certainly does not match, and the app throws the picture away. The
chance that random damage goes unnoticed is about 1 in 65,000. A test in `software/tests` damages one byte and checks that it is caught.
</details>

<details><summary><b>Q: USB already checks its data. Why add a CRC?</b></summary>

USB checks each packet on the cable. The CRC covers the whole picture from firmware to app, so it also catches lost or mixed-up bytes in
buffers and in the software.
</details>

<details><summary><b>Q: How did you test the app without a board?</b></summary>

With the demo mode and automatic tests. They check the command replies, scaling, trigger position, gain and clipping, and that
damaged data is refused. This does not test the real USB link or the firmware running on the chip.
</details>

---

## Honest answers to hard questions

**Does it work?** "The design passes its checks and simulations, and the app works in demo mode. The board is not built yet, so I have no
measurements."

**What would you improve?** Pick from the real limits: the filter is fixed, so low sample rates can alias. The input is 767 kΩ in 1:1, not the
usual 1 MΩ. The 10:1 mode needs the trimmer to be correct for fast signals.

**Did you use AI?** Say yes, and say for what. Then show that you understand the design by explaining any part they pick.

**You don't know?** "I don't know, but I would check it like this…" is a good answer.
