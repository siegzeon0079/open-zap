(* Sysmac Studio (Omron NJ/NX) Migration ST — Project: Motion_Control (TIA V18) *)

VAR
    MC_MOVEVELOCITY_DB : MC_MoveVelocity;
    MC_MOVEVELOCITY_DB_3 : MC_MoveVelocity;
    MC_MOVEVELOCITY_DB_4 : MC_MoveVelocity;
    MC_POWER_DB : MC_Power;
    MC_POWER_DB_1 : MC_Power;
    MC_POWER_DB_2 : MC_Power;
    MC_RESET_DB : MC_Reset;
    MC_RESET_DB_1 : MC_Reset;
    MC_RESET_DB_2 : MC_Reset;
END_VAR

(* Network 01 — NID: 22 *)
(* TODO: NW01 — replace rising edge contact on MC_MOVEVELOCITY_DB_3.InVelocity with R_TRIG *)
MQ_3 := MC_MOVEVELOCITY_DB_3.InVelocity;

(* Network 02 — NID: 26 *)
MQ_1 := Transition;

(* Network 03 — NID: 27 *)
(* TODO: NW03 — replace rising edge contact on MC_MOVEVELOCITY_DB.InVelocity with R_TRIG *)
MQ_2 := MC_MOVEVELOCITY_DB.InVelocity;

(* Network 04 — NID: 13 *)
MC_POWER_DB(Enable := Q_Power, Axis := PositioningAxis_1);
MC_POWER_DB_1(Enable := Q_Power, Axis := PositioningAxis_2);
MC_POWER_DB_2(Enable := Q_Power, Axis := PositioningAxis_3);

(* Network 05 — NID: 14 *)
MC_RESET_DB(Axis := PositioningAxis_1, Execute := M_Reset);
MC_RESET_DB_1(Axis := PositioningAxis_2, Execute := M_Reset);
MC_RESET_DB_2(Axis := PositioningAxis_3, Execute := M_Reset);

(* Network 06 — NID: 15 *)
MC_MOVEVELOCITY_DB(Execute := MQ_1, Axis := PositioningAxis_1, Velocity := 18000.0, Acceleration := 1800.0, Deceleration := -1.0, Direction := 1);
(* TODO: NW06: Verify MC_MOVEVELOCITY_DB.Direction enum mapping (_mcCurrentDirection / _mcPositiveDirection / _mcNegativeDirection / _mcShortestWay). *)
(* TODO: NW06: Replace negative Deceleration := -1.0 on MC_MOVEVELOCITY_DB; Siemens -1.0 means 'use axis default', whereas Omron NJ/NX requires non-negative LREAL (>= 0.0). *)
MC_MOVEVELOCITY_DB_3(Execute := MQ_2, Axis := PositioningAxis_2, Velocity := 9000.0, Acceleration := 900.0, Direction := 0);
(* TODO: NW06: Verify MC_MOVEVELOCITY_DB_3.Direction enum mapping (_mcCurrentDirection / _mcPositiveDirection / _mcNegativeDirection / _mcShortestWay). *)
MC_MOVEVELOCITY_DB_4(Execute := MQ_3, Axis := PositioningAxis_3, Velocity := 9000.0, Acceleration := 900.0, Direction := 1);
(* TODO: NW06: Verify MC_MOVEVELOCITY_DB_4.Direction enum mapping (_mcCurrentDirection / _mcPositiveDirection / _mcNegativeDirection / _mcShortestWay). *)

(* Network 07 — NID: 17 *)
Q_Power := (((PositioningAxis_1_Actor_Interface_AddressIn_G1_ZSW_Probe1Deflected AND M_Power) OR Q_Power) AND NOT M_Stop) AND NOT PositioningAxis_1_Actor_Interface_AddressIn_G1_ZSW_Probe2Deflected;

(* Network 08 — NID: 18 *)
Transition := (((PositioningAxis_1_Actor_Interface_AddressIn_G1_ZSW_Probe1Deflected AND Runnig_Servo) OR Transition) AND NOT M_Stop) AND NOT PositioningAxis_1_Actor_Interface_AddressIn_G1_ZSW_Probe2Deflected;

(* Network 09 — NID: 29 *)
Reversa := MQ_1 AND MQ_2 AND MQ_3;

(* Network 10 — NID: 30 *)
Reversa := Marca_de_Reversa OR Reversa;
