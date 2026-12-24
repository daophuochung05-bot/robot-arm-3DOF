#include "frame.h"
#include <errno.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

// v1 is a flat object with ASCII identifiers and JSON numbers only.
static const char *space(const char *p) {
    while (*p == ' ' || *p == '\t' || *p == '\r') ++p;
    return p;
}

static const char *identifier(const char *p, char out[16]) {
    if (*p++ != '"') return NULL;
    int n = 0;
    while (*p >= 'a' && *p <= 'z' && n < 15) out[n++] = *p++;
    out[n] = 0;
    return n && *p == '"' ? p + 1 : NULL;
}

static bool digit(char c) { return c >= '0' && c <= '9'; }

static const char *number(const char *p, int field, Frame *f) {
    const char *start = p;
    bool real = field == DEG || field == SPEED;
    if (real && *p == '-') ++p;
    if (!digit(*p)) return NULL;
    if (*p == '0') ++p;
    else while (digit(*p)) ++p;
    errno = 0;
    char *end;
    if (!real) {
        uint64_t value = strtoull(start, &end, 10);
        if (errno || p != end) return NULL;
        f->number[field] = value;
        return p;
    }
    if (*p == '.') {
        if (!digit(*++p)) return NULL;
        while (digit(*p)) ++p;
    }
    if (*p == 'e' || *p == 'E') {
        ++p;
        if (*p == '+' || *p == '-') ++p;
        if (!digit(*p)) return NULL;
        while (digit(*p)) ++p;
    }
    double value = strtod(start, &end);
    if (errno || end != p || !isfinite(value)) return NULL;
    if (field == DEG) f->deg = value;
    else f->speed = value;
    return p;
}

bool parse_frame(const char *line, Frame *f) {
    static const char *keys[] = {"id","cmd","session","cfg","joint","deg","speed","angle"};
    const char *p = space(line);
    if (*p++ != '{') return false;
    for (;;) {
        char key[16];
        p = identifier(space(p), key);
        if (!p) return false;
        int i = 0;
        while (i < FIELD_COUNT && strcmp(key, keys[i])) ++i;
        if (i == FIELD_COUNT || (f->fields & FIELD(i))) return false;
        p = space(p);
        if (*p++ != ':') return false;
        p = space(p);
        p = i == CMD ? identifier(p, f->cmd) : number(p, i, f);
        if (!p) return false;
        f->fields |= FIELD(i);
        p = space(p);
        if (*p == '}') return !*space(p + 1) && f->number[ID] && (f->fields & FIELD(CMD));
        if (*p++ != ',') return false;
    }
}
