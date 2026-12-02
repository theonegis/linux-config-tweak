#pragma once

#include <wayland-server-core.h>

__attribute__((visibility("hidden")))
void ipc_action(struct wl_event_loop *loop, const char *action);
