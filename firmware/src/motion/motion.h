#pragma once
#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    int64_t (*now_us)(void);
    bool (*stopped)(void);
    void (*write)(int pin, bool level);
    bool (*grip)(int angle_deg);
    uint32_t (*random32)(void);
    bool (*send)(const char *line);
} MotionIO;

typedef enum { UNREFERENCED, READY, MOVING, FAULT } MotionState;
typedef struct {
    MotionIO io;
    MotionState state;
    uint32_t session;
    uint64_t last_id, active_id;
    int32_t steps[3], target_steps, traveled_steps;
    int axis, sign; // axis -1: gripper
    bool high;
    int64_t heartbeat_us, due_us;
    int half_us, cruise_us;
    char line[257];
    unsigned length;
} Motion;

void motion_init(Motion *m, MotionIO io);
void motion_tick(Motion *m);
void motion_byte(Motion *m, char byte);

#ifdef __cplusplus
}
#endif
