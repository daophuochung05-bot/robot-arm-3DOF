#include "motion.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static Motion m;
static int64_t now_us;
static bool pressed, pins[34];
static int pulses[34], servo_calls, angle_deg;
static char last[256], previous[256];
static unsigned id;

static int64_t clock_us(void) { return now_us; }
static bool stopped(void) { return pressed; }
static uint32_t random32(void) { return 0x8000002a; }
static void gpio(int pin, bool high) {
    if (high && !pins[pin]) ++pulses[pin];
    pins[pin] = high;
}
static bool grip(int angle) {
    ++servo_calls;
    angle_deg = angle;
    return true;
}
static bool send_line(const char *s) {
    assert(strlen(s) < sizeof last && s[strlen(s)-1] == '\n');
    assert(strstr(s,"\"session\":") && strstr(s,"\"cfg\":2,") && strstr(s,"\"steps\":["));
    strcpy(previous, last);
    strcpy(last, s);
    return true;
}
static void feed(const char *s) {
    while (*s) motion_byte(&m, *s++);
}
static void expect(const char *text) {
    if (!strstr(last, text)) fprintf(stderr,"expected %s in %s", text, last);
    assert(strstr(last, text));
}
static void request(const char *cmd, const char *params, const char *result) {
    char line[257];
    snprintf(line, sizeof line, "{\"id\":%u,\"session\":42,\"cfg\":2,\"cmd\":\"%s\"%s}\n",
             ++id, cmd, params);
    feed(line);
    expect(result);
}
static void boot(void) {
    now_us = 0;
    pressed = false;
    servo_calls = 0;
    memset(pulses, 0, sizeof pulses);
    motion_init(&m, (MotionIO){clock_us, stopped, gpio, grip, random32, send_line});
    assert(!servo_calls && m.state == UNREFERENCED);
    feed("{\"id\":1,\"cmd\":\"hello\"}\n");
    assert(m.session == 42 && !servo_calls);
    id = 1;
}
static void ready(void) {
    boot();
    request("zero", "", "done");
    assert(m.state == READY);
}
static void tick(int64_t time_us) {
    now_us = time_us;
    motion_tick(&m);
    assert(pins[18] == pins[22] && pulses[18] == pulses[22]);
}

#define MOVE2 ",\"joint\":2,\"deg\":100,\"speed\":5"
#define GRIP ",\"angle\":90"

static void protocol(void) {
    boot();
    request("grip", GRIP, "unreferenced");
    request("zero", "", "done");
    --id;
    request("move", MOVE2, "replay");
    feed("{\"id\":4,\"session\":41,\"cfg\":2,\"cmd\":\"zero\"}\n");
    expect("error\":\"session");
    feed("{\"id\":4,\"session\":42,\"cfg\":1,\"cmd\":\"zero\"}\n");
    expect("error\":\"cfg");
    request("grip", GRIP, "replay");
    request("grip", ",\"angle\":90.0", "frame");
    request("grip", ",\"angle\":true", "frame");
    request("grip", GRIP GRIP, "frame");
    request("grip", ",\"angle\":181", "range");
    request("move", MOVE2 ",\"angle\":0", "fields");
    request("move", ",\"joint\":2,\"deg\":1e999,\"speed\":1", "frame");
    request("move", ",\"joint\":2,\"deg\":01,\"speed\":1", "frame");
    request("move", ",\"joint\":1,\"deg\":-0.001,\"speed\":1", "limit");
    request("move", ",\"joint\":2,\"deg\":100.001,\"speed\":1", "limit");
    request("move", ",\"joint\":3,\"deg\":90.001,\"speed\":1", "limit");
    request("move", ",\"joint\":3,\"deg\":1,\"speed\":5.01", "range");
    feed("w\n");
    expect("frame");
    const char *hello = "{\"id\":1,\"cmd\":\"hello\"}";
    feed(hello); feed("{}\n"); expect("frame");
    feed(hello); motion_byte(&m, 0); feed("\n"); expect("frame");
    for (size_t i = strlen(hello); i < 257; ++i) motion_byte(&m, ' ');
    feed(hello); feed("\n"); expect("frame");
    assert(m.state == READY && !servo_calls);
    for (size_t i = strlen(hello); i < 256; ++i) motion_byte(&m, ' ');
    feed(hello); feed("\n"); expect("done");
    assert(m.session != 42 && m.state == UNREFERENCED);
    request("zero", "", "error");
}

