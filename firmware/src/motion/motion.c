#include "motion.h"
#include "frame.h"
#include <arm.h>
#include <inttypes.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static const int step_pin[] = {16,18,25}, dir_pin[] = {17,19,26};

static void step(Motion *m, bool high) {
    m->io.write(step_pin[m->axis], high);
    if (m->axis == 1) m->io.write(22, high);
    m->high = high;
}

void motion_init(Motion *m, MotionIO io) {
    *m = (Motion){.io = io, .state = UNREFERENCED};
    for (int i = 0; i < 3; ++i) {
        io.write(step_pin[i], false);
        io.write(dir_pin[i], false);
    }
    io.write(22, false);
    io.write(23, false);
}

static void reply(Motion *m, uint64_t id, const char *event, const char *error) {
    static const char *states[] = {"UNREFERENCED","READY","MOVING","FAULT"};
    char line[224];
    int n = snprintf(line, sizeof line,
        "{\"id\":%" PRIu64 ",\"session\":%" PRIu32 ",\"cfg\":2,\"event\":\"%s\","
        "\"state\":\"%s\",\"steps\":[%" PRId32 ",%" PRId32 ",%" PRId32 "]%s%s%s}\n",
        id, m->session, event, states[m->state], m->steps[0], m->steps[1], m->steps[2],
        error ? ",\"error\":\"" : "", error ? error : "", error ? "\"" : "");
    if (n < 0 || n >= (int)sizeof line || !m->io.send(line)) {
        if (m->high) step(m, false);
        m->state = FAULT;
        m->active_id = 0;
    }
}

static void cancel(Motion *m, MotionState state, const char *reason) {
    if (m->high) step(m, false);
    m->state = state;
    if (m->active_id) reply(m, m->active_id, "error", reason);
    m->active_id = 0;
}

static void safety(Motion *m) {
    if (m->io.stopped()) cancel(m, FAULT, "button");
    else if (m->state == MOVING && m->io.now_us() - m->heartbeat_us > 1000000)
        cancel(m, FAULT, "heartbeat");
}

static bool in_bounds(int axis, int32_t steps) {
    JointScale s = arm_defaults[axis];
    double deg = arm_degrees(s, steps);
    return deg >= s.min_deg && deg <= s.max_deg;
}

void motion_tick(Motion *m) {
    safety(m);
    if (m->state != MOVING || m->io.now_us() < m->due_us) return;
    int i = m->axis;
    // One edge per tick, scheduled from actual output, never catch up in bursts.
    if (m->high) {
        step(m, false);
        m->due_us = m->io.now_us() + m->half_us;
    } else if (i < 0 || m->steps[i] == m->target_steps) {
        m->state = READY;
        reply(m, m->active_id, "done", NULL);
        m->active_id = 0;
    } else {
        int32_t next = m->steps[i] + m->sign;
        if (!in_bounds(i, next)) {
            cancel(m, FAULT, "limit");
            return;
        }
        int left = (m->target_steps - next) * m->sign;
        int ramp = left < m->traveled_steps ? left : m->traveled_steps;
        if (ramp > 120) ramp = 120;
        m->half_us = m->cruise_us + m->cruise_us * (120 - ramp) / 120;
        step(m, true);
        m->steps[i] = next;
        ++m->traveled_steps;
        m->due_us = m->io.now_us() + m->half_us;
    }
}

static const char *execute(Motion *m, const Frame *f) {
    const uint64_t *v = f->number;
    unsigned base = FIELD(ID) | FIELD(CMD);
    if (!strcmp(f->cmd, "stop")) {
        cancel(m, FAULT, "stop");
        if (v[SESSION] == m->session && v[ID] > m->last_id) m->last_id = v[ID];
        return NULL;
    }
    if (!strcmp(f->cmd, "hello")) {
        if (f->fields != base) return "fields";
        cancel(m, m->state == FAULT ? FAULT : UNREFERENCED, "hello");
        uint32_t session = m->io.random32() & INT32_MAX;
        if (!session || session == m->session) session = m->session % INT32_MAX + 1;
        m->session = session;
        m->last_id = v[ID];
        m->heartbeat_us = m->io.now_us();
        return NULL;
    }
    if (!m->session || v[SESSION] != m->session) return "session";
    if (v[ID] <= m->last_id) return "replay";
    m->last_id = v[ID];
    if (v[CFG] != 2) return "cfg";
    base |= FIELD(SESSION) | FIELD(CFG);
    bool move = !strcmp(f->cmd, "move"), grip = !strcmp(f->cmd, "grip");
    if (move) base |= FIELD(JOINT) | FIELD(DEG) | FIELD(SPEED);
    if (grip) base |= FIELD(ANGLE);
    if (f->fields != base) return "fields";
    if (!strcmp(f->cmd, "status")) {
        m->heartbeat_us = m->io.now_us();
        return NULL;
    }
    if (m->state == MOVING) return "busy";
    if (!strcmp(f->cmd, "reset")) {
        if (m->io.stopped()) return "button";
        m->state = UNREFERENCED;
        return NULL;
    }
    if (m->state == FAULT) return "fault";
    if (!strcmp(f->cmd, "zero")) {
        memset(m->steps, 0, sizeof m->steps);
        m->state = READY;
        return NULL;
    }
    if (!move && !grip) return "command";
    if (m->state != READY) return "unreferenced";
    if (m->io.now_us() - m->heartbeat_us > 1000000) return "heartbeat";
    if (move) {
        if (v[JOINT] < 1 || v[JOINT] > 3 || f->speed < 1 || f->speed > 5) return "range";
        int i = (int)v[JOINT] - 1;
        JointScale s = arm_defaults[i];
        if (!arm_target(s, f->deg, &m->target_steps) || !in_bounds(i, m->target_steps))
            return "limit";
        m->axis = i;
        m->traveled_steps = 0;
        m->cruise_us = (int)ceil(45000000.0 / (s.steps_90 * f->speed));
        m->sign = m->target_steps > m->steps[i] ? 1 : -1;
        if (m->target_steps != m->steps[i]) {
            bool level = (m->sign > 0) == (i != 2);
            m->io.write(dir_pin[i], level);
            if (i == 1) m->io.write(23, level);
        }
        m->due_us = m->io.now_us() + 200;
    } else {
        if (v[ANGLE] > 180) return "range";
        if (!m->io.grip((int)v[ANGLE])) {
            m->state = FAULT;
            return "pwm";
        }
        m->axis = -1;
        m->due_us = m->io.now_us() + 700000;
    }
    m->state = MOVING;
    m->active_id = v[ID];
    return NULL;
}

void motion_byte(Motion *m, char byte) {
    if (byte != '\n') {
        if (byte && m->length < 256) m->line[m->length++] = byte;
        else m->length = 257; // discard through LF, including any valid-looking suffix
        return;
    }
    Frame f = {0};
    unsigned n = m->length;
    m->length = 0;
    bool valid = n <= 256;
    if (valid) {
        m->line[n] = 0;
        valid = parse_frame(m->line, &f);
    }
    safety(m); // a late status must not rescue an expired move
    const char *error = valid ? execute(m, &f) : "frame";
    reply(m, f.number[ID], error ? "error" :
          (m->active_id && m->active_id == f.number[ID] ? "ack" : "done"), error);
}
