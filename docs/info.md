<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->


# ECM and FIFO 4x4

## How it works

This project integrates two independent digital
modules using a shared 50 MHz clock.

### ECM Controller

The ECM controls four fuel injector outputs
and one fuel pump output.

The CKP input is synchronized with the clock.

Every 30 rising edges of CKP, the controller
activates the next injector in sequence.

Each injector pulse lasts 3 milliseconds.

The fuel pump is activated for 2 seconds
during startup.

The pump remains active while valid CKP
activity is detected and turns off after
3 seconds without CKP activity.

### FIFO Memory

The FIFO has four storage positions,
each containing four bits.

It supports:
- Data writing and reading
- FULL and EMPTY status flags
- READ_VALID output
- Three-bit occupancy counter
- Simultaneous reading and writing

## How to test

Apply a 50 MHz clock and reset the design
by setting rst_n to 0.

### FIFO Test

1. Release the reset.
2. Write four values using ui[5:2].
3. Activate WRITE using ui[6].
4. Verify FULL becomes 1.
5. Activate READ using ui[7].
6. Verify the stored values are read
   in the original order.
7. Verify EMPTY becomes 1 after
   reading all four values.

### ECM Test

1. Set ui[1] to 1 to enable the ECM.
2. Apply CKP pulses to ui[0].
3. Verify injector 1 activates after
   30 rising CKP edges.
4. Verify injectors 2, 3 and 4 activate
   after 60, 90 and 120 edges.
5. Verify each injection pulse lasts 3 ms.
6. Verify the fuel pump starts during
   initialization.

## External hardware

The design can be tested with a digital
testbench. Physical injectors and fuel
pumps must not be connected directly to
the chip outputs.
