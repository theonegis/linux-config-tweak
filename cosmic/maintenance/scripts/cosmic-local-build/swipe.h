#include <stddef.h>
#include <math.h>
struct swipe { int active, first, horizontal; double x,y; };
static void update(struct swipe *s, double x, double y) {
    if (!s->first) { s->first=1; s->horizontal=fabs(x)>fabs(y); }
    s->x+=x; s->y+=y;
}
static int finish(struct swipe *s,int cancelled) {
    int ok=s->active && !cancelled && s->horizontal && fabs(s->x)>=60 && fabs(s->x)>1.5*fabs(s->y);
    int direction=ok ? (s->x<0 ? -1 : 1) : 0;
    *s=(struct swipe){0};
    return direction;
}

// libinput reports the absolute ratio to the initial spread at PINCH_END.
// Commit only a completed gesture so release, reversal and cancellation
// cannot launch a second action.
static inline const char *five_action(int fingers, double scale, int cancelled) {
    if (fingers != 5 || cancelled || !isfinite(scale) || scale <= 0) return NULL;
    if (scale <= 0.80) return "cosmic-workspaces";
    if (scale >= 1.20) return "cosmic-show-desktop";
    return NULL;
}
