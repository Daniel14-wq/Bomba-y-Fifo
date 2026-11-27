# SPDX-License-Identifier: Apache-2.0
"""Prueba Cocotb de ECM + FIFO 4x4 para Tiny Tapeout GF180MCU.

Top Verilog: tt_um_ecm_fifo
Clock: 50 MHz

Nota: este test.py comprueba el pinout, el flujo FIFO y el orden de
activacion de inyectores. El testbench tb_ecm_fifo.v comprueba adicionalmente
el ancho real de 3 ms y los estados de los temporizadores de bomba.
"""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer


async def tick(dut, count=1):
    for _ in range(count):
        await RisingEdge(dut.clk)
    await Timer(1, unit="ns")  # Esperar a que se actualicen los registros.


async def write_fifo(dut, value):
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02 | ((value & 0xF) << 2) | 0x40
    await tick(dut)
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02


async def read_fifo(dut, expected):
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02 | 0x80
    await tick(dut)
    actual = int(dut.uio_out.value) & 0xF
    assert actual == expected, f"FIFO: esperado {expected:X}, recibido {actual:X}"
    assert ((int(dut.uo_out.value) >> 7) & 1) == 1, "READ_VALID no se activo"
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02


async def ckp_pulse(dut):
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x03   # CKP = 1, Star = 1
    await tick(dut, 5)
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02   # CKP = 0, Star = 1
    await tick(dut, 5)


@cocotb.test()
async def test_ecm_fifo_unificado(dut):
    dut._log.info("INICIANDO TEST ECM + FIFO (50 MHz)")
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    dut.clk.value = 0
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())

    await tick(dut, 5)
    assert int(dut.uio_oe.value) == 0x7F, "Pinout uio_oe incorrecto"
    assert (int(dut.uo_out.value) & 0x40) != 0, "FIFO debe iniciar EMPTY"
    assert (int(dut.uio_out.value) & 0x7F) == 0, "FIFO no se reinicio"

    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    dut.ui_in.value = 0x02  # Star = 1
    await tick(dut, 2)
    assert (int(dut.uo_out.value) & 0x10) != 0, "Bomba no inicio cebado"
    assert (int(dut.uo_out.value) & 0x0F) == 0, "Inyectores activos sin CKP"
    dut._log.info("OK: reset y cebado inicial")

    # FIFO: llenar cuatro entradas.
    for value in (0xA, 0xB, 0xC, 0xD):
        await write_fifo(dut, value)
    assert (int(dut.uo_out.value) & 0x20) != 0, "FULL debe ser 1"
    assert ((int(dut.uio_out.value) >> 4) & 0x7) == 4, "USED debe ser 4"
    await write_fifo(dut, 0xE)  # Intento de escribir cuando FULL.
    assert ((int(dut.uio_out.value) >> 4) & 0x7) == 4

    for expected in (0xA, 0xB, 0xC, 0xD):
        await read_fifo(dut, expected)
    assert (int(dut.uo_out.value) & 0x40) != 0, "EMPTY debe ser 1"
    assert ((int(dut.uio_out.value) >> 4) & 0x7) == 0, "USED debe ser 0"
    dut._log.info("OK: FIFO lectura/escritura/full/empty")

    # Comprobar lectura en vacio.
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x82
    await tick(dut)
    assert (int(dut.uo_out.value) & 0x80) == 0, "READ_VALID debe ser 0 en EMPTY"
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02

    # Lectura y escritura simultaneas con dos palabras almacenadas.
    await write_fifo(dut, 0x5)
    await write_fifo(dut, 0x6)
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02 | (0x7 << 2) | 0xC0
    await tick(dut)
    assert (int(dut.uio_out.value) & 0xF) == 0x5
    assert ((int(dut.uio_out.value) >> 4) & 0x7) == 2
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02
    await read_fifo(dut, 0x6)
    await read_fifo(dut, 0x7)
    dut._log.info("OK: FIFO lectura/escritura simultanea")

    # ECM: 120 flancos CKP; al completar cada 30 aparece un nuevo inyector.
    for number in range(1, 121):
        await ckp_pulse(dut)
        if number % 30 == 0:
            channel = number // 30 - 1
            outputs = int(dut.uo_out.value)
            assert (outputs & (1 << channel)) != 0, (
                f"Inyector {channel + 1} no se activo con CKP #{number}"
            )
            dut._log.info("OK: inyector %d activado en CKP #%d", channel + 1, number)

    assert (int(dut.uo_out.value) & 0x0F) == 0x0F, "No se activaron los 4 inyectores"
    assert (int(dut.uo_out.value) & 0x10) != 0, "Bomba debio seguir encendida"
    dut._log.info("OK: secuencia ECM completa")

    # Star deshabilita solo el ECM; no borra informacion de la FIFO.
    await write_fifo(dut, 0xC)
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0
    await Timer(1, unit="ns")
    assert (int(dut.uo_out.value) & 0x1F) == 0, "Star=0 debe apagar ECM"
    assert ((int(dut.uio_out.value) >> 4) & 0x7) == 1, "Star=0 borro la FIFO"
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02
    await tick(dut)
    await read_fifo(dut, 0xC)
    dut._log.info("OK: independencia de Star y FIFO")

    # Reset global resetea ambos bloques.
    await write_fifo(dut, 0xE)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 0
    await tick(dut)
    assert (int(dut.uo_out.value) & 0x1F) == 0
    assert (int(dut.uo_out.value) & 0x40) != 0
    assert (int(dut.uio_out.value) & 0x7F) == 0
    dut._log.info("PRUEBA COMPLETA: ECM + FIFO OK")
