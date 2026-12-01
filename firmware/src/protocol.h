#pragma once
#include <stddef.h>
#include <stdint.h>

namespace omni {
constexpr size_t MaxLine = 4096;
constexpr size_t MaxTimings = 256;
constexpr uint32_t MinHz = 20000, MaxHz = 60000;
constexpr uint32_t MaxPulse = 30000, MaxFrame = 250000;

enum class Action { hello, send_raw, learn_start, capture, learn_stop, led };
struct Request {
    bool hasId = false;
    uint32_t id = 0, hz = 0, rgb = 0;
    Action action = Action::hello;
    size_t count = 0;
    uint16_t us[MaxTimings];
};
// Zero allocation. Accept only the v1 fields, strings and unsigned decimal
// integers, in any order. Never dispatch a partially validated request.
const char *parse(const char *line, size_t size, Request &out);

class Framer {
    char data_[MaxLine];
    size_t used_ = 0;
    bool discard_ = false;
    uint32_t since_ = 0;
public:
    // Error once, then discard through the next LF; never parse a suffix.
    bool expire(uint32_t now) {
        if (!used_ || now - since_ < 1000) return false;
        used_ = 0; discard_ = true;
        return true;
    }
    template<class Line, class Error>
    void push(char byte, uint32_t now, Line line, Error error) {
        if (byte == '\n') {
            if (!discard_) line(data_, used_);
            used_ = 0; discard_ = false;
        } else if (!discard_) {
            if (used_ == MaxLine) {
                used_ = 0; discard_ = true; error("line_too_long");
            } else {
                if (!used_) since_ = now;
                data_[used_++] = byte;
            }
        }
    }
};
}
