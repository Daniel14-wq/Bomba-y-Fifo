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

    wire iny1, iny2, iny3, iny4, bomba;
    wire star_habilitado;

    wire [3:0] fifo_data_out;
    wire [2:0] fifo_used;
    wire fifo_full;
    wire fifo_empty;
    wire fifo_read_valid;

    assign star_habilitado = ui_in[1] & rst_n;

    control_inyectores #(
        .CLK_HZ(50000000)
    ) u_ecm (
        .clk(clk),
        .ckp(ui_in[0]),
        .Star(star_habilitado),
        .inyector1(iny1),
        .inyector2(iny2),
        .inyector3(iny3),
        .inyector4(iny4),
        .bomba(bomba)
    );

    fifo_4x4 u_fifo (
        .clk(clk),
        .rst_n(rst_n),
        .data_in(ui_in[5:2]),
        .write_en(ui_in[6]),
        .read_en(ui_in[7]),
        .data_out(fifo_data_out),
        .full(fifo_full),
        .empty(fifo_empty),
        .read_valid(fifo_read_valid),
        .used(fifo_used)
    );

    assign uo_out = {
        fifo_read_valid,
        fifo_empty,
        fifo_full,
        bomba,
        iny4, iny3, iny2, iny1
    };

    assign uio_out = {
        1'b0,
        fifo_used,
        fifo_data_out
    };

    assign uio_oe = 8'b0111_1111;

    wire _unused = &{ena, uio_in, 1'b0};

endmodule
