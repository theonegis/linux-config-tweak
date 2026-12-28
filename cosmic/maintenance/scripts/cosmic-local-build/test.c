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
}
