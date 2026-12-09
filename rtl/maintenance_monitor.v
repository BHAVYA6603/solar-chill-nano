// Predictive Maintenance Fault Monitor (Sensor Drift, Overcurrent, Door Warm Fault)
module maintenance_monitor #(
    parameter signed [11:0] DRIFT_WARN_TENTHS = 12'sd25,  // 2.5 C DS18B20 vs DHT22
    parameter        [7:0]  OVERCURRENT_DECI_A = 8'd120, // 12.0 A
    parameter signed [11:0] DOOR_WARM_TENTHS   = 12'sd75   // 7.5 C
) (
    input  wire               clk,
    input  wire               rst,
    input  wire signed [11:0] ds18b20_temp_tenths,
    input  wire signed [11:0] dht22_temp_tenths,
    input  wire        [7:0]  solar_curr_deci_a,
    input  wire               door_open,
    output reg                fault_active,
    output reg         [1:0]  alert_code
);
    // alert_code: 2'b00=OK, 2'b01=SENSOR_DRIFT, 2'b10=OVERCURRENT, 2'b11=DOOR_OPEN_WARM
    wire signed [11:0] diff = ds18b20_temp_tenths - dht22_temp_tenths;
    wire        [11:0] abs_diff = diff[11] ? (~diff + 12'sd1) : diff;

    always @(posedge clk) begin
        if (rst) begin
            fault_active <= 1'b0;
            alert_code   <= 2'b00;
        end else if (abs_diff > DRIFT_WARN_TENTHS) begin
            fault_active <= 1'b1;
            alert_code   <= 2'b01;
        end else if (solar_curr_deci_a > OVERCURRENT_DECI_A) begin
            fault_active <= 1'b1;
            alert_code   <= 2'b10;
        end else if (door_open && (ds18b20_temp_tenths > DOOR_WARM_TENTHS)) begin
            fault_active <= 1'b1;
            alert_code   <= 2'b11;
        end else begin
            fault_active <= 1'b0;
            alert_code   <= 2'b00;
        end
    end
endmodule
