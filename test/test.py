# SPDX-License-Identifier: Apache-2.0
"""Pruebas de pines del ECM + FIFO 4x4 para Tiny Tapeout GF180MCU.

Traduccion del testbench Verilog suministrado por el autor a Cocotb.
Este archivo usa EXCLUSIVAMENTE pines externos, de modo que puede ejecutarse
sobre el RTL y sobre la netlist Gate Level (GATES=yes).

Las duraciones reales de 2 y 3 s de la bomba se prueban opcionalmente con
RUN_REAL_TIMERS=1 (costoso: cientos de millones de ciclos). Las pruebas
aceleradas por escritura de registros internos se conservan en
active_hdl/tb_ecm_fifo.v, porque no aplican a Gate Level.
"""

import os
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time

CLK_NS = 20
PULSE_INJECTION_NS = 3_000_000


def outputs(dut):
    return int(dut.uo_out.value)


def io_outputs(dut):
    return int(dut.uio_out.value)


def count(dut):
    return (io_outputs(dut) >> 4) & 0x7


def injectors(dut):
    return outputs(dut) & 0x0F


def pump(dut):
    return (outputs(dut) >> 4) & 1


async def cycle(dut, n=1):
    for _ in range(n):
        await RisingEdge(dut.clk)
    # No leer las salidas en la misma region de simulacion que el flanco.
    await Timer(2, unit="ns")


async def write_fifo(dut, data):
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02 | ((data & 0xF) << 2) | 0x40
    await cycle(dut)
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02


async def read_fifo(dut, expected):
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x82
    await cycle(dut)
    assert (io_outputs(dut) & 0xF) == expected, (
        f"FIFO: esperado 0x{expected:X}; leido 0x{io_outputs(dut) & 0xF:X}"
    )
    assert (outputs(dut) & 0x80) != 0, "READ_VALID debe activarse"
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02


async def ckp_pulse(dut):
    # Entrada CKP sincronizada por 2 flip-flops; 5 ciclos por nivel.
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x03
    await cycle(dut, 5)
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02
    await cycle(dut, 5)


async def at_time_ns(target_ns):
    """Avanza hasta tiempo absoluto en ns, sin pasos Python por cada ciclo."""
    now_ns = int(get_sim_time(unit="ns"))
    wait = target_ns - now_ns
    assert wait > 0, f"Tiempo objetivo {target_ns} ya paso (ahora {now_ns})"
    await Timer(wait, unit="ns")


