#include <string.h>
#include <assert.h>
#include "swipe.h"
int main(void){
 struct swipe a={.active=1};
 update(&a,4,-30);update(&a,2,-30);
 assert(!strcmp(finish(&a,0),"cosmic-workspaces"));
 assert(!finish(&a,0));
 a.active=1; update(&a,-4,90);assert(!strcmp(finish(&a,0),"--signal=RTMIN+2"));
 // Both horizontal directions belong exclusively to the compositor.
 a.active=1; update(&a,-90,4);assert(!finish(&a,0));
 a.active=1; update(&a,90,4);assert(!finish(&a,0));
 a.active=1; update(&a,8,1);update(&a,5,100);assert(!finish(&a,0));
 a.active=1; update(&a,80,90);assert(!finish(&a,0));
 a.active=1; update(&a,3,-90);assert(!finish(&a,1));
 a.active=1; update(&a,3,90);assert(!finish(&a,1));
 a.active=1; update(&a,2,59);assert(!finish(&a,0));
 a.active=1; update(&a,0,-80);update(&a,0,75);assert(!finish(&a,0));
 update(&a,2,80);assert(!finish(&a,0));
 assert(!strcmp(five_action(5,0.8,0),"cosmic-workspaces"));
 assert(!strcmp(five_action(5,1.2,0),"cosmic-show-desktop"));
 assert(!five_action(5,0.81,0) && !five_action(5,1.19,0));
 assert(!five_action(4,1.6,0) && !five_action(3,0.5,0) && !five_action(2,0.6,0));
 assert(!five_action(5,0.5,1) && !five_action(5,1.8,1));
 assert(!five_action(5,0,0) && !five_action(5,NAN,0) && !five_action(5,INFINITY,0));
}
