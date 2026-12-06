#include <dlfcn.h>
#include <libinput.h>
#include <stdio.h>
#include <stdlib.h>

__attribute__((constructor)) static void initialize(void)
{
    if (getenv("UMBRIEL_GESTURE_PRELOAD")) {
        unsetenv("LD_PRELOAD");
        unsetenv("UMBRIEL_GESTURE_PRELOAD");
    }
}

struct libinput_event *libinput_get_event(struct libinput *input)
{
    static __typeof__(&libinput_get_event) next_event;
    if (!next_event)
        next_event = (__typeof__(next_event))dlsym(RTLD_NEXT, "libinput_get_event");
    struct libinput_event *event = next_event(input);
    if (event && libinput_event_get_type(event) == LIBINPUT_EVENT_DEVICE_ADDED) {
        struct libinput_device *device = libinput_event_get_device(event);
        if (libinput_device_config_3fg_drag_get_finger_count(device) >= 3 &&
            libinput_device_config_3fg_drag_set_enabled(device, LIBINPUT_CONFIG_3FG_DRAG_ENABLED_3FG) ==
                LIBINPUT_CONFIG_STATUS_SUCCESS) {
            fprintf(stderr, "umbriel-gestures: three-finger drag enabled on %s\n", libinput_device_get_name(device));
        }
    }
    return event;
}
