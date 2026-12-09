// AI Energy Management & Battery-Free PCM Cooling Dispatch FSM (Verilog HDL)
// Temperatures are signed tenths of degC (e.g. 45 = 4.5 C, -40 = -4.0 C).
module solar_chill_ai_fsm #(
    parameter signed [11:0] TARGET_TEMP_MIN_TENTHS = 12'sd30,   // 3.0 C
    parameter signed [11:0] TARGET_TEMP_MAX_TENTHS = 12'sd60,   // 6.0 C
    parameter signed [11:0] PCM_MIN_CHARGE_TENTHS  = -12'sd40,  // -4.0 C
    parameter        [9:0]  MIN_SOLAR_WATTS_COMP   = 10'd45,
    parameter        [9:0]  SURPLUS_SOLAR_WATTS    = 10'd135,
    parameter        [15:0] MIN_COMP_OFF_TICKS     = 16'd36   // anti-short-cycling guard
) (
    input  wire               clk,
    input  wire               rst,
    input  wire signed [11:0] chamber_temp_tenths,
    input  wire signed [11:0] pcm_temp_tenths,
    input  wire        [9:0]  solar_power_w,
    input  wire               door_open,
    output reg         [6:0]  compressor_duty_pct,
    output reg         [6:0]  fan_duty_pct,
    output reg         [1:0]  mode
);
    // Operating Modes:
    // 2'b00 = SOLAR_PCM_CHARGE, 2'b01 = SOLAR_DIRECT_COOL,
    // 2'b10 = PCM_THERMAL_HOLD, 2'b11 = STANDBY_SAFE
    localparam [1:0] M_PCM_CHARGE  = 2'b00;
    localparam [1:0] M_DIRECT_COOL = 2'b01;
    localparam [1:0] M_PCM_HOLD    = 2'b10;
    localparam [1:0] M_STANDBY     = 2'b11;

    reg        comp_running = 1'b0;
    reg [15:0] off_ticks    = MIN_COMP_OFF_TICKS;

    wire can_restart = comp_running || (off_ticks >= MIN_COMP_OFF_TICKS);

    reg        [6:0] next_comp;
    reg        [6:0] next_fan;
    reg        [1:0] next_mode;

    always @(*) begin
        next_comp = 7'd0;
        next_fan  = 7'd20;
        next_mode = M_STANDBY;

        if ((solar_power_w >= SURPLUS_SOLAR_WATTS) && (pcm_temp_tenths > PCM_MIN_CHARGE_TENTHS)) begin
            next_mode = M_PCM_CHARGE;
            next_fan  = door_open ? 7'd30 : 7'd75;
            if (can_restart) begin
                next_comp = (chamber_temp_tenths > TARGET_TEMP_MAX_TENTHS) ? 7'd95 : 7'd80;
            end
        end else if ((solar_power_w >= MIN_SOLAR_WATTS_COMP) && (chamber_temp_tenths > TARGET_TEMP_MIN_TENTHS)) begin
            next_mode = M_DIRECT_COOL;
            next_fan  = door_open ? 7'd25 : 7'd60;
            if (can_restart) begin
                next_comp = (chamber_temp_tenths > TARGET_TEMP_MAX_TENTHS) ? 7'd85 : 7'd50;
            end
        end else if (chamber_temp_tenths > (TARGET_TEMP_MAX_TENTHS - 12'sd5)) begin
            next_mode = M_PCM_HOLD;
            next_comp = 7'd0;
            next_fan  = 7'd78;
        end else begin
            next_mode = M_STANDBY;
            next_comp = 7'd0;
            next_fan  = 7'd15;
        end
    end

    always @(posedge clk) begin
        if (rst) begin
            compressor_duty_pct <= 7'd0;
            fan_duty_pct        <= 7'd20;
            mode                <= M_STANDBY;
            comp_running        <= 1'b0;
            off_ticks           <= MIN_COMP_OFF_TICKS;
        end else begin
            compressor_duty_pct <= next_comp;
            fan_duty_pct        <= next_fan;
            mode                <= next_mode;

            if (next_comp > 7'd0) begin
                comp_running <= 1'b1;
                off_ticks    <= 16'd0;
            end else begin
                comp_running <= 1'b0;
                if (off_ticks < MIN_COMP_OFF_TICKS) begin
                    off_ticks <= off_ticks + 16'd1;
                end
            end
        end
    end
endmodule
