#include "evdev-mt-touchpad-gestures.c"
int main(void){
 struct libinput li={0};
 struct libinput_seat seat={.libinput=&li};
 struct input_absinfo abs={.resolution=10};
 struct evdev_device dev={.base.seat=&seat, .abs.absinfo_x=&abs, .abs.absinfo_y=&abs};
 int cases[][4]={{3,110,8,0},{3,11,310,0},{3,35,20,200},{3,0,500,0},{4,110,200,0},{2,110,200,0}};
 int mismatch=0;
 for(int i=0;i<6;i++){
 int *v=cases[i];
 struct tp_touch a={0},b={0};
 a.point.x=b.point.x=v[1]; b.point.y=b.gesture.initial.y=v[3];
 struct tp_dispatch tp={.device=&dev,.num_slots=5,.drag_3fg.nfingers=3,.gesture.enabled=true,.gesture.finger_count=v[0],.gesture.touches={&a,&b},.gesture.state=GESTURE_STATE_UNKNOWN};
 usec_t t=usec_from_millis(v[2]);
 if(v[0]==3 && v[2]>180) tp_gesture_handle_event(&tp,GESTURE_EVENT_HOLD_TIMEOUT,t);
 tp_gesture_detect_motion_gestures(&tp,t);
 printf("%d fingers %.1f mm %d ms: %s\n",v[0],v[1]/10.,v[2],gesture_state_to_str(tp.gesture.state));
 if(tp.gesture.state!=(i<3?GESTURE_STATE_3FG_DRAG_START:i==3?GESTURE_STATE_UNKNOWN:i==4?GESTURE_STATE_SWIPE_START:GESTURE_STATE_SCROLL_START)) mismatch=1;
 }
 return mismatch;
}
