Stock report rate on the Thor, 2026-12-20. Armada 20261218.f5af3ab, kernel 7.2.6, MCU application V02.09.001.01 of 2025-09-05, never flashed.

1. Passive count with the running rsinput module. The host UART (qcom_geni_serial_uart2) took 1074 to 1075 interrupts per 5 s in three windows.
2. armada-rsinput branch mcu-update (patches 1325 to 1328) loaded with mcu_update=1, no update step written. report_rate read 214, 215 and 215 per second, the UART took 222, 216 and 219 interrupts in the same 1 s windows. On the Thor one UART interrupt is about one report.

Result. The stock Thor sends about 215 reports per second. The emulator model in mod/test/run_tests.py is calibrated on this rate.
