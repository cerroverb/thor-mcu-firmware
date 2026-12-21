/* Android link (USART1) frame helpers. The names are inferred from the code
   order (after usart_word_length_set, before printf). */
#include "board.h"

/* frame sequence number, 1 to 255 */
int mcu_frame_seq;

/* Frame head: A5 D3 5A 3D, seq, cmd, payload length (little endian, unaligned). The length is read as one
   packed 16-bit field: two byte reads combined in C give the same loads, but then clang 6.18 folds the
   end == 5 test of the checksum loop into its trip count (subs), which the firmware does not. */
struct frame_head {
    unsigned int header;
    unsigned char seq;
    unsigned char cmd;
    unsigned short length;
} __attribute__((packed));

void waiting_queue_process(void)
{
    if (send_queue.read != send_queue.write) {
        processWaitingData(send_queue.cmd[send_queue.read]);
        send_queue.read++;
        if (send_queue.read > 15)
            send_queue.read = 0;
    }
}

void write_frame(uint8_t *frame, uint16_t checksum_index)
{
    uint16_t i;
    uint16_t end;
    unsigned int n;
    int checksum;

    if (uart_frame_mute == FRAME_MUTED)
        return;
    if (mcu_frame_seq > FRAME_SEQ_MAX - 1)
        mcu_frame_seq = 1;
    else
        mcu_frame_seq++;
    frame[FRAME_SEQ] = mcu_frame_seq;
    end = ((struct frame_head *)frame)->length + FRAME_DATA;
    checksum = 0;
    for (i = FRAME_SEQ; i < end; i++)
        checksum ^= frame[i];
    frame[checksum_index] = checksum;
#if MOD_TX_DMA
    if (checksum_index < USART1_DMA_TX_SIZE) {
        uart1_send_frame_dma(frame, checksum_index + 1);
        return;
    }
#endif
    for (n = 0; n < (uint16_t)(checksum_index + 1); n++)
        uart1_send_byte(frame[n]);
}
