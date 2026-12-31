(* Shared IEC 61131-3 sorting controller for ChronoPLC Phase 2.
   Used by both OpenPLC Runtime v3 and Beremiz/MatIEC native C runtime.
   Nominal cycle: 10 ms. *)

PROGRAM ChronoSorter
  VAR
    enable         AT %IX0.0 : BOOL;
    route_bit      AT %IX0.1 : BOOL;
    sensor_present AT %IX0.2 : BOOL;
    motor          AT %QX0.0 : BOOL;
    gate_a         AT %QX0.1 : BOOL;
    gate_b         AT %QX0.2 : BOOL;
    heartbeat      AT %QW0   : INT := 0;
  END_VAR

  heartbeat := (heartbeat + 1) MOD 30000;

  IF enable THEN
    motor := TRUE;
    IF sensor_present THEN
      gate_a := NOT route_bit;
      gate_b := route_bit;
    ELSE
      gate_a := FALSE;
      gate_b := FALSE;
    END_IF;
  ELSE
    motor  := FALSE;
    gate_a := FALSE;
    gate_b := FALSE;
  END_IF;
END_PROGRAM

CONFIGURATION Config0
  RESOURCE Res0 ON PLC
    TASK task0(INTERVAL := T#10ms, PRIORITY := 0);
    PROGRAM instance0 WITH task0 : ChronoSorter;
  END_RESOURCE
END_CONFIGURATION
