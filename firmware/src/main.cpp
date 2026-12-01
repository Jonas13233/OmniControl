#include <Arduino.h>
#include "station.h"

namespace {
omni::Framer input;
omni::Request command;

void error(const char *code, bool hasId = false) {
    Serial.print("{\"id\":");
    if (hasId) Serial.print(command.id);
    else Serial.print("null");
    Serial.printf(",\"status\":\"error\",\"code\":\"%s\"}\n", code);
}

void handle(const char *line, size_t size) {
    const char *why = omni::parse(line, size, command);
    if (why) { error(why, command.hasId); return; }
    using omni::Action;
    switch (command.action) {
    case Action::hello:       why = station::ready() ? nullptr : "station_unavailable"; break;
    case Action::send_raw:    why = station::send(command); break;
    case Action::learn_start: why = station::learnStart(); break;
    case Action::capture:     why = station::capture(command.us, command.count); break;
    case Action::learn_stop:  why = station::learnStop(); break;
    case Action::led:         why = station::led(command.rgb); break;
    }
    if (why) { error(why, true); return; }
    Serial.printf("{\"id\":%lu,\"status\":\"ok\"", (unsigned long)command.id);
    if (command.action == Action::hello) Serial.print(",\"version\":1");
    if (command.action == Action::capture) {
        Serial.print(",\"frequency_hz\":38000,\"frequency_assumed\":true,\"timings_us\":[");
        for (size_t i = 0; i < command.count; ++i) {
            if (i) Serial.print(',');
            Serial.print(command.us[i]);
        }
        Serial.print(']');
    }
    Serial.print("}\n");
}
}

void setup() {
    station::begin();
    Serial.setRxBufferSize(omni::MaxLine + 64);
    Serial.begin(115200);
}

void loop() {
    station::pollLearn();
    if (input.expire(millis())) error("line_timeout");
    for (unsigned budget = 0; budget < 512 && Serial.available(); ++budget) {
        int byte = Serial.read();
        if (byte >= 0) input.push(char(byte), millis(), handle, [](const char *why) { error(why); });
    }
    delay(1);
}
