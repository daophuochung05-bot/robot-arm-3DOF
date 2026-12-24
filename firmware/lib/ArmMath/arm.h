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

typedef struct {
    double height_mm, upper_mm, forearm_mm, tool_mm;
    double shoulder_zero_deg, elbow_zero_deg;
} ArmGeometry;

typedef struct { double x, y, z; } ArmVector;
typedef struct {
    ArmVector elbow_mm, mount_mm, tcp_mm, tool_axis;
} ArmPose;

extern const ArmGeometry arm_geometry;
// +X right, +Y forward, +Z up. J3 is relative to the upper arm.
int arm_forward(const ArmGeometry *geometry, const double angles_deg[3], ArmPose *pose);

#ifdef __cplusplus
}
#endif
