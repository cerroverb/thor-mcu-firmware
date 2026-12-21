Group startup holds the vector table, Reset_Handler and the default handlers, assembled with armasm.

- startup_gd32e23x.s is the GigaDevice GD32E23x startup file V1.0.0 (2019-2-19, BSD-3-Clause) from https://github.com/KemGong/GD32_TIMER2_PWM_DMA/blob/b22398cb3cf57b867a9551db3c89d7e661a655ec/Firmware/CMSIS/GD/GD32E23x/Source/ARM/startup_gd32e23x.s, unchanged apart from Stack_Size 0x800 (was 0x400).
- Stack_Size 0x800 comes from the image. The initial SP 0x20001120 is the end of ZI, 0x800 above the last app variable (0x20000920). Heap_Size cannot be read from the image because armlink removes the unreferenced heap section.
- The image vector table is the table of this file word for word (51 entries up to I2C1_ER at 0x080028c8). The code after the table (Reset_Handler 0x080028e0, the weak B . handlers, Default_Handler 0x080028f2, the pool with SystemInit and __main) assembles to the image bytes.
- The C handlers use the GD32 names of this file. ADC_CMP_IRQHandler (IRQ12), TIMER2_IRQHandler (IRQ16), USART0_IRQHandler (IRQ27, debug console) and USART1_IRQHandler (IRQ28, Android link). Their ASCII order keeps every function at its image address.
- Assembled as Keil does it, armasm --cpu=Cortex-M0 --apcs=interwork --pd "__MICROLIB SETA 1".
