#include "drivers/gd32e23x_fmc.h"

#define FMC_FLAGS_DONE_AND_ERRORS (FMC_FLAG_END | FMC_FLAG_WPERR | FMC_FLAG_PGERR)

int flash_erase(unsigned int address)
{
    fmc_unlock();
    fmc_flag_clear(FMC_FLAGS_DONE_AND_ERRORS);
    fmc_page_erase(address);
    fmc_flag_clear(FMC_FLAGS_DONE_AND_ERRORS);
    fmc_lock();
    return 0;
}
