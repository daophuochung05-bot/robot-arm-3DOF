#pragma once
#include <stdbool.h>
#include <stdint.h>

enum Field { ID, CMD, SESSION, CFG, JOINT, DEG, SPEED, ANGLE, FIELD_COUNT };
#define FIELD(f) (1u << (f))
typedef struct {
    unsigned fields;
    char cmd[16];
    uint64_t number[FIELD_COUNT];
    double deg, speed;
} Frame;

bool parse_frame(const char *line, Frame *frame);
