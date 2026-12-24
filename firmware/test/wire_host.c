#define _POSIX_C_SOURCE 200809L
#include "motion.h"
#include <poll.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>

static int64_t now_us(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000000 + t.tv_nsec / 1000;
}

static bool button = true;
static bool stopped(void) { return button; }
static void gpio(int pin, bool high) { (void)pin; (void)high; }
static bool grip(int angle_deg) { (void)angle_deg; return true; }
static uint32_t random32(void) { return 42; }
static bool send_line(const char *line) { return fputs(line, stdout) >= 0; }

int main(void) {
    Motion controller;
    setbuf(stdout, NULL);
    motion_init(&controller, (MotionIO){now_us, stopped, gpio, grip, random32, send_line});
    motion_tick(&controller);  // Latch FAULT before hello, then release the button.
    button = false;
    struct pollfd input = {.fd = STDIN_FILENO, .events = POLLIN};
    for (;;) {
        int ready = poll(&input, 1, 1);
        if (ready < 0) return 1;
        if (ready) {
            char data[257];
            ssize_t n = read(input.fd, data, sizeof data);
            if (n <= 0) return n < 0;
            for (ssize_t i = 0; i < n; ++i) motion_byte(&controller, data[i]);
        }
        motion_tick(&controller);
    }
}
