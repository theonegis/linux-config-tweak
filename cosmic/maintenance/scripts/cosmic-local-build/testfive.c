// Exercise libinput's actual active-contact, post, end and cancel paths.
// Intercept only delivery to the seat, so the build never touches a desktop.
#include "config.h"
#include "evdev-mt-touchpad.h"
#include "swipe.h"
static int begins, ends, observed_cancel, fingers;
static double ratio;
#define gesture_notify_pinch(dev,time,type,n,delta,raw,scale,angle) do { \
    if ((type)==LIBINPUT_EVENT_GESTURE_PINCH_BEGIN) begins++; \
} while (0)
#define gesture_notify_pinch_end(dev,time,n,scale,cancel) do { \
    ends++; fingers=(n); ratio=(scale); observed_cancel=(cancel); \
} while (0)
#include "evdev-mt-touchpad-gestures.c"

static int run(double scale, int rotate, int cancel, int staggered, const char *expected) {
    struct libinput li={0};
    struct libinput_seat seat={.libinput=&li};
    struct input_absinfo abs={.resolution=10};
    struct evdev_device dev={.base.seat=&seat,.abs.absinfo_x=&abs,.abs.absinfo_y=&abs,
        .devname="GXTP7863:00 27C6:01E0 Touchpad"};
    struct tp_touch t[5]={0};
    struct tp_dispatch tp={.device=&dev,.ntouches=5,.num_slots=5,.touches=t,
        .thumb.index=UINT_MAX,.drag_3fg.nfingers=3,.gesture.enabled=true};
    if (staggered) {
        tp.gesture.finger_count=4;
        tp.gesture.state=GESTURE_STATE_SWIPE_START;
    }
    const int pos[5][2]={{-160,0},{-90,-110},{10,-140},{140,-60},{60,160}};
    begins=ends=observed_cancel=fingers=0;
    ratio=0;
    for (int step=0;step<=4;step++) {
        usec_t now=usec_from_millis(500+step*16);
        tp.nfingers_down=step==4?0:5;
        for(int i=0;i<5;i++) {
            t[i].index=i;
            t[i].state=step==4?TOUCH_END:step?TOUCH_UPDATE:TOUCH_BEGIN;
            t[i].button.state=BUTTON_STATE_AREA;
            t[i].scroll.edge_state=EDGE_SCROLL_TOUCH_STATE_AREA;
            double k=step?scale:1.0;
            int x=pos[i][0],y=pos[i][1];
            t[i].point.x=500+step*15+lround(k*(rotate&&step?-y:x));
            t[i].point.y=350+lround(k*(rotate&&step?x:y));
        }
        tp_gesture_update_finger_state(&tp,now);
        tp_gesture_post_events(&tp,now,false);
        if (step==3 && cancel) tp_gesture_cancel(&tp,now);
    }
    const char *action=five_action(fingers,ratio,observed_cancel);
    printf("5 fingers %.2f rotate=%d cancel=%d staggered=%d -> %s\n",ratio,rotate,observed_cancel,staggered,action?action:"none");
    return begins!=1 || ends!=1 || fingers!=5 || cancel!=observed_cancel ||
           fabs(ratio-scale)>0.01 || (expected ? !action || strcmp(expected,action) : !!action);
}
int main(void) {
    int failed=run(0.60,0,0,0,"cosmic-workspaces");
    failed |= run(1.40,0,0,0,"cosmic-show-desktop");
    failed |= run(1,0,0,0,NULL);
    failed |= run(1,1,0,0,NULL);
    failed |= run(1.10,0,0,0,NULL);
    failed |= run(0.60,0,1,0,NULL);
    failed |= run(0.65,0,0,1,"cosmic-workspaces");
    return !!failed;
}
