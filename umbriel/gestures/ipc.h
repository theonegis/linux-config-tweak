#pragma once

#include <json-c/json.h>
#include <wayland-server-core.h>

struct ipc_request;
typedef void (*ipc_reply)(struct json_object *reply, void *data);

__attribute__((visibility("hidden")))
struct ipc_request *ipc_send(struct wl_event_loop *loop, const char *request, ipc_reply callback, void *data);
__attribute__((visibility("hidden"))) void ipc_cancel(struct ipc_request *request);
