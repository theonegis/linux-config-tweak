#include <string.h>
#include <assert.h>
#include "swipe.h"
int main(void){
 struct swipe a={.active=1}; update(&a,-90,4); assert(finish(&a,0)==-1); assert(finish(&a,0)==0);
 a.active=1; update(&a,90,4);assert(finish(&a,0)==1);
 a.active=1; update(&a,1,8);update(&a,100,5);assert(!finish(&a,0));
 a.active=1; update(&a,90,80);assert(!finish(&a,0));
 a.active=1; update(&a,90,3);assert(!finish(&a,1));
 a.active=1; update(&a,30,2);assert(!finish(&a,0));
 update(&a,80,2);assert(!finish(&a,0));
 assert(!strcmp(five_action(5,0.8,0),"cosmic-workspaces"));
 assert(!strcmp(five_action(5,1.2,0),"cosmic-show-desktop"));
 assert(!five_action(5,0.81,0) && !five_action(5,1.19,0));
 assert(!five_action(4,1.6,0) && !five_action(3,0.5,0) && !five_action(2,0.6,0));
 assert(!five_action(5,0.5,1) && !five_action(5,1.8,1));
 assert(!five_action(5,0,0) && !five_action(5,NAN,0) && !five_action(5,INFINITY,0));
}
