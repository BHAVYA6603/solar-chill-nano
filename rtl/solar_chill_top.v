// Top-Level Solar Chill Nano Hardware Controller (Verilog HDL)
module solar_chill_top #(
    parameter [15:0] MIN_COMP_OFF_TICKS = 16'd36
) (
    input  wire               clk,
    input  wire               rst,
    input  wire signed [11:0] ds18b20_temp_tenths,
    input  wire signed [11:0] dht22_temp_tenths,
    input  wire signed [11:0] pcm_temp_tenths,
    input  wire        [9:0]  solar_power_w,
    input  wire        [7:0]  solar_curr_deci_a,
    input  wire               door_open,
    output wire               compressor_pwm,
    output wire               fan_pwm,
    output wire        [6:0]  compressor_duty_pct,
    output wire        [6:0]  fan_duty_pct,
    output wire        [1:0]  mode,
    output wire               fault_active,
    output wire        [1:0]  alert_code
);
    solar_chill_ai_fsm #(
        .MIN_COMP_OFF_TICKS (MIN_COMP_OFF_TICKS)
    ) u_ai_fsm (
        .clk                 (clk),
        .rst                 (rst),
        .chamber_temp_tenths (ds18b20_temp_tenths),
        .pcm_temp_tenths     (pcm_temp_tenths),
        .solar_power_w       (solar_power_w),
        .door_open           (door_open),
        .compressor_duty_pct (compressor_duty_pct),
        .fan_duty_pct        (fan_duty_pct),
        .mode                (mode)
    );

    pwm_driver u_comp_pwm (
        .clk      (clk),
        .rst      (rst),
        .duty_pct (compressor_duty_pct),
        .pwm_out  (compressor_pwm)
    );

    pwm_driver u_fan_pwm (
        .clk      (clk),
        .rst      (rst),
        .duty_pct (fan_duty_pct),
        .pwm_out  (fan_pwm)
    );

    maintenance_monitor u_maint (
        .clk                 (clk),
        .rst                 (rst),
        .ds18b20_temp_tenths (ds18b20_temp_tenths),
        .dht22_temp_tenths   (dht22_temp_tenths),
        .solar_curr_deci_a   (solar_curr_deci_a),
        .door_open           (door_open),
        .fault_active        (fault_active),
        .alert_code          (alert_code)
    );
endmodule
