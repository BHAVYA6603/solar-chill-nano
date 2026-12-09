`timescale 1ns/1ps

module solar_chill_tb;
    reg               clk = 1'b0;
    reg               rst = 1'b1;
    reg signed [11:0] ds18b20_temp_tenths = 12'sd55;
    reg signed [11:0] dht22_temp_tenths   = 12'sd56;
    reg signed [11:0] pcm_temp_tenths     = 12'sd10;
    reg        [9:0]  solar_power_w       = 10'd0;
    reg        [7:0]  solar_curr_deci_a   = 8'd0;
    reg               door_open           = 1'b0;

    wire       compressor_pwm;
    wire       fan_pwm;
    wire [6:0] compressor_duty_pct;
    wire [6:0] fan_duty_pct;
    wire [1:0] mode;
    wire       fault_active;
    wire [1:0] alert_code;

    solar_chill_top #(
        .MIN_COMP_OFF_TICKS (16'd4)
    ) dut (
        .clk                 (clk),
        .rst                 (rst),
        .ds18b20_temp_tenths (ds18b20_temp_tenths),
        .dht22_temp_tenths   (dht22_temp_tenths),
        .pcm_temp_tenths     (pcm_temp_tenths),
        .solar_power_w       (solar_power_w),
        .solar_curr_deci_a   (solar_curr_deci_a),
        .door_open           (door_open),
        .compressor_pwm      (compressor_pwm),
        .fan_pwm             (fan_pwm),
        .compressor_duty_pct (compressor_duty_pct),
        .fan_duty_pct        (fan_duty_pct),
        .mode                (mode),
        .fault_active        (fault_active),
        .alert_code          (alert_code)
    );

    always #5 clk = ~clk;

    initial begin
        #30 rst = 1'b0;

        // 1. Midday peak solar -> SOLAR_PCM_CHARGE (mode 00)
        solar_power_w     = 10'd240;
        solar_curr_deci_a = 8'd88;
        #120;

        // 2. Nighttime zero solar + warm drift -> PCM_THERMAL_HOLD (mode 10)
        solar_power_w       = 10'd0;
        solar_curr_deci_a   = 8'd0;
        ds18b20_temp_tenths = 12'sd62;
        dht22_temp_tenths   = 12'sd63;
        #100;

        // 3. Sensor drift fault test (DS18B20 vs DHT22 > 2.5 C)
        dht22_temp_tenths = 12'sd95;
        #40;

        $finish;
    end
endmodule
