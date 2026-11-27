// SPDX-License-Identifier: Apache-2.0
`default_nettype none

// ============================================================================
// ECM + FIFO 4x4 - Tiny Tapeout GF180MCU
// Autor del proyecto ECM: Julio Cesar Barajas Cortes
// Reloj: 50 MHz
// ============================================================================
// ENTRADAS DEDICADAS (8 de 8)
// ui_in[0]   = CKP del ECM
// ui_in[1]   = Star (habilitacion del ECM)
// ui_in[5:2] = Dato de entrada de la FIFO [3:0]
// ui_in[6]   = WRITE de la FIFO
// ui_in[7]   = READ de la FIFO
//
// SALIDAS DEDICADAS (8 de 8)
// uo_out[0]  = Inyector 1
// uo_out[1]  = Inyector 2
// uo_out[2]  = Inyector 3
// uo_out[3]  = Inyector 4
// uo_out[4]  = Bomba
// uo_out[5]  = FIFO full
// uo_out[6]  = FIFO empty
// uo_out[7]  = FIFO read_valid
//
// PINES BIDIRECCIONALES (7 utilizados como salida, 1 libre)
// uio_out[3:0] = FIFO data_out[3:0]
// uio_out[6:4] = FIFO used[2:0] (cantidad de posiciones ocupadas)
// uio[7]       = libre, en alta impedancia
// uio_oe        = 8'b0111_1111
//
// rst_n: reset global activo en bajo.
// ena: senal de infraestructura, no usada para cambiar el comportamiento.
// ============================================================================

module tt_um_ecm_fifo (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
    // ECM
    wire iny1;
    wire iny2;
    wire iny3;
    wire iny4;
    wire bomba;
    wire star_habilitado;

    // FIFO
    wire [3:0] fifo_data_out;
    wire [2:0] fifo_used;
    wire fifo_full;
    wire fifo_empty;
    wire fifo_read_valid;

    assign star_habilitado = ui_in[1] & rst_n;

    control_inyectores #(
        .CLK_HZ(50000000)
    ) u_ecm (
        .clk       (clk),
        .ckp       (ui_in[0]),
        .Star      (star_habilitado),
        .inyector1 (iny1),
        .inyector2 (iny2),
        .inyector3 (iny3),
        .inyector4 (iny4),
        .bomba     (bomba)
    );

    fifo_4x4 u_fifo (
        .clk        (clk),
        .rst_n      (rst_n),
        .data_in    (ui_in[5:2]),
        .write_en   (ui_in[6]),
        .read_en    (ui_in[7]),
        .data_out   (fifo_data_out),
        .full       (fifo_full),
        .empty      (fifo_empty),
        .read_valid (fifo_read_valid),
        .used       (fifo_used)
    );

    // Todas las salidas del ECM y los tres indicadores de la FIFO.
    assign uo_out = {
        fifo_read_valid, fifo_empty, fifo_full,
        bomba, iny4, iny3, iny2, iny1
    };

    // Datos leidos y cantidad de elementos de la FIFO.
    assign uio_out = {1'b0, fifo_used, fifo_data_out};
    assign uio_oe  = 8'b0111_1111;

    // Evita advertencias por senales intencionalmente sin utilizar.
    wire _unused = &{ena, uio_in, 1'b0};
endmodule

// ============================================================================
// ECM - Control secuencial de cuatro inyectores y bomba
// Se conserva la logica funcional original proporcionada.
// ============================================================================
module control_inyectores #(
    parameter integer CLK_HZ = 50000000
)(
    input  wire clk,
    input  wire ckp,
    input  wire Star,
    output wire inyector1,
    output wire inyector2,
    output wire inyector3,
    output wire inyector4,
    output wire bomba
);
    // Tiempos del codigo ECM original.
    localparam integer T_INYECCION = (CLK_HZ / 1000) * 3;
    localparam integer T_CEBADO    = 2 * CLK_HZ;
    localparam integer T_SIN_CKP   = 3 * CLK_HZ;

    localparam integer W_INY =
        (T_INYECCION > 1) ? $clog2(T_INYECCION + 1) : 1;
    localparam integer W_CEBADO =
        (T_CEBADO > 1) ? $clog2(T_CEBADO + 1) : 1;
    localparam integer W_SINCKP =
        (T_SIN_CKP > 1) ? $clog2(T_SIN_CKP + 1) : 1;

   
    // Constantes intermedias de 32 bits
    localparam integer LIM_CEBADO_INT =
        T_CEBADO - 1;

    localparam integer LIM_SINCKP_INT =
        T_SIN_CKP - 1;

    // Constantes ajustadas al ancho de los contadores
    localparam [W_INY-1:0] T_INY_AJUSTADO =
        T_INYECCION[W_INY-1:0];

    localparam [W_CEBADO-1:0] LIM_CEBADO =
        LIM_CEBADO_INT[W_CEBADO-1:0];

    localparam [W_SINCKP-1:0] LIM_SINCKP =
        LIM_SINCKP_INT[W_SINCKP-1:0];


    // Sincronizacion y deteccion de flanco ascendente de CKP.
    reg ckp_meta;
    reg ckp_sync;
    reg ckp_anterior;
    wire pulso_ckp = ckp_sync && !ckp_anterior;

    // Un inyector por turno cada 30 flancos ascendentes de CKP.
    reg [4:0] contador_ckp;
    reg [1:0] turno;
    reg [W_INY-1:0] tiempo_iny1;
    reg [W_INY-1:0] tiempo_iny2;
    reg [W_INY-1:0] tiempo_iny3;
    reg [W_INY-1:0] tiempo_iny4;

    // Vigilancia de CKP y cebado inicial de bomba.
    reg [W_SINCKP-1:0] contador_sin_ckp;
    reg ckp_vigente;
    reg [W_CEBADO-1:0] contador_cebado;
    reg iniciado;
    reg cebado;

    assign inyector1 = Star && (tiempo_iny1 != 0);
    assign inyector2 = Star && (tiempo_iny2 != 0);
    assign inyector3 = Star && (tiempo_iny3 != 0);
    assign inyector4 = Star && (tiempo_iny4 != 0);
    assign bomba     = Star && (!iniciado || cebado || ckp_vigente);

    always @(posedge clk or negedge Star) begin
        if (!Star) begin
            ckp_meta         <= 1'b0;
            ckp_sync         <= 1'b0;
            ckp_anterior     <= 1'b0;
            contador_ckp     <= 5'd0;
            turno            <= 2'd0;
            tiempo_iny1      <= 0;
            tiempo_iny2      <= 0;
            tiempo_iny3      <= 0;
            tiempo_iny4      <= 0;
            contador_sin_ckp <= 0;
            ckp_vigente      <= 1'b0;
            contador_cebado  <= 0;
            iniciado         <= 1'b0;
            cebado           <= 1'b0;
        end else begin
            ckp_meta     <= ckp;
            ckp_sync     <= ckp_meta;
            ckp_anterior <= ckp_sync;

            if (tiempo_iny1 != 0)
                tiempo_iny1 <= tiempo_iny1 - 1'b1;
            if (tiempo_iny2 != 0)
                tiempo_iny2 <= tiempo_iny2 - 1'b1;
            if (tiempo_iny3 != 0)
                tiempo_iny3 <= tiempo_iny3 - 1'b1;
            if (tiempo_iny4 != 0)
                tiempo_iny4 <= tiempo_iny4 - 1'b1;

            if (pulso_ckp) begin
                if (contador_ckp == 5'd29) begin
                    contador_ckp <= 5'd0;
                    case (turno)
                        2'd0: tiempo_iny1 <= T_INY_AJUSTADO;
                        2'd1: tiempo_iny2 <= T_INY_AJUSTADO;
                        2'd2: tiempo_iny3 <= T_INY_AJUSTADO;
                        2'd3: tiempo_iny4 <= T_INY_AJUSTADO;
                    endcase
                    turno <= turno + 1'b1;
                end else begin
                    contador_ckp <= contador_ckp + 1'b1;
                end
            end

            if (pulso_ckp) begin
                contador_sin_ckp <= 0;
                ckp_vigente      <= 1'b1;
            end else if (ckp_vigente) begin
                if (contador_sin_ckp >= LIM_SINCKP) begin
                    contador_sin_ckp <= 0;
                    ckp_vigente      <= 1'b0;
                end else begin
                    contador_sin_ckp <= contador_sin_ckp + 1'b1;
                end
            end

            if (!iniciado) begin
                iniciado        <= 1'b1;
                cebado          <= 1'b1;
                contador_cebado <= 0;
            end else if (cebado) begin
                if (contador_cebado >= LIM_CEBADO) begin
                    cebado <= 1'b0;
                end else begin
                    contador_cebado <= contador_cebado + 1'b1;
                end
            end
        end
    end
endmodule

// ============================================================================
// FIFO de 4 posiciones x 4 bits
// Mantiene prioridad/condiciones de lectura y escritura del codigo original.
// ============================================================================
module fifo_4x4 (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [3:0] data_in,
    input  wire       write_en,
    input  wire       read_en,
    output wire [3:0] data_out,
    output wire       full,
    output wire       empty,
    output wire       read_valid,
    output wire [2:0] used
);
    reg [3:0] mem [0:3];
    reg [1:0] wr_ptr;
    reg [1:0] rd_ptr;
    reg [2:0] used_reg;
    reg [3:0] data_out_reg;
    reg       read_valid_reg;

    wire do_write = write_en && !full;
    wire do_read  = read_en && !empty;

    assign full       = (used_reg == 3'd4);
    assign empty      = (used_reg == 3'd0);
    assign used       = used_reg;
    assign data_out   = data_out_reg;
    assign read_valid = read_valid_reg;

    always @(posedge clk) begin
        if (!rst_n) begin
            wr_ptr         <= 2'd0;
            rd_ptr         <= 2'd0;
            used_reg       <= 3'd0;
            data_out_reg   <= 4'd0;
            read_valid_reg <= 1'b0;
        end else begin
            read_valid_reg <= do_read;

            if (do_write) begin
                mem[wr_ptr] <= data_in;
                wr_ptr      <= wr_ptr + 2'd1;
            end
            if (do_read) begin
                data_out_reg <= mem[rd_ptr];
                rd_ptr       <= rd_ptr + 2'd1;
            end
            case ({do_write, do_read})
                2'b10: used_reg <= used_reg + 3'd1;
                2'b01: used_reg <= used_reg - 3'd1;
                default: used_reg <= used_reg;
            endcase
        end
    end
endmodule

`default_nettype wire
