#define _GNU_SOURCE
#include <libinput.h>
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
#include <pthread.h>
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
#include <errno.h>
#include "swipe.h"
static struct libinput_event *(*next_event)(struct libinput *);
static _Thread_local struct swipe state;
static void *switch_window(void *action) {
    char *args[]={"systemctl","--user","kill","--kill-whom=main",action,"dam-window.service",NULL};
    pid_t pid;
    if (!posix_spawn(&pid,"/usr/bin/systemctl",NULL,NULL,args,environ)) {
        while (waitpid(pid,NULL,0)<0 && errno==EINTR) {}
    }
    return NULL;
}
__attribute__((constructor)) static void init(void) {
    unsetenv("LD_PRELOAD");
    next_event=dlsym(RTLD_NEXT,"libinput_get_event");
}
struct libinput_event *libinput_get_event(struct libinput *ctx) {
    struct libinput_event *event=next_event(ctx);
    if (!event) return NULL;
    enum libinput_event_type type=libinput_event_get_type(event);
    if (type!=LIBINPUT_EVENT_DEVICE_ADDED &&
        (type<LIBINPUT_EVENT_GESTURE_SWIPE_BEGIN || type>LIBINPUT_EVENT_GESTURE_SWIPE_END)) return event;
    struct libinput_device *dev=libinput_event_get_device(event);
    if (!dev || strcmp(libinput_device_get_name(dev),"GXTP7863:00 27C6:01E0 Touchpad")) return event;
    if (type==LIBINPUT_EVENT_DEVICE_ADDED) {
        if (libinput_device_config_3fg_drag_get_finger_count(dev)>=3) {
            int rc=libinput_device_config_3fg_drag_set_enabled(dev,LIBINPUT_CONFIG_3FG_DRAG_ENABLED_3FG);
            fprintf(stderr,"COSMIC native three-finger drag: %s\n",
                !rc && libinput_device_config_3fg_drag_get_enabled(dev)==LIBINPUT_CONFIG_3FG_DRAG_ENABLED_3FG ? "enabled":"failed");
        }
        return event;
    }
    struct libinput_event_gesture *g=libinput_event_get_gesture_event(event);
    if (type==LIBINPUT_EVENT_GESTURE_SWIPE_BEGIN)
        state=(struct swipe){.active=libinput_event_gesture_get_finger_count(g)==4};
    else if (state.active && type==LIBINPUT_EVENT_GESTURE_SWIPE_UPDATE)
        update(&state,libinput_event_gesture_get_dx(g),libinput_event_gesture_get_dy(g));
    else if (state.active && type==LIBINPUT_EVENT_GESTURE_SWIPE_END) {
        int dir=finish(&state,libinput_event_gesture_get_cancelled(g));
        pthread_t thread;
        if (dir && !pthread_create(&thread,NULL,switch_window,dir<0?"--signal=USR1":"--signal=RTMIN+1"))
            pthread_detach(thread);
    }
    return event;
}
