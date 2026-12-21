#include <string.h>
#include "../include/odin3_mcu.h"
#include "../include/mod_config.h"

#if MOD_LINK_SPEED
/* no log in USART1_IRQHandler: formatting a line outlasts several received bytes, which USART1 then overwrites */
#define LOGE(fmt, ...) do { if (!__builtin_arm_rsr("ipsr")) { printf("E:%s(%d) " fmt, __func__, __LINE__, ##__VA_ARGS__); printf("\r\n"); } } while (0)
#else
#define LOGE(fmt, ...) do { printf("E:%s(%d) " fmt, __func__, __LINE__, ##__VA_ARGS__); printf("\r\n"); } while (0)
#endif

#define RX_DATA_MAX 280
#define SEND_PAYLOAD_MAX 56
#define TEST_DATA_MAX 272

/* receive status of the last frame (comm_rx.status) */
#define RX_STATUS_OK 1
#define RX_STATUS_CHECKSUM_ERROR 2

/* sub-command codes (payload[0] of a FRAME_CMD_COMMOD frame) are in odin3_mcu.h */
#define SET_PAR_REPORT 1            /* set_parameter data[0]: debounce and frame_rate follow */
#define SET_PAR_LENGTH 10           /* sub-command, SET_PAR_REPORT, debounce and frame_rate (big endian) */
#define APP_SIZE_KB 0x16            /* COMMOD_APP_SIZE reply: application area 22 KB */

/* Receive state, payload and the test reply frame, one block. */
struct __attribute__((aligned(4))) mcu_rx {
    unsigned char data[RX_DATA_MAX];
    /* Word array: byte offsets inside a word stay flat constant offsets from the block (matches the firmware address arithmetic). */
    unsigned int test[RX_DATA_MAX / 4];
    unsigned char seq;
    unsigned char cmd;
    unsigned short index;
    unsigned short length;
    unsigned char status;
    unsigned char checksum;
};

extern unsigned char cmd_parse_state;
extern struct mcu_rx comm_rx;
/* Byte view of the test reply frame (comm_rx.test). */
#define TEST_FRAME ((unsigned char *)&comm_rx + RX_DATA_MAX)
/* Frame to Android: A5 D3 5A 3D, seq, cmd, length (little endian), payload, xor. */
struct uart_frame {
    unsigned int header;
    unsigned char seq;
    unsigned char cmd;
    union {
        unsigned short length;
        unsigned char length_byte[2];
    };
    unsigned char payload[SEND_PAYLOAD_MAX];
};

extern volatile struct uart_frame send_frame;

void processData(unsigned char *payload, unsigned short length);
void processCMD(unsigned char *payload, unsigned short length);
void processTestData(void);
/* The firmware passes 0 as a second argument that set_parameter never reads. A named unused parameter is
   dropped at the call by clang when both are in one file, a variadic prototype keeps it. */
void set_parameter(unsigned char *param, ...);
void sendUartTest(void);
void sendCmdData0Buf(unsigned char cmd, unsigned char data0, const unsigned char *buf, unsigned short length);

static void pushWaitingCmd(unsigned char cmd)
{
    send_queue.cmd[send_queue.write] = cmd;
    if (++send_queue.write > SEND_QUEUE_LENGTH - 1)
        send_queue.write = 0;
}
