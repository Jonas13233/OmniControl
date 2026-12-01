#include "protocol.h"
#include <string.h>

namespace omni {
namespace {
struct Word {
    const char *p;
    size_t n;
    bool is(const char *s) const { return strlen(s) == n && !memcmp(p, s, n); }
};
struct Reader {
    const char *p, *end;
    void space() { while (p < end && (*p == ' ' || *p == '\t' || *p == '\r')) ++p; }
    bool done() { space(); return p == end; }
    bool take(char c) { space(); if (p == end || *p != c) return false; ++p; return true; }
    bool word(Word &w) {
        if (!take('"')) return false;
        w.p = p;
        while (p < end && *p != '"') {
            if (*p < ' ' || static_cast<unsigned char>(*p) > 126 || *p == '\\') return false;
            ++p;
        }
        w.n = p - w.p;
        if (p == end) return false;
        ++p;
        return true;
    }
    bool number(uint32_t &out) {
        space();
        if (p == end || *p < '0' || *p > '9') return false;
        const char *start = p;
        out = 0;
        do {
            uint32_t digit = *p++ - '0';
            if (out > (UINT32_MAX - digit) / 10) return false;
            out = 10 * out + digit;
        } while (p < end && *p >= '0' && *p <= '9');
        return p - start == 1 || *start != '0';
    }
};
int hex(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}
}

const char *parse(const char *line, size_t size, Request &out) {
    out.hasId = false; out.count = 0;
    Reader r{line, line + size};
    if (!r.take('{')) return "bad_json";
    enum { Id, Version, Act, Frequency, Times, Color, Fields };
    const char *names[] = {"id", "version", "action", "frequency_hz", "timings_us", "color"};
    Reader values[Fields]{};
    bool badFields = false, duplicateId = false;
    // Locate fields first: valid correlation IDs need not precede bad field
    // values. v1 values consist only of plain strings, scalars or flat arrays.
    do {
        Word key{}, ignored{};
        if (!r.word(key) || !r.take(':')) return "bad_json";
        if (r.done()) return "bad_json";
        const char *start = r.p;
        if (*r.p == '"') {
            if (!r.word(ignored)) return "bad_json";
        } else if (r.take('[')) {
            while (r.p < r.end && *r.p != ']') {
                if (*r.p == '[' || *r.p == '{' || *r.p == '"' || *r.p == '}') return "bad_json";
                ++r.p;
            }
            if (!r.take(']')) return "bad_json";
        } else {
            while (r.p < r.end && *r.p != ',' && *r.p != '}') ++r.p;
        }
        unsigned field = 0;
        while (field < Fields && !key.is(names[field])) ++field;
        if (field == Fields || values[field].p) {
            badFields = true;
            if (field == Id) duplicateId = true;
        } else values[field] = {start, r.p};
    } while (r.take(','));
    if (!r.take('}') || !r.done()) return "bad_json";
    if (duplicateId || !values[Id].p || !values[Id].number(out.id) || !values[Id].done())
        return "bad_id";
    out.hasId = true;
    if (badFields || !values[Version].p || !values[Act].p) return "bad_fields";
    for (unsigned field = Version; field < Fields; ++field) {
        Reader &v = values[field];
        if (!v.p) continue;
        uint32_t n;
        Word value{};
        switch (field) {
        case Version:
            if (!v.number(n) || n != 1) return "bad_version";
            break;
        case Act:
            if (!v.word(value)) return "bad_action";
            if (value.is("hello")) out.action = Action::hello;
            else if (value.is("send_raw")) out.action = Action::send_raw;
            else if (value.is("learn_start")) out.action = Action::learn_start;
            else if (value.is("capture")) out.action = Action::capture;
            else if (value.is("learn_stop")) out.action = Action::learn_stop;
            else if (value.is("led")) out.action = Action::led;
            else return "unsupported_action";
            break;
        case Frequency:
            if (!v.number(out.hz) || out.hz < MinHz || out.hz > MaxHz) return "bad_frequency";
            break;
        case Times: {
            if (!v.take('[')) return "bad_timings";
            uint32_t total = 0;
            do {
                if (out.count == MaxTimings || !v.number(n) || !n || n > MaxPulse ||
                    (total += n) > MaxFrame) return "bad_timings";
                out.us[out.count++] = n;
            } while (v.take(','));
            if (!v.take(']')) return "bad_timings";
            break;
        }
        case Color:
            if (!v.word(value) || value.n != 7 || *value.p != '#') return "bad_color";
            out.rgb = 0;
            for (size_t i = 1; i < 7; ++i) {
                int digit = hex(value.p[i]);
                if (digit < 0) return "bad_color";
                out.rgb = (out.rgb << 4) | digit;
            }
            break;
        }
        if (!v.done()) return "bad_json";
    }
    const bool raw = out.action == Action::send_raw;
    if (bool(values[Frequency].p) != raw || bool(values[Times].p) != raw ||
        bool(values[Color].p) != (out.action == Action::led)) return "bad_fields";
    return nullptr;
}
}
