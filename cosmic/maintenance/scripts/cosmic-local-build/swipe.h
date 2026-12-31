#include <stddef.h>
#include <math.h>
struct swipe { int active, first, vertical; double x,y; };
static void update(struct swipe *s, double x, double y) {
    // Use COSMIC's first-frame axis choice so one swipe cannot run both actions.
    if (!s->first) { s->first=1; s->vertical=fabs(y)>=fabs(x); }
    s->x+=x; s->y+=y;
}
static const char *finish(struct swipe *s,int cancelled) {
    const char *action=NULL;
    if (s->active && !cancelled && s->vertical && fabs(s->y)>=60 && fabs(s->y)>1.5*fabs(s->x))
        action=s->y<0 ? "cosmic-workspaces" : "--signal=RTMIN+2";
    *s=(struct swipe){0};
    return action;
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
