#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    int32_t steps_90;
    int32_t min_deg;
    int32_t max_deg;
} JointScale;

extern const JointScale arm_defaults[3];
int arm_target(JointScale scale, double deg, int32_t *steps);
double arm_degrees(JointScale scale, int32_t steps);

#ifdef __cplusplus
}
#endif
