/* Android link protocol: frame senders and sub-command replies, then the receive parser.
   One file: the __LINE__ values of the log calls rise from processWaitingData (36) to McuProtocolMain (490),
   and the image keeps all of their shared strings in one sorted .rodata.str1.1 section. */
#include "protocol.h"

unsigned char mcu_work_mode = 1;
unsigned char uart_frame_mute = 2;
unsigned char cmd_parse_state;
struct mcu_rx comm_rx;
unsigned char data_cal_active;
struct waiting_queue send_queue;
int debounce;
int frame_rate = -1;
volatile struct uart_frame send_frame;
unsigned char send_report_enable;

void processWaitingData(unsigned char cmd)
{
    switch (cmd) {
    case COMMOD_NOP:
        sendCmdData0(FRAME_CMD_COMMOD, COMMOD_NOP);
        break;
    case COMMOD_VERSION:
        sendCmdData0Buf(FRAME_CMD_COMMOD, COMMOD_VERSION, (const unsigned char *)mcu_fw_version, strlen(mcu_fw_version));
        break;
    case COMMOD_SET_PAR:
        sendCmdData0(FRAME_CMD_COMMOD, COMMOD_SET_PAR);
        break;
    case COMMOD_TEST:
        sendUartTest();
        break;
    case COMMOD_UPGRADE_START:
#line 36
        LOGE("app upgrade request");
        drv_system_upgrade();
        break;
    case COMMOD_APP_SIZE:
        send_frame.header = FRAME_HEADER;
        send_frame.length = 2;
        *(volatile unsigned short *)send_frame.payload = (APP_SIZE_KB << 8) | COMMOD_APP_SIZE;
        send_frame.cmd = FRAME_CMD_COMMOD;
        write_frame((uint8_t *)&send_frame, FRAME_DATA + 2);
        break;
    default:
#line 49
        LOGE("unknown CMD=[%x]", cmd);
        break;
    }
}

void sendCmdData0Buf(unsigned char cmd, unsigned char data0, const unsigned char *buf, unsigned short length)
{
    if (length + FRAME_OVERHEAD > FRAME_OVERHEAD + SEND_PAYLOAD_MAX) {
#line 169
        LOGE("data too long, length=%d", length);
        return;
    }
    send_frame.header = FRAME_HEADER;
    send_frame.payload[0] = data0;
    send_frame.cmd = cmd;
    send_frame.length_byte[0] = length + 1;
    send_frame.length_byte[1] = (length + 1) >> 8;
    memcpy((unsigned char *)&send_frame.payload[1], buf, length);
    write_frame((uint8_t *)&send_frame, length + FRAME_OVERHEAD);
}

void sendCmdBuf(unsigned char cmd, const unsigned char *buf, unsigned short length)
{
    if (length >= SEND_PAYLOAD_MAX) {
#line 190
        LOGE("data too long, length=%d", length);
        return;
    }
    send_frame.length_byte[1] = length >> 8;
    send_frame.length_byte[0] = length;
    send_frame.cmd = cmd;
    send_frame.header = FRAME_HEADER;
    memcpy((unsigned char *)send_frame.payload, buf, length);
    write_frame((uint8_t *)&send_frame, length + FRAME_DATA);
}

void sendCmdData0(unsigned char cmd, unsigned char data0)
{
    send_frame.header = FRAME_HEADER;
    send_frame.length = 1;
    send_frame.payload[0] = data0;
    send_frame.cmd = cmd;
    write_frame((uint8_t *)&send_frame, FRAME_OVERHEAD);
}

void sendUartTest(void)
{
    unsigned char *test = TEST_FRAME;
    unsigned short length = comm_rx.length;
    unsigned short total;
    unsigned short i;
    unsigned short j;
    unsigned int sum;

    if (length > TEST_DATA_MAX - 1) {
#line 211
        LOGE("data too long, length=%d", length);
        return;
    }
    total = length + FRAME_DATA;
    comm_rx.test[0] = FRAME_HEADER;
    if (mcu_frame_seq > FRAME_SEQ_MAX - 1)
        mcu_frame_seq = 1;
    else
        mcu_frame_seq++;
    test[FRAME_SEQ] = mcu_frame_seq;
    test[FRAME_CMD] = FRAME_CMD_COMMOD;
    test[FRAME_LEN_L] = length;
    test[FRAME_LEN_H] = length >> 8;
    sum = 0;
    for (j = FRAME_SEQ; j < total; j++)
        sum ^= test[j];
    test[total] = sum;
    for (i = 0; i < (unsigned short)(length + FRAME_OVERHEAD); i++)
        uart1_send_byte(test[i]);
}

static unsigned int be32(const unsigned char *p)
{
    return (p[0] << 24) + (p[1] << 16) + (p[2] << 8) + p[3];
}

void set_parameter(unsigned char *param, ...)
{
    if (param[0] == SET_PAR_REPORT) {
        unsigned int debounce_param = be32(&param[1]);
        unsigned int frame_rate_param = be32(&param[5]);

        send_report_enable = 1;
        debounce = debounce_param;
        frame_rate = frame_rate_param;
#line 289
        LOGE("debounce %d frame_rate %d", debounce_param, frame_rate_param);
        pushWaitingCmd(COMMOD_SET_PAR);
    } else {
#line 294
        LOGE("unknown data1=[%x]", param[0]);
    }
}

