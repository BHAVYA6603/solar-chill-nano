// 0-100% PWM Driver for DC Compressor and Circulation Fan
module pwm_driver (
    input  wire       clk,
    input  wire       rst,
    input  wire [6:0] duty_pct,
    output reg        pwm_out
);
    reg [6:0] cnt = 7'd0;

    always @(posedge clk) begin
        if (rst) begin
            cnt     <= 7'd0;
            pwm_out <= 1'b0;
        end else begin
            cnt     <= (cnt >= 7'd99) ? 7'd0 : (cnt + 7'd1);
            pwm_out <= (cnt < duty_pct);
        end
    end
endmodule
