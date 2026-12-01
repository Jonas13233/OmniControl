#pragma once
#include "protocol.h"

namespace omni {
constexpr uint16_t CaptureGap = 15000; // RMT idle threshold, in 1-us ticks

// Item = rmt_item32_t on target, plain fields on the host test. One item
// carries two levels; a zero duration terminates the transmission.
template<class Item>
size_t encode(const Request &req, Item *out) {
    for (size_t i = 0; i < req.count; i += 2) {
        auto &item = out[i/2];
        item.level0 = 1; item.duration0 = req.us[i];
        item.level1 = 0; item.duration1 = i + 1 < req.count ? req.us[i+1] : 0;
    }
    return (req.count + 1)/2;
}

template<class Item>
const char *decode(const Item *frame, size_t items, uint16_t *us, size_t &count) {
    count = 0;
    if (items > (MaxTimings + 2)/2) return "invalid_capture";
    uint32_t total = 0;
    // Exclude the receiver's leading/trailing idle, never make an IR mark
    // from a timeout. A TSOP mark is low, RMT TX modulation is active high.
    for (size_t i = 0; i < 2 * items; ++i) {
        const auto &item = frame[i/2];
        bool high = i%2 ? item.level1 : item.level0;
        uint16_t time = i%2 ? item.duration1 : item.duration0;
        if (!time) break;
        if (high && i == 0) continue;
        if (high && (i + 1 == 2*items || (!(i%2) && !item.duration1))) break;
        if (high != (count%2 == 1) || time >= CaptureGap || count == MaxTimings ||
            (total += time) > MaxFrame) return "invalid_capture";
        us[count++] = time;
    }
    return count ? nullptr : "no_capture";
}
}