void processTestData(void)
{
    unsigned short length = comm_rx.length;

    if (length >= TEST_DATA_MAX) {
#line 303
        LOGE("data too long, length=%d", length);
        return;
    }
    memset(comm_rx.test, 0, sizeof(comm_rx.test));
    memcpy(TEST_FRAME + FRAME_DATA, comm_rx.data, length);
    TEST_FRAME[1] = comm_rx.status;
    if (comm_rx.status == RX_STATUS_CHECKSUM_ERROR) {
#line 310
        LOGE("recv data checkSum error");
    }
    pushWaitingCmd(COMMOD_TEST);
}

void processData(unsigned char *payload, unsigned short length)
{
    switch (payload[0]) {
    case COMMOD_UPGRADE_START:
        pushWaitingCmd(COMMOD_UPGRADE_START);
        break;
    case COMMOD_NOP:
        pushWaitingCmd(COMMOD_NOP);
        break;
    case COMMOD_VERSION:
        pushWaitingCmd(COMMOD_VERSION);
        break;
    case COMMOD_SET_PAR:
        if ((unsigned short)(length - 2) >= SET_PAR_LENGTH - 2)
            set_parameter(&payload[1], 0);
        break;
    case COMMOD_APP_SIZE:
        pushWaitingCmd(COMMOD_APP_SIZE);
        break;
    case COMMOD_WORK_MODE:
        if (length >= 2)
            mcu_work_mode = payload[1];
        break;
    case COMMOD_TEST:
        processTestData();
        break;
    case COMMOD_TRANSMIT_STATE:
        if (length >= 2)
            uart_frame_mute = payload[1];
        break;
    default:
#line 362
        LOGE("unknown %d data0=[%x]", __LINE__, payload[0]);
        break;
    }
}

void processCMD(unsigned char *payload, unsigned short length)
{
    unsigned char cmd = comm_rx.cmd;

    if (cmd == FRAME_CMD_COMMOD) {
        processData(payload, length);
    } else {
#line 384
        LOGE("unknown cmd=[%x][%x][%x][%x]", cmd, comm_rx.seq, comm_rx.length, comm_rx.checksum);
    }
}

/* receive state machine of McuProtocolMain (cmd_parse_state): the next byte expected */
enum {
    PARSE_HEAD_1,
    PARSE_HEAD_2,
    PARSE_HEAD_3,
    PARSE_HEAD_4,
    PARSE_SEQ,
    PARSE_CMD,
    PARSE_LEN_L,
    PARSE_LEN_H,
    PARSE_DATA
};

int McuProtocolMain(unsigned char byte)
{
    unsigned short length;
    unsigned short sum;
    unsigned int i;

    switch (cmd_parse_state) {
    case PARSE_HEAD_1:
        if (byte == FRAME_HEAD_1)
            cmd_parse_state = PARSE_HEAD_2;
        break;
    case PARSE_HEAD_2:
        if (byte == FRAME_HEAD_2)
            cmd_parse_state = PARSE_HEAD_3;
        else
            cmd_parse_state = PARSE_HEAD_1;
        break;
    case PARSE_HEAD_3:
        if (byte == FRAME_HEAD_3)
            cmd_parse_state = PARSE_HEAD_4;
        else
            cmd_parse_state = PARSE_HEAD_1;
        break;
    case PARSE_HEAD_4:
        if (byte == FRAME_HEAD_4)
            cmd_parse_state = PARSE_SEQ;
        else
            cmd_parse_state = PARSE_HEAD_1;
        break;
    case PARSE_SEQ:
        comm_rx.seq = byte;
        cmd_parse_state = PARSE_CMD;
        break;
    case PARSE_CMD:
        comm_rx.cmd = byte;
        cmd_parse_state = PARSE_LEN_L;
        break;
    case PARSE_LEN_L:
        comm_rx.length = byte;
        cmd_parse_state = PARSE_LEN_H;
        break;
    case PARSE_LEN_H:
        length = comm_rx.length + (byte << 8);
        comm_rx.length = length;
        if (length == 0) {
            comm_rx.checksum = byte;
            cmd_parse_state = PARSE_HEAD_1;
            if ((comm_rx.seq ^ comm_rx.cmd) == byte) {
                processCMD(comm_rx.data, 0);
                comm_rx.status = RX_STATUS_OK;
            } else {
                comm_rx.status = RX_STATUS_CHECKSUM_ERROR;
#line 455
                LOGE("CkS_E:S%xM%xK%x", comm_rx.seq, comm_rx.cmd, byte);
            }
        } else if (length >= RX_DATA_MAX) {
            cmd_parse_state = PARSE_HEAD_1;
#line 461
            LOGE("recv Android\x27s data too Length!");
        } else {
            comm_rx.index = 0;
            cmd_parse_state = PARSE_DATA;
        }
        break;
    case PARSE_DATA:
        comm_rx.data[comm_rx.index] = byte;
        if (comm_rx.index >= comm_rx.length) {
            comm_rx.checksum = byte;
            cmd_parse_state = PARSE_HEAD_1;
            length = comm_rx.length;
            sum = comm_rx.seq ^ comm_rx.cmd ^ (unsigned char)length ^ (unsigned char)(length >> 8);
            for (i = 0; i < length; i++)
                sum ^= comm_rx.data[i];
            if ((unsigned char)sum == byte) {
                processCMD(comm_rx.data, length);
                comm_rx.status = RX_STATUS_OK;
            } else {
                comm_rx.status = RX_STATUS_CHECKSUM_ERROR;
#line 482
                LOGE("S%x L%x M%x K%x", comm_rx.seq, length, comm_rx.cmd, byte);
            }
        }
        comm_rx.index++;
        break;
    default:
#line 490
        LOGE("%d %x", cmd_parse_state, byte);
        cmd_parse_state = PARSE_HEAD_1;
        break;
    }
    return 1;
}
