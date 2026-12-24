#include "arm.h"
#include <math.h>

const JointScale arm_defaults[3] = {
    {2750, 0, 90}, {2000, -100, 100}, {8100, -90, 90}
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

// Board top to shoulder: 247.5 mm minus 16 mm board. Assume flush gripper housing.
const ArmGeometry arm_geometry = {231.5, 221.124, 127.5, 60.0 + 63.274, 0, 0};

static ArmVector advance(ArmVector p, ArmVector axis, double length) {
    return (ArmVector){p.x + axis.x * length, p.y + axis.y * length, p.z + axis.z * length};
}

int arm_forward(const ArmGeometry *g, const double q[3], ArmPose *pose) {
    if (!g || !q || !pose) return 0;
    const double lengths[] = {g->height_mm, g->upper_mm, g->forearm_mm, g->tool_mm};
    for (int i = 0; i < 4; ++i) {
        if (!isfinite(lengths[i]) || lengths[i] < 0 || lengths[i] > 5000) return 0;
    }
    if (!g->upper_mm || !g->forearm_mm || !(fabs(g->shoulder_zero_deg) <= 180) ||
        !(fabs(g->elbow_zero_deg) <= 180)) return 0;
    for (int i = 0; i < 3; ++i) {
        if (!isfinite(q[i]) || q[i] < arm_defaults[i].min_deg || q[i] > arm_defaults[i].max_deg)
            return 0;
    }
    const double rad = 0.017453292519943295;
    const double yaw = q[0] * rad, a = (q[1] + g->shoulder_zero_deg) * rad;
    const double b = a + (q[2] + g->elbow_zero_deg) * rad;
    const double sx = sin(yaw), sy = cos(yaw);
    const ArmVector upper = {sx * sin(a), sy * sin(a), cos(a)};
    pose->tool_axis = (ArmVector){sx * sin(b), sy * sin(b), cos(b)};
    pose->elbow_mm = advance((ArmVector){0, 0, g->height_mm}, upper, g->upper_mm);
    pose->mount_mm = advance(pose->elbow_mm, pose->tool_axis, g->forearm_mm);
    pose->tcp_mm = advance(pose->mount_mm, pose->tool_axis, g->tool_mm);
    return 1;
}