static void travel(void) {
    const int step[] = {16,18,25}, dir[] = {17,19,26};
    const int target[] = {2750,2222,8100}, half_us[] = {3273,4500,1112};
    for (int i = 0; i < 3; ++i) {
        ready();
        for (int back = 0; back <= 1; ++back) {
            char params[80];
            int deg = back ? 0 : (i == 1 ? 100 : 90);
            snprintf(params, sizeof params, ",\"joint\":%d,\"deg\":%d,\"speed\":5", i+1, deg);
            request("move", params, "ack");
            assert(pins[dir[i]] == ((i != 2) != back) && pins[19] == pins[23]);
            tick(now_us + 199);
            assert(!pins[step[i]]);
            for (int j = 0; j < target[i]; ++j) {
                if (now_us - m.heartbeat_us >= 250000) request("status", "", "done");
                tick(m.due_us);
                assert(pins[step[i]]);
                int width_us = (int)(m.due_us - now_us);
                assert(width_us >= half_us[i] && width_us <= 2 * half_us[i]);
                if (!j || j == target[i]-1) assert(width_us == 2 * half_us[i]);
                if (j == 120) assert(width_us == half_us[i]);
                tick(m.due_us - 1);
                assert(pins[step[i]]);
                tick(m.due_us);
                assert(!pins[step[i]] && m.due_us - now_us == width_us);
            }
            tick(m.due_us);
            expect("done");
            assert(m.state == READY && m.steps[i] == (back ? 0 : target[i]));
            assert(pulses[step[i]] == (back+1)*target[i]);
        }
    }
    ready();
    request("move", ",\"joint\":2,\"deg\":-100,\"speed\":1.5", "ack");
    assert(m.target_steps == -2222 && m.cruise_us == 15000);
    tick(300000);
    tick(300000);
    assert(m.steps[1] == -1 && pins[18]);
    request("status", "", "[0,-1,0]");
}

static void safety(void) {
    ready();
    request("move", ",\"joint\":1,\"deg\":0,\"speed\":1", "ack");
    tick(200);
    expect("done"); expect("\"id\":3,");
    assert(!pulses[16]);
    request("move", MOVE2, "ack");
    now_us = 900000;
    --id;
    request("status", "", "replay");
    tick(1000001);
    expect("heartbeat");
    assert(m.state == FAULT && !pulses[18]);
    ready();
    request("move", MOVE2, "ack");
    request("grip", GRIP, "busy");
    tick(200);
    pressed = true;
    tick(201);
    expect("button"); expect("\"id\":3,");
    assert(!pins[18] && m.state == FAULT && !servo_calls);
    request("reset", "", "button");
    pressed = false;
    tick(300000);
    assert(pulses[18] == 1);
    request("zero", "", "fault");
    request("reset", "", "UNREFERENCED");
    request("move", MOVE2, "unreferenced");
    request("zero", "", "[0,0,0]");
    request("move", MOVE2, "ack");
    tick(1000000);
    assert(m.state == MOVING);
    tick(1000001);
    expect("heartbeat");
    assert(m.state == FAULT && !pins[18]);
    request("status", "", "FAULT");
    ready();
    request("move", MOVE2, "ack");
    now_us = 1000001;
    request("status", "", "FAULT");
    assert(strstr(previous, "heartbeat"));
    ready();
    request("grip", GRIP, "ack");
    tick(699999); expect("ack");
    tick(700000); expect("done"); expect("\"id\":3,");
    request("grip", GRIP, "ack");
    feed("{\"id\":1,\"cmd\":\"stop\",\"session\":88,\"cfg\":2}\n");
    expect("done"); expect("FAULT");
    assert(strstr(previous, "error") && strstr(previous, "\"id\":4,"));
    tick(2000000);
    assert(servo_calls == 2 && angle_deg == 90 && m.state == FAULT);
    feed("{\"id\":1,\"cmd\":\"hello\"}\n"); expect("FAULT");
    ready();
    request("move", MOVE2, "ack");
    tick(200);
    feed("{\"id\":1,\"cmd\":\"hello\"}\n"); expect("UNREFERENCED");
    assert(strstr(previous, "error") && !pins[18] && !pins[22]);
    ready();
    request("move", MOVE2, "ack");
    tick(200);
    request("stop", "", "FAULT");
    assert(strstr(previous, "error") && !pins[18] && !pins[22]);
    tick(2000000);
    assert(pulses[18] == 1 && m.state == FAULT);
}

int main(void) {
    protocol();
    travel();
    safety();
    puts("motion: protocol, fake GPIO, scheduler and safety PASS");
}
