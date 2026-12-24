#include <Arduino.h>
#include <esp_random.h>
#include <esp_timer.h>
#include "motion.h"

static Motion controller;
static constexpr int button = 33, servo = 21;

static bool grip(int angle_deg) {
    static bool attached;
    if (!attached) attached = ledcAttach(servo, 50, 14);
    int width_us = map(angle_deg, 0, 180, 544, 2400);
    return attached && ledcWrite(servo, width_us * (1U << 14) / 20000);
}

// Never wait on a full UART FIFO in the edge/stop polling loop.
static char tx[2048];
static size_t sent, queued;
static bool enqueue(const char *line) {
    size_t n = strlen(line);
    if (n > sizeof tx - queued) return false;
    for (size_t i = 0; i < n; ++i) tx[(sent + queued++) % sizeof tx] = line[i];
    return true;
}

void setup() {
    Serial.begin(115200);
    pinMode(button, INPUT_PULLUP);
    for (int pin : {16,17,18,19,22,23,25,26}) pinMode(pin, OUTPUT);
    motion_init(&controller, {esp_timer_get_time, [] { return digitalRead(button) == LOW; },
        [](int pin, bool high) { digitalWrite(pin, high); }, grip, esp_random, enqueue});
}

void loop() {
    int byte = Serial.read();
    if (byte >= 0) motion_byte(&controller, (char)byte);
    motion_tick(&controller);
    if (queued && Serial.availableForWrite() > 0 && Serial.write((uint8_t)tx[sent])) {
        sent = (sent + 1) % sizeof tx;
        --queued;
    }
}
