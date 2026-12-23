(* Sysmac Studio (Omron NJ/NX) Migration ST — Project: Motion_Control (TIA V18) *)

(* Network 01 — NID: 22 *)
MQ_3 := MC_MOVEVELOCITY_DB_3_InVelocity;

(* Network 02 — NID: 26 *)
MQ_1 := Transition;

(* Network 03 — NID: 27 *)
MQ_2 := MC_MOVEVELOCITY_DB_InVelocity;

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
MC_MOVEVELOCITY_DB_3(Execute := MQ_2, Axis := PositioningAxis_2, Velocity := 9000.0, Acceleration := 900.0, Direction := 0);
MC_MOVEVELOCITY_DB_4(Execute := MQ_3, Axis := PositioningAxis_3, Velocity := 9000.0, Acceleration := 900.0, Direction := 1);

(* Network 07 — NID: 17 *)
Q_Power := (((PositioningAxis_1_Actor_Interface_AddressIn_G1_ZSW_Probe1Deflected AND M_Power) OR Q_Power) AND NOT M_Stop) AND NOT PositioningAxis_1_Actor_Interface_AddressIn_G1_ZSW_Probe2Deflected;

(* Network 08 — NID: 18 *)
Transition := (((PositioningAxis_1_Actor_Interface_AddressIn_G1_ZSW_Probe1Deflected AND Runnig_Servo) OR Transition) AND NOT M_Stop) AND NOT PositioningAxis_1_Actor_Interface_AddressIn_G1_ZSW_Probe2Deflected;

(* Network 09 — NID: 29 *)
Reversa := MQ_1 AND MQ_2 AND MQ_3;

(* Network 10 — NID: 30 *)
Reversa := Marca_de_Reversa OR Reversa;
