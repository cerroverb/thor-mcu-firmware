#ifndef IIC_H
#define IIC_H

#include <stdint.h>

void delay_us(uint16_t count);

void iic_ack(void);
void iic_ack_dual(void);
void iic_nack(void);
void iic_nack_dual(void);
int iic_read_byte(void);
void iic_read_byte_dual(uint8_t *left, uint8_t *right);
void iic_send_byte(uint8_t txd);
void iic_send_byte_dual(uint8_t txd);
void iic_start(void);
void iic_start_dual(void);
void iic_stop(void);
void iic_stop_dual(void);
uint8_t iic_wait_ack(void);
uint8_t iic_wait_ack_dual(void);

#endif
