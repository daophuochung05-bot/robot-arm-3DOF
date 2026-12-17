#include "arm.h"
#include <math.h>

const JointScale arm_defaults[3] = {
    {2750, -80, 160}, {2000, -100, 100}, {8100, -90, 90}
};

int arm_target(JointScale scale, double deg, int32_t *steps) {
    if (!steps || scale.steps_90 <= 0 || !isfinite(deg) ||
        deg < scale.min_deg || deg > scale.max_deg) return 0;

    double low = ceil((double)scale.min_deg * scale.steps_90 / 90);
    double high = floor((double)scale.max_deg * scale.steps_90 / 90);
    if (low > high || low < INT32_MIN || high > INT32_MAX) return 0;

    double target = round(deg * scale.steps_90 / 90);
    *steps = (int32_t)fmin(high, fmax(low, target));
    return 1;
}

double arm_degrees(JointScale scale, int32_t steps) {
    return scale.steps_90 > 0 ? steps * 90.0 / scale.steps_90 : NAN;
}
