#ifdef  DISABLE_EN_ENO_PARAMETERS
  #include "iec_std_FB_no_ENENO_impl.h"
#else
  #include "iec_std_FB_impl.h"
#endif

#ifndef __POUS_INIT_ONLY__
static void CHRONOSORTER_init__(CHRONOSORTER_data__ *data__, BOOL retain);
static void CHRONOSORTER_body__(CHRONOSORTER_data__ *data__);
#endif

#ifndef __POUS_INIT_ONLY__
static void CHRONOSORTER_init__(CHRONOSORTER_data__ *data__, BOOL retain) {
  __INIT_LOCATED(BOOL,__IX0_0,data__->ENABLE,retain)
  __INIT_LOCATED_VALUE(data__->ENABLE,__BOOL_LITERAL(FALSE))
  __INIT_LOCATED(BOOL,__IX0_1,data__->ROUTE_BIT,retain)
  __INIT_LOCATED_VALUE(data__->ROUTE_BIT,__BOOL_LITERAL(FALSE))
  __INIT_LOCATED(BOOL,__IX0_2,data__->SENSOR_PRESENT,retain)
  __INIT_LOCATED_VALUE(data__->SENSOR_PRESENT,__BOOL_LITERAL(FALSE))
  __INIT_LOCATED(BOOL,__QX0_0,data__->MOTOR,retain)
  __INIT_LOCATED_VALUE(data__->MOTOR,__BOOL_LITERAL(FALSE))
  __INIT_LOCATED(BOOL,__QX0_1,data__->GATE_A,retain)
  __INIT_LOCATED_VALUE(data__->GATE_A,__BOOL_LITERAL(FALSE))
  __INIT_LOCATED(BOOL,__QX0_2,data__->GATE_B,retain)
  __INIT_LOCATED_VALUE(data__->GATE_B,__BOOL_LITERAL(FALSE))
  __INIT_LOCATED(INT,__QW0,data__->HEARTBEAT,retain)
  __INIT_LOCATED_VALUE(data__->HEARTBEAT,__INT_LITERAL(0))
}

// Code part
static void CHRONOSORTER_body__(CHRONOSORTER_data__ *data__) {
  // Initialise TEMP variables

  __SET_LOCATED(data__->,HEARTBEAT,,((__INT_LITERAL(30000) == 0)?0:((__GET_LOCATED(data__->HEARTBEAT,) + __INT_LITERAL(1)) % __INT_LITERAL(30000))));
  if (__GET_LOCATED(data__->ENABLE,)) {
    __SET_LOCATED(data__->,MOTOR,,__BOOL_LITERAL(TRUE));
    if (__GET_LOCATED(data__->SENSOR_PRESENT,)) {
      __SET_LOCATED(data__->,GATE_A,,!(__GET_LOCATED(data__->ROUTE_BIT,)));
      __SET_LOCATED(data__->,GATE_B,,__GET_LOCATED(data__->ROUTE_BIT,));
    } else {
      __SET_LOCATED(data__->,GATE_A,,__BOOL_LITERAL(FALSE));
      __SET_LOCATED(data__->,GATE_B,,__BOOL_LITERAL(FALSE));
    };
  } else {
    __SET_LOCATED(data__->,MOTOR,,__BOOL_LITERAL(FALSE));
    __SET_LOCATED(data__->,GATE_A,,__BOOL_LITERAL(FALSE));
    __SET_LOCATED(data__->,GATE_B,,__BOOL_LITERAL(FALSE));
  };

  goto __end;

__end:
  return;
} // CHRONOSORTER_body__() 

#endif




