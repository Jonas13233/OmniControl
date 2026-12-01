// Host-only; no Arduino, serial port, disk fixture or IR hardware needed.
#include "../src/raw.h"
#include <cassert>
#include <iostream>
#include <string>

int main() {
    using namespace omni;
    Request req{};
    auto parseLine = [&](const std::string &s) { return parse(s.data(), s.size(), req); };
    auto simple = [&](std::string action) {
        return "{\"version\":1,\"id\":42,\"action\":\"" + action + "\"}";
    };
    auto raw = [&](std::string hz, std::string times) {
        return "{\"action\":\"send_raw\",\"frequency_hz\":" + hz + ",\"timings_us\":[" + times +
               "],\"version\":1,\"id\":4294967295}";
    };
    for (auto act : {"hello", "learn_start", "learn_stop", "capture"})
        assert(!parseLine(simple(act)) && req.hasId && req.id == 42);
    assert(!parseLine("{\"action\":\"led\",\"id\":0,\"version\":1,\"color\":\"#12aBcF\"}\r"));
    assert(req.rgb == 0x12abcf && req.action == Action::led);
    assert(!parseLine(raw("20000","30000,1,1")) && req.id == UINT32_MAX && req.count == 3);
    struct Item { unsigned level0, duration0, level1, duration1; } items[MaxTimings / 2]{};
    assert(encode(req, items) == 2 && items[0].level0 && !items[0].level1);
    assert(items[0].duration0 == 30000 && items[0].duration1 == 1 && !items[1].duration1);
    std::string maxList = "1";
    for (size_t i = 1; i < MaxTimings; ++i) maxList += ",1";
    assert(!parseLine(raw("60000", maxList)) && encode(req, items) == MaxTimings/2);
    assert(parseLine(raw("60000", maxList + ",1")) && req.hasId && req.id == UINT32_MAX);
    for (auto times : {"", "0", "30001", "-1", "3.5", "true", "1,", "1,,1", "1,002",
                       "30000,30000,30000,30000,30000,30000,30000,30000,10001"})
        assert(parseLine(raw("38000", times)));
    for (auto hz : {"0", "19999", "60001", "4294967296", "\"38000\"", "3.8e4"})
        assert(parseLine(raw(hz, "1,2")));
    assert(parseLine("{\"version\":2,\"action\":\"hello\",\"id\":7}") && req.hasId && req.id == 7);
    assert(parseLine("{\"version\":1,\"id\":7,\"id\":8,\"action\":\"hello\"}") && !req.hasId);
    assert(parseLine(simple("press")) && parseLine(simple("send")) && parseLine(simple("led")));
    assert(parseLine(simple("hello") + simple("hello")));
    assert(parseLine(simple("hello") + std::string(1, '\0')));
    assert(parseLine("{\"version\":1,\"id\":4,\"action\":\"hello\",\"color\":\"#ffffff\"}"));
    assert(parseLine("{\"version\":1,\"id\":4,\"action\":\"led\",\"color\":\"#g00000\"}"));

    Item frame[] = {{1,1200,0,9000}, {1,4500,0,560}, {1,15000,0,0}};
    size_t n;
    assert(!decode(frame, 3, req.us, n) && n == 3 && req.us[0] == 9000 &&
           req.us[1] == 4500 && req.us[2] == 560);
    Item shortFrame[] = {{0,9000,1,0}};
    assert(!decode(shortFrame, 1, req.us, n) && n == 1);
    shortFrame[0].duration0 = CaptureGap;
    assert(decode(shortFrame, 1, req.us, n));
    assert(decode(frame, MaxTimings, req.us, n)); // size gate precedes access
    frame[1].level0 = 0;
    assert(decode(frame, 3, req.us, n));

    Framer f;
    std::string received;
    unsigned errors = 0, lines = 0;
    auto feed = [&](std::string bytes, uint32_t t) {
        for (char c : bytes) f.push(c, t,
            [&](const char *p, size_t len) { ++lines; received.assign(p, len); },
            [&](const char *) { ++errors; });
    };
    feed(std::string(MaxLine, ' ') + "\n", 0);
    assert(lines == 1 && received.size() == MaxLine && !errors);
    feed(std::string(MaxLine+1, ' ') + simple("led") + "\n", 0);
    assert(lines == 1 && errors == 1);
    feed("x", UINT32_MAX - 100);
    assert(!f.expire(100) && f.expire(999) && !f.expire(1000));
    feed(simple("hello") + "\n", 1001);
    assert(lines == 1);
    feed(simple("hello") + "\n", 1002);
    assert(lines == 2 && !parseLine(received));
    std::cout << "Protocol, framing and RMT envelope checks passed.\n";
}
