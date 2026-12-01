#include "station.h"
#include "raw.h"
#include <Arduino.h>
#include <driver/rmt.h>
#include <freertos/ringbuf.h>

#if !CONFIG_IDF_TARGET_ESP32
#error "This wiring and RMT resource map is for the original ESP32 only."
#endif

namespace station {
namespace {
constexpr gpio_num_t TxPin = GPIO_NUM_25, RxPin = GPIO_NUM_34;
constexpr uint8_t RgbPins[] = {26, 27, 33};
constexpr rmt_channel_t Tx = RMT_CHANNEL_0, Rx = RMT_CHANNEL_4;
constexpr uint32_t Clock = 80000000;
// Separate RMT banks: 3 x 64 TX items, 4 x 64 RX items. Every admitted
// TX fits without refill; a full RX bank exceeds the acceptance limit.
rmt_item32_t txItems[(omni::MaxTimings + 1) / 2];
RingbufHandle_t rxBuf = nullptr;
bool txOk = false, rxOk = false, ledOk = false, learning = false;
bool latched = false;
uint32_t startedAt = 0;
const char *captureError = nullptr;
uint16_t saved[omni::MaxTimings];
size_t savedCount = 0;

void drainStoppedReceiver() {
    size_t bytes;
    while (void *item = xRingbufferReceive(rxBuf, &bytes, 0))
        vRingbufferReturnItem(rxBuf, item);
}

void pinOff(uint8_t pin) {
    digitalWrite(pin, LOW);
    pinMode(pin, OUTPUT);
}
}

void begin() {
    pinOff(TxPin);
    for (auto pin : RgbPins) pinOff(pin);
    ledOk = true;
    for (uint8_t ch = 0; ch < 3; ++ch) {
        if (ledcSetup(ch, 5000, 8) == 0) { ledOk = false; break; }
        ledcWrite(ch, 0);
        ledcAttachPin(RgbPins[ch], ch);
    }

    rmt_config_t tx = RMT_DEFAULT_CONFIG_TX(TxPin, Tx);
    tx.mem_block_num = 3;
    tx.tx_config.carrier_en = true;
    txOk = rmt_config(&tx) == ESP_OK && rmt_driver_install(Tx, 0, 0) == ESP_OK;

    rmt_config_t rx = RMT_DEFAULT_CONFIG_RX(RxPin, Rx);
    rx.mem_block_num = 4;
    rx.rx_config.idle_threshold = omni::CaptureGap;
    rxOk = rmt_config(&rx) == ESP_OK && rmt_driver_install(Rx, 4096, 0) == ESP_OK &&
           rmt_get_ringbuf_handle(Rx, &rxBuf) == ESP_OK && rxBuf;
}

bool ready() { return txOk && rxOk && ledOk; }

const char *led(uint32_t rgb) {
    if (!ledOk) return "led_unavailable";
    for (uint8_t i = 0; i < 3; ++i) ledcWrite(i, (rgb >> (16 - 8*i)) & 0xff);
    return nullptr;
}

const char *send(const omni::Request &req) {
    if (!txOk) return "tx_unavailable";
    if (learning) return "learning_active";
    const uint16_t period = (Clock + req.hz / 2) / req.hz;
    if (rmt_set_tx_carrier(Tx, true, period/3, period - period/3,
                           RMT_CARRIER_LEVEL_HIGH) != ESP_OK) return "tx_setup";
    const size_t items = omni::encode(req, txItems);
    if (rmt_write_items(Tx, txItems, items, false) != ESP_OK ||
        rmt_wait_tx_done(Tx, pdMS_TO_TICKS(400)) != ESP_OK) {
        rmt_tx_stop(Tx);
        rmt_set_idle_level(Tx, true, RMT_IDLE_LEVEL_LOW);
        digitalWrite(TxPin, LOW);
        pinMatrixOutDetach(TxPin, false, false);
        pinMode(TxPin, OUTPUT);
        txOk = false; // unknown outcome: never automatically retransmit
        return "tx_uncertain";
    }
    return nullptr;
}

const char *learnStart() {
    if (!rxOk) return "rx_unavailable";
    if (learning) return "learning_active";
    drainStoppedReceiver();
    if (rmt_rx_start(Rx, true) != ESP_OK) return "rx_start";
    latched = false;
    startedAt = millis();
    learning = true;
    return nullptr;
}

const char *learnStop() {
    if (!rxOk) return "rx_unavailable";
    if (!learning) return nullptr;
    if (!latched && rmt_rx_stop(Rx) != ESP_OK) return "rx_stop";
    learning = false;
    latched = false;
    drainStoppedReceiver();
    return nullptr;
}

void pollLearn() {
    if (!learning || !rxOk) return;
    if (millis() - startedAt >= 60000) { learnStop(); return; }
    if (latched) return;
    size_t bytes = 0;
    auto *frame = static_cast<rmt_item32_t *>(xRingbufferReceive(rxBuf, &bytes, 0));
    if (!frame) return;
    captureError = bytes % sizeof(*frame) ? "invalid_capture" :
        omni::decode(frame, bytes / sizeof(*frame), saved, savedCount);
    vRingbufferReturnItem(rxBuf, frame);
    if (captureError && strcmp(captureError, "no_capture") == 0) return;
    if (rmt_rx_stop(Rx) != ESP_OK) {
        rxOk = false;  // leave TX inhibited until reset
        return;
    }
    latched = true;
    drainStoppedReceiver();
}

const char *capture(uint16_t *us, size_t &count) {
    if (!rxOk) return "rx_unavailable";
    pollLearn();
    if (!rxOk) return "rx_unavailable";
    if (!learning) return "not_learning";
    if (!latched) return "no_capture";
    // One stationary snapshot per learn_start. A host poll cannot consume
    // a different frame if its previous capture response was lost.
    if (captureError) return captureError;
    memcpy(us, saved, savedCount * sizeof(*us));
    count = savedCount;
    return nullptr;
}
}
