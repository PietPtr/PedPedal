# Footswitch board design

A modular USB MIDI footswitch controller. Every module is the same PCB, and each carries one
footswitch and one RGB LED. Modules are chained with short ribbon cables. Only the
first module has a Raspberry Pi Pico (RP2040) fitted. The Pico's USB port is the MIDI interface.
Firmware and host software are written in Rust.

All boards sit in one enclosure. There are two versions of the module board, with the same
circuit, outline and mounting holes:

- **THT board** (`pcb/`): everything through-hole and hand-soldered. Most of this document
  describes it.
- **SMD board** (`pcb-jlc/`): JLCPCB assembles the SMD parts; only the footswitch, the LED and
  the Pico are hand-soldered. See [SMD board for JLCPCB assembly](#smd-board-for-jlcpcb-assembly).

Both versions can be mixed in one chain.

## Files

- `pcb/footswitch.kicad_pro`, `pcb/footswitch.kicad_sch`, `pcb/footswitch.kicad_pcb`: the
  KiCad project, the schematic (one A3 sheet) and the board.
- `pcb-jlc/`: the SMD version for JLCPCB assembly, with its own scripts and the order files in
  `pcb-jlc/fab/`. See [SMD board for JLCPCB assembly](#smd-board-for-jlcpcb-assembly).
- `pcb/footswitch.kicad_dru`: a custom design rule. GND pads that also have a track need only
  one thermal spoke to the ground pour.
- `pcb/footswitches.pretty/PBS24-202P.kicad_mod`: footprint for the footswitch. It isn't in
  the KiCad library. The project's `fp-lib-table` registers it as `footswitches`.
- `mech/plates.py`: generates the laser-cut front and back plate DXFs in `mech/out/`, plus
  STLs of the same plates for 3D viewers or printing. Run it
  with `uv run` (the repository's `pyproject.toml` holds the Python dependencies).
- `mech/tub.py`: generates the optional injection-moulded tub (STEP and STL in `mech/out/`)
  that replaces the back plate and walls; see [Moulded tub](#moulded-tub-option).
- `mech/walls.py`: generates the optional 3D-printed side walls as STLs in `mech/out/`
  (`uv run --group dev`, needs cadquery).
- `mech/bottom.py`: generates a 3D-printed bottom plate for a single bare module; see
  [Bottom plate for a bare module](#bottom-plate-for-a-bare-module).
- `pcb/scripts/`: the scripts that generated the schematic and the board and ran the
  autorouter. They rebuild the files from scratch, so they overwrite any edits made in KiCad.
- `firmware/`, `driver/`, `core/`: the Pico firmware, the host driver library with its
  `fsctl` command-line tool, and the code they share. See [firmware.md](firmware.md).

In the schematic, the 165's inputs are named D0–D7 (KiCad's symbol) rather than A–H:
D7 = H, D6 = G, D5…D0 = F…A. The Pico is U3.

ERC passes with no errors or warnings. DRC (with the schematic-parity check) finds no
unconnected pads. The only remaining item is a harmless warning: KiCad clips the LED
footprint's silkscreen circle where it crosses a pad.

## Overview

```
                    ribbon                     ribbon                USB (MIDI)
 ┌────────────────┐  ◄──    ┌────────────────┐  ◄──    ┌────────────────┐  │
 │ Module 3       │ IN  OUT │ Module 2       │ IN  OUT │ Module 1       ├──┘
 │ no Pico        │         │ no Pico        │         │ Pico fitted    │
 │ 165 + 595      │         │ 165 + 595      │         │ 165 + 595      │
 │ switch + RGB   │         │ switch + RGB   │         │ switch + RGB   │
 └────────────────┘         └────────────────┘         └────────────────┘
```

Module 1 carries the Pico and sits at the right-hand end. The Pico's USB port points out of
the right edge. The chain extends to the left: each module's OUT connector goes to the next
module's IN connector. Both connectors sit side by side in the top-left corner, OUT left of
IN, so a cable runs about 88 mm along the top edge to the next module.

Each module has two shift registers, both powered from **3V3**:

- **74HC165**, parallel in, serial out. It reads the footswitch and a board-present bit.
  Its other 6 inputs are unused and tied to 3V3. The 165s form a chain whose data flows back toward the Pico.
- **74HC595**, serial in, parallel out. It drives the red, green and blue LED channels
  through three NPN transistors. Its other 5 outputs are unused. The 595s form a chain whose data
  flows away from the Pico.

Both chains share one clock line and one latch line. A full scan is: pulse LATCH, then clock
8 × N bits, where N is the number of modules. The Pico's PIO does the scan.

### Why these supply voltages

- All logic runs at **3.3 V**, the same as the RP2040. CLK, LATCH and the data lines are
  3.3 V signals on every module, so there are no level shifters. The 165's serial output
  reaches an RP2040 pin, and the RP2040 is not 5 V tolerant.
- The green and blue LED channels need about 3.0–3.2 V forward voltage, which is too much for
  a 3.3 V supply. The LED therefore runs from **5V** (the Pico's VBUS pin). The 595 switches
  each channel through an NPN transistor (2N2222A). The 5 V never reaches a logic pin.
- An earlier version used a 74HCT595 at 5 V, which accepts 3.3 V inputs. That part is hard to
  source, so it was replaced by the 74HC595 at 3.3 V with transistor drivers.

## Chain connector

There are two 2×4 shrouded IDC box headers, 2.54 mm pitch: **IN** (J1, from the Pico side)
and **OUT** (J2, away from the Pico). They sit side by side in the top-left corner, left of
the Pico, with OUT on the left and IN 12 mm to its right. Both use the same pinout and the
same orientation. A straight 8-way ribbon cable with IDC sockets connects one module's OUT
to the next module's IN. Crimp both sockets the same way round, so the cable lies flat between
the two connectors.

| Pin | Signal   | Direction (seen from the Pico)                     |
|-----|----------|----------------------------------------------------|
| 1   | 5V       | Supply, from Pico VBUS                             |
| 2   | GND      |                                                    |
| 3   | 3V3      | Supply, from Pico 3V3 out                          |
| 4   | GND      |                                                    |
| 5   | CLK      | Out to all modules                                 |
| 6   | LATCH    | Out to all modules                                 |
| 7   | LED_DATA | Out. IN pin → 595 SER; 595 QH' → OUT pin           |
| 8   | SW_DATA  | In. OUT pin → 165 SER; 165 QH → IN pin             |

CLK, LATCH, 5V, 3V3 and GND connect straight through from IN to OUT on each module.

On module 1, the Pico connects to the same nets that the IN connector carries, so the IN
header (J1) is not fitted there: nothing would plug into it, and leaving it off means no one
can plug a cable in there by mistake. No jumpers are needed to make a module the "master"
board: fitting the Pico is all it takes.

### Future option: bridge boards instead of ribbon cables

Not part of the current build. If the ribbon cables and IDC sockets turn out more expensive or
fiddly than expected, the modules can be joined with small rigid bridge PCBs instead. This
needs no change to the main board, so it can be decided after the boards are ordered:

- **Main boards:** fit a 2×4 female header (2.54 mm) in J1 and J2 instead of the shrouded box
  header. The IDC footprint is the standard 2.54 mm grid (1.0 mm drill, 1.7 mm pads), so a
  plain header fits. Only the silkscreen outline, which is sized for the shroud, looks
  oversized. Module 1 still leaves J1 empty.
- **Bridge board:** a 2×4 male pin header at each end, pointing down, 88.0 mm apart centre to
  centre (one module's OUT to the next module's IN). Both connectors have the same
  orientation and pinout, so the bridge is 8 straight traces, pin 1 to pin 1, on one layer.
  The board is about 94 × 12 mm. Keep each end within about 3 mm past its pin columns: on a
  middle module the incoming and outgoing bridges end 12 mm apart (IN to OUT), which leaves a
  gap of about 5 mm. One bridge is needed per joint (N − 1).
- **Clearance:** the bridge covers the strip about 3–17 mm from the board's top edge. On the
  next module that is the empty Pico area (no Pico on modules 2 and up) and bare board. The
  top mounting-hole standoffs are 27.2 mm from the top edge, so they are clear. On an 8.5 mm female
  header plus the male header's 2.5 mm spacer, the bridge underside is about 11 mm above the
  PCB and its top about 12.6 mm, which is lower than the IDC socket with its clip and well
  under the front plate (25 mm).
- **Mechanics:** the bridges fix the module pitch at 100 mm, which the plate holes already
  set. Plug them in after the boards are on the back plate and before the front plate goes on.

If this is adopted, update `docs/bom.md`, the cable-length and connector-height notes under
[Enclosure](#enclosure), the connector height in `mech/plates.py` and the cable blocks in
`mech/assembly.py`.

## Pico connections (module 1 only)

| Pico pin   | Net      | Notes                                               |
|------------|----------|-----------------------------------------------------|
| GP16 (21)  | CLK      | 33 Ω series resistor. PIO side-set pin 0            |
| GP17 (22)  | LATCH    | 33 Ω series resistor. PIO side-set pin 1            |
| GP18 (24)  | LED_DATA | 33 Ω series resistor. PIO OUT pin                   |
| GP19 (25)  | SW_DATA  | 33 Ω series resistor. PIO IN pin                    |
| VBUS (40)  | 5V       | USB 5 V; budget about 500 mA                        |
| 3V3 (36)   | 3V3      | Pico regulator; budget about 300 mA                 |
| GND        | GND      |                                                     |

These four GPIOs are on the Pico's inner pin row, which faces the rest of the board. That
keeps their tracks short.

The four 33 Ω resistors damp ringing on the ribbon cables. They are only fitted on module 1.

## Shift register bit assignment

**74HC165** (3V3). SH/LD̅ = LATCH, CLK = CLK, CLK INH = GND, SER = SW_DATA from the OUT
connector (10 kΩ pull-down, so the end of the chain reads 0), QH = SW_DATA to the IN
connector.

| 165 input | Use                                                                 |
|-----------|---------------------------------------------------------------------|
| H         | **Board-present marker**, tied to 3V3, so it always reads 1         |
| G         | **Footswitch**, active low: 10 kΩ pull-up, switch to GND, 100 nF to GND (RC ≈ 1 ms) |
| F … A     | Unused, tied to 3V3, so they always read 1                          |

H is shifted out first, so the first bit of each module's byte is the marker. When the
firmware reads a byte whose marker bit is 0, it has reached the end of the chain. That gives
the module count without any configuration.

**74HC595** (3V3). SRCLK = CLK, RCLK = LATCH, OE̅ = GND, SRCLR̅ = 3V3, SER = LED_DATA from
the IN connector, QH' = LED_DATA to the OUT connector.

| 595 output | Use                                                  |
|------------|------------------------------------------------------|
| QA         | LED red, through Q1                                  |
| QB         | LED green, through Q2                                |
| QC         | LED blue, through Q3                                 |
| QD … QH    | Unused, not connected                                |

A 1 bit turns an LED channel on.

### Scan timing

1. LATCH goes low. The 165s load their inputs.
2. LATCH goes high. The rising edge makes every 595 copy what was shifted in during the
   previous scan to its outputs. The 165s stop loading, and each one presents its H bit
   on QH.
3. Repeat 8 × N times: set LED_DATA, sample SW_DATA, then pulse CLK high.

LED data goes out with the last module's byte first. Switch data arrives with module 1's byte
first.

A 74HC part at 3.3 V is slower than at 5 V, but still clocks well above 10 MHz. A 4 MHz scan
clock leaves plenty of margin.

## RGB LED

The LED is a 5 mm through-hole RGB LED with 4 leads (R, common, G, B). It must be
**common anode**. The anode goes to 5V. Each cathode goes through its series resistor to the
collector of an NPN transistor (Q1–Q3, 2N2222A in TO-92), whose emitter is on GND. A 595
output drives each base through a 4.7 kΩ resistor (R16–R18). The base resistor is required:
without it, the transistor's base would clamp the 595 output at about 0.7 V.

```
 5V ── LED anode
       LED cathode R/G/B ── R1/R2/R3 ── collector Q1/Q2/Q3
 595 QA/QB/QC ── 4.7 kΩ ── base         emitter ── GND
```

Base current is (3.3 − 0.7) V / 4.7 kΩ ≈ 0.55 mA. That is ten times what a 5 mA collector
current needs, so the transistor is fully on and drops only about 0.1 V.

Check the lead order of the LEDs you buy against the footprint (KiCad
`LED_D5.0mm-4_RGB_Staggered_Pins`: pad 1 R, 2 common, 3 G, 4 B). Most 5 mm RGB LEDs use the
order R, common (longest lead), G, B. The staggered pads are larger and easier to solder than
the inline version; bend the leads slightly to fit.

Check the transistor pinout too. TO-92 2N2222A / PN2222A parts are usually emitter, base,
collector (flat side facing you, leads down), but not all makers follow that. A multimeter's
diode test finds the base: it conducts to both other leads.

Series resistors, from 5 V at about 5 mA per channel:

| Channel | Vf (typical) | Resistor | Current                              |
|---------|--------------|----------|--------------------------------------|
| Red     | 2.0 V        | 560 Ω    | (5 − 2.0 − 0.1) / 560 ≈ 5.2 mA       |
| Green   | 3.1 V        | 390 Ω    | (5 − 3.1 − 0.1) / 390 ≈ 4.6 mA       |
| Blue    | 3.1 V        | 390 Ω    | (5 − 3.1 − 0.1) / 390 ≈ 4.6 mA       |

The transistors can handle far more current than this, so the resistors only set brightness.
Lower values make the LED brighter; stay under 20 mA per channel, which is the usual LED
rating. Change values to balance the colours.

**Colour depth:** each channel is either on or off, which gives 7 colours plus off. The
current firmware does just that. For more shades, the firmware could use bit-angle
modulation, repeating the scan quickly with different on-times. For example, 8 modules at a 4 MHz clock take about 16 µs per scan, which is fast
enough for about 6 bits per channel without visible flicker.

An earlier version brought the unused inputs and outputs out to a 2×8 spare I/O header (J3),
with 10 kΩ pull-ups on the inputs. Nothing used it, so the header and its pull-ups are gone.

## Power budget

- **5V:** the LED current, at most about 15 mA per module with all three channels on. Ten
  modules draw about 150 mA from USB, well below the 500 mA limit.
- **3V3:** both shift registers, plus about 0.55 mA of base current per lit channel. That is
  under 2 mA per module, so ten modules add well under 30 mA to the Pico's 3V3 output. The
  Pico's regulator can supply about 300 mA. The LED current itself comes from 5V, not 3V3.

## PCB layout

The board is 80 × 86 mm. Seen from the top (component side, facing the enclosure's top panel):

- **Footswitch** at the bottom centre, with the **LED** straight above it, about 35 mm
  higher.
- **The LED drivers** sit between the LED and the switch: Q1–Q3 in a row under the LED, and
  the base resistors R16–R18 below them. The 10 µF capacitor C4 is next to the LED.
- **The shift registers** (U1 left, U2 right) are mirrored about the centre line, each with
  its decoupling capacitor on the outer side.
- **The resistors** stand upright in two banks either side of the switch: the footswitch
  pull-up R9 and the chain pull-down R4 on the left, and the LED resistors R1–R3 on the
  right.
- **The Pico** sits along the top edge on the right, with its USB port at the right edge.
  There is a 10 mm routing channel between the Pico and the ICs.
- **The chain connectors** sit side by side in the top-left corner, left of the Pico: OUT/J2
  at the left edge and IN/J1 12 mm to its right, both with pin 1 at the top left. The Pico
  series resistors R5–R8 lie flat under them, next to the Pico's GP16–GP19 pins.
- **Four M3 mounting holes**, 4 mm in from the side edges. The top pair is just under the
  Pico (27.2 mm from the top edge), so the Pico end of the board isn't left overhanging; the
  bottom pair is near the bottom corners (82 mm).
- Two copper layers, with a GND pour on both. Routed with Freerouting: signal tracks 0.3 mm,
  power 0.6 mm, 0.2 mm clearance, vias 0.8/0.4 mm.

## SMD board for JLCPCB assembly

`pcb-jlc/` holds a second version of the board, for JLCPCB's Economic PCBA service. It has
the same schematic and nets as the THT board, with SMD parts in place of the through-hole
ones. JLCPCB fits all SMD parts on the top side. The footswitch, the LED and the Pico stay
through-hole and are hand-soldered.

- **Same positions:** the board outline, the four mounting holes, the footswitch (SW1), the
  LED (D1) and the Pico (U3) are at exactly the same coordinates as on the THT board, so the
  plates, the LED spacer and the walls fit both. The chain connectors keep their 12 mm spacing
  (so the cable is the same) but sit 0.6 mm further right, which keeps J2's SMD pads 1 mm from
  the board edge.
- **Parts:** all from JLCPCB's parts library. Basic parts wherever one exists, because they
  have no loading fee. See [bom.md](bom.md#smd-board-jlcpcb-assembly) for the list.
  - 74HC165 and 74HC595 in SOIC-16. Same parts, same 3.3 V supply.
  - The 2N2222A drivers become MMBT2222A (SOT-23), the same die. The SOT-23 pin numbering is
    B-E-C instead of the TO-92's E-B-C, so the schematic uses KiCad's MMBT2222A symbol.
  - Resistors and capacitors in 0805. C4 becomes a 10 µF 25 V ceramic (no polarity).
  - **Chain connectors:** SMD 2×4 shrouded box headers, 8.9 mm tall (the THT ones are 9.1 mm),
    so the same IDC ribbon cables plug in. The footprint
    (`pcb-jlc/footswitches.pretty/IDC-Header_2x04_P2.54mm_Vertical_SMD_JLC`) follows JLC's
    land pattern (1.02 × 4.65 mm pads, row centres 6.85 mm apart), which differs from KiCad's
    SMD IDC footprint. The key notch is on the pin 1 (odd pin) side, as on the THT header.
- **Fitted on every module:** JLCPCB assembles all boards the same way, so R5–R8 and J1 are
  fitted on module 1 and on the others. That is harmless: on modules without a Pico, R5–R8
  connect to empty Pico pads, and on module 1 the IN header just stays empty. Don't plug a cable
  into module 1's IN.
- **Layout:** U1 and U2 sit where the DIPs were, each with its decoupling capacitor above it.
  The LED drivers form three columns under the LED: LED resistor, transistor, base resistor.
  C3, R4 and R9 are left of U1, and R5–R8 are under the connectors, next to the Pico.
  No SMD parts under the Pico or the footswitch. Same routing rules as the THT board.
- **Hand soldering:** the footswitch, LED and Pico header pins are soldered from the bottom.
  The SMD parts are all on top, so the bottom side is free for the iron and the 5 mm standoffs.

### Files and scripts

- `pcb-jlc/footswitch_jlc.kicad_{pro,sch,pcb,dru}`: the KiCad project. The schematic has an
  `LCSC` field on every part; it is empty on the hand-soldered parts.
- `pcb-jlc/scripts/to_smd.py`: the one-off script that turned the copied THT schematic into
  this one (footprints, LCSC numbers, the transistor symbol). The schematic is now the source of
  truth.
- `pcb-jlc/scripts/pcbgen_jlc.py` and `run.sh WORKDIR`: generate, autoroute and DRC the
  board, like the THT scripts (they reuse `sx.py`, `fpinfo.py` and `sesimport.py` from
  `pcb/scripts/`). They also remove Freerouting's dangling stubs. Regenerating discards edits
  made in KiCad.
- `pcb-jlc/scripts/fab.py`: writes the order files to `pcb-jlc/fab/`:
  `footswitch_jlc-gerbers.zip` (gerbers and drill files), `footswitch_jlc-bom.csv` and
  `footswitch_jlc-cpl.csv` in JLCPCB's column format. All coordinates are from the board's
  bottom-left corner. The CPL rotations include JLC's offsets: +270° for SOIC-16 and the box
  header, +180° for SOT-23. These come from comparing JLC's own footprints with KiCad's.

DRC: no unconnected pads, and the same harmless LED silkscreen warning as the THT board. With
`--schematic-parity` both boards also give 26 `ki_fp_filters` field warnings, which don't
affect the board. ERC passes.

### Ordering at JLCPCB

1. Upload `footswitch_jlc-gerbers.zip`. 2 layers, 1.6 mm, any colour; the defaults are fine.
2. Turn on PCB Assembly: Economic, top side. Upload the BOM and CPL.
3. On the placement preview, check the pin 1 dot of U1, U2, Q1–Q3 and **J1/J2** against the
   silkscreen. The header's key notch must face left (the odd pins, the side of the silkscreen
   pin 1 mark). If JLC shows a part turned, rotate it in the preview; that doesn't change the
   files.
4. Through-hole parts are not in the BOM. Solder SW1, D1 and (module 1 only) the Pico yourself.

## Mechanical

- **Pitch: 10 cm** between switches. The PCB is 80 mm wide, so there is a gap of 20 mm
  between boards. The chain cable runs from OUT at one module's top-left corner to IN on the
  next module, 88 mm away (centre to centre); see *Cable length* under
  [Enclosure](#enclosure).
- **Footswitch: PBS24-202P, momentary type.** This is a DPDT switch with 6 straight PCB pins
  in 2 rows of 3. It mounts through the enclosure top with its nut, and the PCB is soldered to
  its pins underneath. Standoffs from the PCB to the top panel take the load, so stomping
  does not stress the solder joints.
  - Datasheet (from the seller's listing):
    - Thread: M12×0.75, 12 mm long. Two nuts (14 mm across flats, 2.2 mm thick) and two
      washers are included.
    - Body below the thread: 17.4 × 14.3 mm, 20.6 mm tall.
    - Pins: 1.2 × 1.1 mm blades, 6 mm long. 2 rows of 3, 7.1 mm apart within a row
      (14.2 mm between the outer pins). The rows run along the 17.4 mm side. The drawing says
      the rows are 4.65 mm apart, but they are 7.2 mm apart on the delivered switches
      (measured). The body is centred on the pins.
  - **Position:** the first boards used the drawing's 4.65 mm. On those, one row of pins is
    snipped off and the other is soldered into the bottom row of holes, so the switch sits
    1.275 mm higher than their footprint centre. The footprint now has the rows 7.2 mm apart,
    and SW1 sits at that same place: its bottom row of pads (pins 1–3) is where it was, so
    new boards and the first boards put the switch, and the front-plate hole, in the same
    place.
    - Contacts: pin 2 is common. 1–2 is closed at rest, and 2–3 is closed while pressed.
      Confirmed on the delivered switches. The switch looks symmetric, so the pins can only be
      told apart by measuring.
    - Operating force 2.8 ± 0.8 kgf, life ≥ 10,000 cycles. Rated 250 V AC 2 A.
  - **Wiring:** one pole only, pin 2 (common) → GND and pin 3 (NO) → the 165's G input.
    Pin 1 goes to an unconnected pad. If pins 1 and 3 turn out to be swapped, the switch
    reads inverted, which the firmware can correct.
  - **Footprint:** round holes, 1.8 mm drill (the blade diagonal is 1.44 mm), 3.2 mm pads.
    **Known problem on the first THT boards:** the two hole rows are closer together than the
    delivered switches' pin rows, so both rows don't fit. The other pole's row is snipped off
    and only pins 1–3 are soldered, into the bottom pad row; the top row (pads 4–6) stays
    empty. See build.md step 13.
  - **Height:** the PCB sits 20.6 mm below the switch body's shoulder. See
    [Enclosure](#enclosure) for how this sets the standoff length.
- **LED:** pokes up into a 5.2 mm hole in the front plate, on a **19 mm LED spacer** (see
  [Enclosure](#enclosure)).
- **Pico:** on module 1, mounted on pin headers, USB port at the board's right edge. The
  enclosure needs a USB cutout there.

## Enclosure

The enclosure is a sandwich of two laser-cut 3 mm plates: the **front plate** on top and the
**back plate** underneath. The sides are open, or closed with optional printed walls (see
[Side walls](#side-walls)).
There are no separate case spacers: each board's four mounting holes carry a **column** from
plate to plate. A 25 mm M3 **female-female standoff** runs from the front plate down to the
PCB. Under the PCB sits a 5 mm **male-female standoff** with its 6 mm stud pointing up
(3 mm bodies only come with a 3 mm stud, too short): the stud goes through the PCB's mounting hole into the long standoff and
clamps the board, without the back plate. An M3 × 6 screw from underneath holds the back
plate to the short standoff's female end. A stomp goes from the switch nut into the front plate, down the
columns next to the switch, and through the back plate into the feet, not through the solder
joints.

```
 front plate  ══[screw]═════════[nut+washer]════════════(LED)═════   3 mm
                 M3 × 6
                  ║             [nut+washer]               │ │
                  ║  25 mm F-F   ┌────────┐ ─┬─ 4.4 mm    19 mm
                  ║  standoff    │ switch │  │            spacer
                  ║              │ body   │ 20.6 mm        │ │
 PCB          ════╬══════════════└────────┘══════════════════════   1.6 mm
                  ▓  5+6 mm M-F    leads cut to 3 mm or less
 back plate   ══[screw]══════════════════════════════════════════   3 mm (acrylic)
                 M3 × 6
               (foot)                                     (foot)
               front edge                              back edge
```

Overall: 37.6 mm from the back plate's underside to the front plate's top, plus the feet
(the case-spacer version was 46 mm), and 390 × 96 mm for 4 modules. The script also draws
this to scale for one module, in `mech/out/side_section.png`.

**3D model:** `uv run mech/assembly.py 4` writes `mech/out/assembly_4.step` (for CAD) and
`assembly_4.glb` (for viewers), with check renders `assembly_4_{front,inside,side}.png`. It
contains both plates, the columns (standoffs, spacers, screws), switch nuts and washers, LED
spacers, feet and chain cables, plus the boards with their components, exported from KiCad
with `kicad-cli pcb export step`. Module 1 (right-hand end) has the Pico and R5–R8; the others
don't. The LED is lifted onto its spacer in a temporary copy of the board before
the export. The IDC sockets and ribbons are simple blocks, placed where the estimates in this
section put them. KiCad's part models have uncut leads, so in the model they poke into the
back plate; on the real boards they are cut short (see *Under the PCB*).

- **Generator:** `uv run mech/plates.py 4 8` writes `mech/out/frontplate_N.dxf` and
  `backplate_N.dxf` for 4 and 8 modules. It reads the switch, LED, mounting-hole and
  chain-connector positions from `pcb/footswitch.kicad_pcb`, so the plates follow the board
  if parts move. Every dimension is a command-line option (`--help` lists them). Each DXF also
  gets an STL (`frontplate_N.stl`, `backplate_N.stl`): the DXF read back and extruded to the
  panel thickness, so it's exactly the cut part. The STLs need cadquery, which is in the `dev`
  group (`uv run` installs it by default). Next to each DXF it writes two check renders:
  `*_preview.png` (the plate seen from above with the boards and parts in grey, and the feet
  under the back plate) and `*_dxf.png` (the DXF file itself, read back with ezdxf).
- **Columns:** at the board's mounting holes, 4 per module, 16 for 4 modules and 32 for 8.
  The hole rows are 27.2 and 82 mm from the board's back edge, so the front plate overhangs
  the back row by about 32 mm towards the back of the unit and the front row by about 9 mm.
  The stomp lands on the switch, 8 mm behind the front row of columns. Without case spacers,
  nothing supports the plate edges themselves. The plates will be acrylic, which may flex a
  little if someone stands on the back edge.
- **Under the PCB:** 5 mm from the PCB's underside to the back plate. **Cut every lead to
  3 mm or less** after soldering, including the footswitch pins (4.4 mm uncut) and the Pico
  header pins. That leaves at least 2 mm above the back plate. The back plate is acrylic, so
  a lead that touches it can't short anything. The short standoff's stud goes 4.4 mm into the
  long standoff, and the M3 × 6 top screw 3 mm from the other end. The M3 × 6 bottom screw
  goes 3 mm into the 5 mm short standoff. The script checks these. All 8 screws per module are
  the same M3 × 6, so one pack covers both plates. An 8 mm screw would also fit at the top, but
  not at the bottom: it would bottom out in the 5 mm short standoff before clamping the plate.
  3 mm of thread (6 turns) is enough at the top, because a stomp presses the plate onto the
  standoffs instead of pulling on the screws.
- **Feet:** 2 per module under the back plate, one under each switch at the front edge
  (straight under the stomp) and one behind it at the back edge, so the unit can't tip when
  the overhanging back edge is stepped on. Plus N + 1 on the column lines, halfway between
  the front and back rows: one at each end, and one centred between the two column pairs
  where modules meet (13 feet for 4 modules, 25 for 8). Without these, the stomp comes down
  the columns and crosses about 36 mm of acrylic sideways to the nearest foot, which bends
  the back plate (issue #1). The script checks that no foot sits on a screw head.
- **DXF:** R2000, millimetres, one layer `CUT` (red). The outline is a closed polyline with
  arc corners, and the holes are circles: no splines, no duplicate lines.
- **Layout:** modules at 100 mm pitch, module 1 (Pico) at the right-hand end. 5 mm margin
  from the board edges to the plate edges. The footswitch side of the boards is the front
  edge (towards the player). Plate size: 390 × 96 mm for 4 modules, 790 × 96 mm for 8.
  Many hobby lasers have a bed smaller than 790 mm, so the 8-module plates may need a cutting
  service or a bigger machine. The back plate is the same size.
- **Holes:** front plate: 12.3 mm for the switch thread (M12 × 0.75), 5.2 mm for the LED and
  3.4 mm for the column screws. Back plate: only the column holes. The sizes are finished
  sizes. `--kerf` makes the outline larger and the holes smaller by half the beam width. Leave
  it at 0 if the cutting service compensates for kerf itself.
- **Stack-up:** 25 mm standoffs from the PCB to the plate's underside. The switch shoulder
  then sits 4.4 mm under the plate, room for one nut and washer, which clamp the plate
  together with the nut on top. That uses 10.4 mm of the 12 mm thread. The 19 mm LED spacer
  plus the 8.6 mm LED puts the LED tip level with the plate's top surface. The script checks
  these heights and the 2 mm minimum web between holes, and refuses to write a plate that
  fails.
- **Assembly:** screw the standoffs to the front plate and nut the switch in, lay the board
  on the standoffs (the switch pins through it), and solder the switch, so the switch and
  standoffs line up exactly. Screw the short standoffs up through the board into the long
  ones, cut the leads, then screw the back plate on with the M3 × 6 screws. (The build guide
  solders the switch first and fits the standoffs at the start of the mechanical assembly;
  that works too.)
- **Clearance under the plate:** the footswitch sets the height. Its body is 20.6 mm tall
  (confirmed by the 3D model in `pcb/footswitches.3dshapes/`), so the plate's underside can't
  be lower than about 21.4 mm (body plus a washer), and with the lower nut it is at 25 mm.
  The other tall parts:
  - **Chain connectors with the cable plugged in:** the box header is 9.1 mm tall (KiCad
    model). The FC socket body is 7.0 mm tall and its strain-relief clip adds up to 3.5 mm
    (Handsontec FC series drawing). Even if the socket sat on top of the shroud instead of
    inside it, that is 19.6 mm, which leaves 5.4 mm under the plate. In practice the socket
    sits inside the shroud and the clearance is closer to 10 mm. `plates.py` checks this.
  - **Ribbon direction:** the headers' long side runs front to back, so the ribbon leaves
    each socket sideways, at about 10–13 mm above the PCB, and runs straight along the top
    edge of the boards (the strip 5–15 mm from the back edge). From one module's OUT it goes
    left over the 20 mm gap and the next module's Pico area to that module's IN. On modules
    2 and up the Pico and R5–R8 aren't fitted, so it passes over bare board. On module 1 the
    IN connector is unused, so no cable runs over its Pico. The top mounting holes are 12 mm
    below the ribbon's edge.
  - **Cable length:** OUT of one module to IN of the next is 88 mm, centre to centre
    (100 mm pitch minus the 12 mm between OUT and IN). A 10 cm cable measured end to end,
    over both sockets (about 6 mm thick each), is about 94 mm centre to centre, so it has
    about 6 mm of slack and sags or bows slightly between the sockets. Shorter cables don't
    fit: a cable must be at least 88 mm centre to centre, about 94 mm end to end.
    If the 10 cm turns out to be the free ribbon between the sockets, there are about 18 mm
    of slack, which sags onto the next module's empty Pico area. That is harmless too.
  - **Pico** on module 1: about 15 mm on headers, more in sockets.
- **USB:** module 1's Pico USB port is at the board's right edge, 5 mm in from the plates'
  right edge. Without walls the cable plugs straight in between the plates. With walls it goes
  through the cutout in the right-hand end cap.

### Side walls

The walls are an optional add-on: the plates, columns and screws are the same with or without
them, and there are no slots or extra holes in the plates for them. `uv run --group dev
mech/walls.py 4 8` writes the STLs (`walls_N_end_left.stl`, `walls_N_end_right.stl`,
`walls_N_straight.stl`), a render of the pieces (`walls_N.png`) and the profile
(`walls_section.png`). `mech/assembly.py` includes them (`--no-walls` leaves them out).

- **Profile:** a stepped wall. The **core**, 31.4 mm tall, sits between the plates and reaches
  3 mm in from the plate edges (2 mm short of the boards). The **skin** outside it is 37.6 mm
  tall, flush with the front plate's top and the back plate's underside, and sticks out 3 mm
  past the plate edges, so the unit becomes 396 × 102 mm (4 modules). The plate edges sit in
  the two rebates with 0.2 mm clearance.
- **Holding:** the rebates hold the walls in and out. The pieces form a closed frame around the
  plates, so they can't slide along them either. No screws or glue.
- **Height:** the core is 0.2 mm shorter than the 31.6 mm gap, so the columns set the gap and
  the plates clamp on them, not on the walls. If the back edge is stepped on, the plate flexes
  0.1 mm and then rests on the back wall, which supports the 32 mm overhang behind the back
  row of columns.
- **Pieces:** the frame is cut in the middle of each 20 mm gap between two boards. That gives
  two U-shaped end caps (98 × 102 mm) and 2N − 4 straight pieces (100 × 6 mm, all the
  same): 4 for 4 modules, 12 for 8. The pieces don't depend on N, so the same prints serve any
  length. One module is cut in half instead. Each joint has two 1.9 mm holes, 6 mm deep each
  side, for 11 mm pieces of 1.75 mm filament, which line up the faces.
- **USB cutout:** in the right-hand end cap, 14 mm wide, on the Pico's centre line, from 1 to
  20 mm above the PCB. That covers the Pico soldered straight onto its headers and in sockets.
- **Printing:** upright, as installed, without supports. The core overhangs the skin by
  3.2 mm at the bottom, a short overhang that prints fine. PETG or PLA, about 3 walls.
- **Assembly:** with the front plate off, stand the pieces round the back plate (its edge in
  their bottom rebate), joined by the pins, then lower the front plate into the top rebate and
  screw it down as usual. On a new build this goes between mechanical steps M5 and M6. The
  build guide has it as its own section at the end (steps W1–W4), for a finished unit. To take
  the walls off, take the front plate off.

### Moulded tub (option)

An injection-moulded tub can replace the back plate and the side walls. The front plate, the
columns and the boards stay the same. Everything gets assembled onto the front plate as before.
That unit then drops into the tub, and screws from underneath hold it in. `uv run --group dev
mech/tub.py 4 8` writes `mech/out/tub_N.step` (send this to the moulder) and `tub_N.stl`, plus
check renders `tub_N_{top,bottom,usb,section}.png`. `uv run --group dev mech/assembly.py 4
--tub` writes the whole unit in the tub (`assembly_4_tub.*`, renders `assembly_4_tub_{front,
bottom,inside,usb}.png`). Every dimension is an option (`--help`), and the script checks them
and refuses a tub that fails.

```
         lip  rebate
          ┌┐ ┌──────────────────── front plate, top flush with the rim
          ││ │ ══════════════════
          │└─┤ ledge (0.3 mm under the plate)
          │  │      ║ 25 mm F-F standoff
          │  │  ════╬═══════════   PCB
          │  │      ▓ 5+6 mm M-F standoff
          │  │    ┌─┴─┐            boss
          │  └────┘   └──┬──rib──
          └──────────[screw]─────  floor: M3 × 8 head in a pocket, 0.3 mm under the bottom face
```

- **Size:** 393.4 × 99.4 × 40.6 mm for 4 modules, 793.4 × 99.4 mm for 8. That is 3 mm taller
  than the plate sandwich, because the boss under each column is 3 mm taller than the back plate
  (see *Columns*). About 196 g of ABS for 4 modules and 380 g for 8.
- **Front plate:** the same laser-cut plate (`frontplate_N.dxf`), dropped into a rebate round
  the top of the tub with 0.2 mm clearance each side, its top flush with the rim. Its edge
  overlaps a 0.8 mm ledge, which sits 0.3 mm under the plate. The columns set the height, and
  the plate only rests on the ledge if its edge is stepped on. This also supports the 32 mm
  overhang behind the back row of columns. The rebate locates the plate, so the columns land
  on their bosses by themselves.
- **Moulding:** 2.5 mm walls and floor everywhere, with a 1.5° draft on every face along the
  pull. The lip round the plate is 1.5 mm. The tub is wider at the rim than at the bottom, and
  it comes out of a plain two-part tool (core inside, cavity outside, parting line at the rim)
  with one exception: the USB opening needs a side action. The outside bottom edge is rounded at
  3.5 mm and the inside corner at 1 mm, which keeps the wall even round the corner. 1.5° of
  draft is enough for a light texture (MT-11010 or similar) outside. Material: ABS or PC/ABS.
  Gate and ejector-pin marks can go on the inside of the floor, which nobody sees.
- **Columns:** the M-F standoff stands on a boss (7.5 mm across, top 6 mm above the bottom)
  instead of on the back plate. An **M3 × 8 button-head** screw comes up through the boss into
  the standoff's female end: 4.05 mm of plastic under the head, 3.95 mm of thread in the 5 mm
  standoff. Its head sits in a 6.6 mm pocket in the bottom, 0.3 mm under the bottom face, so the
  bottom is flat. The boss top has a 0.4 mm lead-in chamfer. The PCB underside is 11 mm above
  the bottom.
- **Ribs:** a grid, 1.5 mm thick (60 % of the wall, against sink marks on the bottom) and as
  tall as the bosses. It runs along both rows of columns and across at every column and under
  every switch, from wall to wall. It stiffens the floor and carries a stomp from the bosses to
  the walls and feet. The cut leads (3 mm) clear the ribs by 2 mm.
- **USB opening:** in the right-hand wall, on the Pico's centre line: a 13 × 7 mm stadium with
  a 0.75 mm 45° chamfer outside, centred 5.1 mm above the main PCB's top. That is the centre of
  the port with the Pico soldered on its headers. With the Pico in female sockets the port sits
  about 8.4 mm higher: use `--usb-z 13.5`. The port's mating face is 6.6 mm inside the outer
  face, as long as a USB-C plug's metal shell. The opening is large enough for the plug's
  overmould (about 12 × 6.5 mm) to go in as far as needed. Very bulky overmoulds won't fit. The
  genuine Pico 1 has micro-USB, whose plugs also fit; a USB-C port needs a Pico-compatible
  board with USB-C in the same position.
- **Feet:** 2 per module, as on the back plate (under each switch), but 10 mm in from the
  front and back edges, clear of the rounded bottom edge. They sit in 0.5 mm recesses, 12.6 mm
  across, so they go on straight.
- **Assembly:** build the front-plate unit as in steps M1–M5 (columns, boards, cables), but
  with no back plate. Lower it into the tub, Pico end at the USB opening. Turn the unit over
  and screw in the 4N M3 × 8 screws from underneath. To take it apart, remove the screws and
  lift the unit out by the switches.
- **Cost:** a mould for a 400 mm part is a big tool, and the tub's length depends on N, so
  every module count needs its own mould (one for 4 modules and one for 8). A small run is
  cheaper as a printed tub (the STL prints as is, upright, on a large enough printer) or as
  urethane casting.

### Bottom plate for a bare module

For using a module on its own, without the enclosure, a printed plate goes under the board so
it can lie on the floor. Per mounting hole, from below: M3 × 6 button head, plate, the 5 mm
male-female standoff (stud up), PCB, M3 nut on the stud. The standoffs and screws are the ones
under the back plate, so nothing new is needed but the nuts. The screw heads sit in
counterbores, so the plate lies flat. The plate is the board outline plus 1 mm, 2.4 mm thick,
with 4.2 mm bosses under the holes. That puts the PCB top 10.8 mm off the floor.

Without a front plate, the stomp goes through the switch into the PCB. Two ribs under the
switch, beside its pins (1.1 mm from the pads), stop 0.2 mm under the PCB, so the board bends
at most that far before it rests on the plate. The script checks the ribs against every pad on
the board.

`uv run --group dev mech/bottom.py` writes `mech/out/bottom_plate.stl` and the check renders
`bottom_plate_{top,bottom,module}.png`. Print it flat, underside down, without supports: the
hole above each counterbore starts with two 0.2 mm bridging layers (a slot, then a square).

## Open items

- [x] **PBS24-202P contacts:** pin 2 is common, 1–2 closed at rest, 2–3 closed when pressed.
- [x] **PBS24-202P row spacing:** the rows are 7.2 mm apart, not 4.65 mm. Footprint fixed in
      `pcb/` and `pcb-jlc/`, and SW1 moved so the first boards stay compatible.
- [ ] **LED:** must be common anode. Check the lead order against the footprint.
- [x] **Transistors:** the delivered 2N2222As are E-B-C from the flat side (checked with hFE), matching the footprint.
- [ ] **SMD board, first JLC order:** check the part orientations in JLC's placement preview
      (see [Ordering at JLCPCB](#ordering-at-jlcpcb)), and plug a cable into one board before
      fitting the rest, to confirm the box header's notch direction.
- [ ] **SMD box header stock:** C56143593 had 230 in stock (2 per board). If it runs out, use
      C41376027 (same land pattern, 8.9 mm, about 2900 in stock); it has no JLC footprint, so
      check its rotation in the preview carefully.
- [ ] **Front plate:** before cutting the whole set, cut a one-module test piece
      (`uv run mech/plates.py 1`) and check the switch, LED and standoff fit.
- [ ] **Plate material:** choose it, and rerun the generator with `--panel-thickness` if it
      isn't 3 mm.