@cocotb.test()
async def test_ecm_fifo(dut):
    dut._log.info("=== ECM + FIFO 4x4 / TT GF180 / 50 MHz ===")
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.clk.value = 0
    # Reloj GPI ejecutado en C para acelerar el intervalo de 3 ms.
    cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns", impl="gpi").start())

    await cycle(dut, 5)
    assert int(dut.uio_oe.value) == 0x7F, "uio[6:0] deben ser salidas"
    assert (outputs(dut) & 0x40) != 0, "EMPTY=1 despues de reset"
    assert count(dut) == 0, "USED=0 despues de reset"
    assert (outputs(dut) & 0x1F) == 0, "ECM apagado durante reset"

    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    dut.ui_in.value = 0x02  # Star=1
    await cycle(dut)
    assert pump(dut) == 1, "Bomba no entra a cebado inicial"
    assert injectors(dut) == 0, "Inyectores activos sin CKP"
    dut._log.info("[OK] Reset global y cebado inicial")

    # FIFO: cuatro escrituras, FULL y escritura rechazada.
    for data in (0xA, 0xB, 0xC, 0xD):
        await write_fifo(dut, data)
    assert (outputs(dut) & 0x20) != 0, "FULL=1 tras 4 escrituras"
    assert count(dut) == 4, "USED=4 tras 4 escrituras"
    await write_fifo(dut, 0xE)
    assert count(dut) == 4, "Se acepto escritura con FIFO llena"

    # FIFO: lecturas en orden, EMPTY, lectura en vacio.
    for data in (0xA, 0xB, 0xC, 0xD):
        await read_fifo(dut, data)
    assert (outputs(dut) & 0x40) != 0, "EMPTY=1 tras 4 lecturas"
    assert count(dut) == 0, "USED=0 tras 4 lecturas"
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x82
    await cycle(dut)
    assert (outputs(dut) & 0x80) == 0, "READ_VALID=0 leyendo vacio"
    assert (io_outputs(dut) & 0xF) == 0xD, "DATA_OUT no conserva dato"
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02

    # FIFO: lectura + escritura simultaneas con ocupacion intermedia.
    await write_fifo(dut, 0x5)
    await write_fifo(dut, 0x6)
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02 | (0x7 << 2) | 0xC0
    await cycle(dut)
    assert (io_outputs(dut) & 0xF) == 0x5, "Lectura simultanea incorrecta"
    assert count(dut) == 2, "USED cambia con lectura/escritura simultaneas"
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02
    await read_fifo(dut, 0x6)
    await read_fifo(dut, 0x7)
    assert (outputs(dut) & 0x40) != 0, "FIFO debe quedar vacia"
    dut._log.info("[OK] FIFO: full/empty/used/orden/read_valid/simultaneidad")

    # ECM: 120 flancos (un inyector nuevo cada 30).
    # Guardar el instante de confirmacion (al final del pulso CKP, ~100 ns
    # despues del inicio del pulso de inyeccion).
    marks_ns = []
    for n in range(1, 121):
        await ckp_pulse(dut)
        if n % 30 == 0:
            idx = n // 30 - 1
            assert injectors(dut) & (1 << idx), (
                f"El inyector {idx + 1} no se activo en CKP #{n}"
            )
            marks_ns.append(int(get_sim_time(unit="ns")))
            dut._log.info("[OK] Inyector %d activo despues de %d CKP", idx + 1, n)
    assert injectors(dut) == 0xF, "Los cuatro inyectores deben estar activos"
    assert pump(dut) == 1, "Bomba apagada aun con CKP vigente"

    # Inyeccion: cada pulso nominal dura EXACTAMENTE 150000 ciclos = 3 ms.
    # Para ser util en Gate Level, verificar unos 200 ns antes/despues
    # del instante teorico de bajada (tolera retardos de propagacion).
    for i, stamp in enumerate(marks_ns):
        await at_time_ns(stamp + PULSE_INJECTION_NS - 200)
        assert injectors(dut) & (1 << i), (
            f"Inyector {i + 1} termino antes de 3 ms"
        )
        await at_time_ns(stamp + PULSE_INJECTION_NS + 200)
        assert not (injectors(dut) & (1 << i)), (
            f"Inyector {i + 1} no termino despues de 3 ms"
        )
        dut._log.info("[OK] Inyector %d: duracion cercana a 3 ms", i + 1)
    assert injectors(dut) == 0, "Los cuatro inyectores deben terminar"

    # Bomba: salida sigue activa por CKP vigente, aunque los inyectores
    # hayan terminado. El cebado de 2 s aun continua a este tiempo.
    assert pump(dut) == 1, "Bomba se apago prematuramente"

    # Opcion de tiempos reales. No se fuerza ningun registro interno.
    # Son ~160 millones de ciclos adicionales: usar solo si es necesario.
    if os.environ.get("RUN_REAL_TIMERS") == "1":
        await Timer(2_100_000_000, unit="ns")
        assert pump(dut) == 1, "Bomba debe seguir activa por CKP vigente"
        await Timer(1_100_000_000, unit="ns")
        assert pump(dut) == 0, "Bomba debe apagarse tras >3 s sin CKP"
        dut._log.info("[OK] Bomba: temporizadores reales 2 s / 3 s")

    # Star=0 reinicia ECM y NO reinicia FIFO.
    await write_fifo(dut, 0xC)
    assert count(dut) == 1
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x00
    await Timer(2, unit="ns")
    assert (outputs(dut) & 0x1F) == 0, "Star bajo no apago ECM"
    assert count(dut) == 1, "Star bajo borro FIFO"
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x02
    await cycle(dut)
    assert pump(dut) == 1, "Star alto no reinicio cebado"
    await read_fifo(dut, 0xC)

    # Reset global limpia ambos bloques.
    await write_fifo(dut, 0xE)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 0
    await cycle(dut)
    assert (outputs(dut) & 0x1F) == 0, "Reset global no apago ECM"
    assert (outputs(dut) & 0x40) != 0, "Reset global no activo EMPTY"
    assert count(dut) == 0, "Reset global no limpio USED"
    assert (io_outputs(dut) & 0x0F) == 0, "Reset global no limpio DATA_OUT"
    dut._log.info("RESULTADO: TODAS LAS PRUEBAS EXTERNAS PASARON")

