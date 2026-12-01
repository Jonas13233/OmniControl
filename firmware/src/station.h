#pragma once
#include "protocol.h"

namespace station {
void begin();
void pollLearn();
bool ready();
const char *send(const omni::Request &req);
const char *learnStart();
const char *learnStop();
const char *capture(uint16_t *us, size_t &count);
const char *led(uint32_t rgb);
}
