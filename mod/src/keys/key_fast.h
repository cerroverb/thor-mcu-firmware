/* SPDX-License-Identifier: BSD-3-Clause */
/* Eager key debounce after AYNThorOS/thor-gamepad-mcu 8b3df3f src/keys.c and debounce_update in src/stickmath.c; (c) 2026 The ThorOS Project, see ../recovery/LICENSE-ThorOS */
#ifndef KEY_FAST_H
#define KEY_FAST_H

void key_tick(void);
void key_frame_window_open(void);
void key_report_send(void);

#endif
