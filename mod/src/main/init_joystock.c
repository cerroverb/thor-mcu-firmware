#include "../include/odin3_mcu.h"

/* int here, uint8_t in the definition: the firmware call passes side without narrowing */
int init_kth57xx(int side);
void iic_bus_select(uint8_t bus);

int joystick_init_fail_left;
int joystick_init_fail_right;

void init_joystock(int side)
{
    int fail;

    iic_bus_select(side);
    fail = init_kth57xx(side);
    if (fail == 1) {
#line 309
        printf("E:%s(%d) run kth57xx %s init fail", __func__, __LINE__, side ? "right" : "left");
        printf("\r\n");
    }
    if (side)
        joystick_init_fail_right = fail;
    else
        joystick_init_fail_left = fail;
}
