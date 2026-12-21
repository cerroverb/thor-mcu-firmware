/* Switches of the modified firmware (mod/README.md); all off builds the stock source, mod/build.sh sets them with -D. */
#ifndef MOD_CONFIG_H
#define MOD_CONFIG_H

/* Change 1: recovery layer (src/recovery). */
#ifndef MOD_RECOVERY
#define MOD_RECOVERY 0
#endif

/* Change 2: report frames sent by DMA so the stick read of the next report overlaps the send. */
#ifndef MOD_TX_DMA
#define MOD_TX_DMA 0
#endif

/* Change 2: bytes of the frame in flight left when joystick_process starts the stick read (Odin 3 value). */
#ifndef MOD_TX_LEAD_BYTES
#define MOD_TX_LEAD_BYTES 8
#endif

/* Change 2: holds the longest stock frame (sendCmdData0Buf, 65 bytes). */
#define USART1_DMA_TX_SIZE 72

/* Change 3: sub-command 0xF1 switches the USART1 rate (src/link); the image still starts at 115200. */
#ifndef MOD_LINK_SPEED
#define MOD_LINK_SPEED 0
#endif

/* Change 7: stick math in fixed point where its error bound proves the stock result, else the stock math (src/stick). */
#ifndef MOD_STICK_FAST
#define MOD_STICK_FAST 0
#endif

/* Change 8: keys sampled in SysTick, a key change sent at once in its own report frame (src/keys). */
#ifndef MOD_KEY_FAST
#define MOD_KEY_FAST 0
#endif

#if MOD_TX_DMA && !MOD_RECOVERY
#error "MOD_TX_DMA needs MOD_RECOVERY: no image without the recovery layer may be flashed"
#endif
#if MOD_LINK_SPEED && !MOD_TX_DMA
#error "MOD_LINK_SPEED is built on change 2 (MOD_TX_DMA): the switch waits for the DMA transmit path"
#endif
#if MOD_STICK_FAST && !MOD_RECOVERY
#error "MOD_STICK_FAST needs MOD_RECOVERY: no image without the recovery layer may be flashed"
#endif
#if MOD_KEY_FAST && !MOD_TX_DMA
#error "MOD_KEY_FAST is built on change 2 (MOD_TX_DMA): SysTick starts the key frame by DMA"
#endif

#endif
