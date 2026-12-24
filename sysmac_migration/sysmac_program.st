(* Sysmac Studio (Omron NJ/NX) Migration ST — Project: PID_V21 (TIA V21) *)

VAR
    IEC_Timer_0 : TONR;
    IEC_Timer_1 : TONR;
    LIMIT_Inst_33 : LIMIT;
    LIMIT_Inst_40 : LIMIT;
    T_CONV_Inst_29 : T_CONV;
    T_CONV_Inst_33 : T_CONV;
    T_CONV_Inst_42 : T_CONV;
    T_CONV_Inst_58 : T_CONV;
    T_CONV_Inst_76 : T_CONV;
END_VAR

(* Network 01 — NID: 1 *)
IF NOT Always_On THEN
    Always_On := TRUE;
END_IF;

(* Network 02 — NID: 110 *)
Sub_Inst_21(in1 := SP, in2 := PV, out => ER);

(* Network 03 — NID: 113 *)
Mul_Inst_21(in1 := ER, in2 := Gain, out => LMN_P);

(* Network 04 — NID: 5 *)
(* Empty network *)

(* Network 05 — NID: 50 *)
IF Always_On THEN
    IEC_Timer_0(IN := Always_On, R := Reset, PT := T#24D, ET => ET);
END_IF;
(* TODO: NW05: Map vendor FB 'TONR' (IEC_Timer_0) to Sysmac Studio equivalent. *)

(* Network 06 — NID: 4 *)
T_CONV_Inst_33(IN := ET, OUT => AuxDI1);
(* TODO: NW06: Map vendor FB 'T_CONV' (T_CONV_Inst_33) to Sysmac Studio equivalent. *)
T_CONV_Inst_42(IN := Last_Time, OUT => AuxDI2);
(* TODO: NW06: Map vendor FB 'T_CONV' (T_CONV_Inst_42) to Sysmac Studio equivalent. *)
Sub_Inst_45(in1 := AuxDI1, in2 := AuxDI2, out => DeltaTimeDI);
Convert_Inst_26(in := DeltaTimeDI, out => Ti_R);
Mul_Inst_29(in1 := Ti_R, in2 := 0.001, out => DeltaTimeR);

(* Network 07 — NID: 38 *)
Last_Time := ET;
IF Reset THEN
    Last_Time := T#0MS;
END_IF;

(* Network 08 — NID: 43 *)
IF Always_On THEN
    IEC_Timer_1(IN := Always_On, R := Reset, PT := T#10S);
END_IF;
(* TODO: NW08: Map vendor FB 'TONR' (IEC_Timer_1) to Sysmac Studio equivalent. *)
IF Always_On THEN
    ResetIECTimerCoil_Inst_37(in := Always_On, operand := IEC_Timer_0);
END_IF;
IF Always_On THEN
    ResetIECTimerCoil_Inst_23(in := Always_On, operand := IEC_Timer_1);
END_IF;
IF Always_On THEN
    Last_Time := T#0MS;
END_IF;
IF Always_On THEN
    Not_Inst_34(in := Always_On);
END_IF;
IF Always_On THEN
    Jump_Inst_38(in := Always_On, label := M001);
END_IF;

(* Network 09 — NID: 50 *)
IF Always_On THEN
    IEC_Timer_0(IN := Always_On, R := Reset, PT := T#24D, ET => ET);
END_IF;
(* TODO: NW09: Map vendor FB 'TONR' (IEC_Timer_0) to Sysmac Studio equivalent. *)

(* Network 10 — NID: 89 *)
IF Reset THEN
    LMN := 0.0;
END_IF;
IF Reset THEN
    ResetIECTimerCoil_Inst_71(in := Reset, operand := IEC_Timer_0);
END_IF;
IF Reset THEN
    Last_Time := T#0MS;
END_IF;
IF Reset THEN
    ResetIECTimerCoil_Inst_23(in := Reset, operand := IEC_Timer_1);
END_IF;
IF Reset THEN
    DeltaTimeR := 0.0;
END_IF;
IF Reset AND NOT Always_On THEN
    Always_On := TRUE;
END_IF;
IF Reset THEN
    ER := 0.0;
END_IF;
IF Reset THEN
    Last_ER := 0.0;
END_IF;
IF Reset THEN
    LMN_P := 0.0;
END_IF;
IF Reset THEN
    LMN_I := 0.0;
END_IF;
IF Reset THEN
    LMN_D := 0.0;
END_IF;
IF Reset THEN
    LMN_AUTO := 0.0;
END_IF;
IF Reset THEN
    ReturnValue_Inst_77(in := Reset, operand := TRUE);
END_IF;

(* Network 11 — NID: 117 *)
T_CONV_Inst_58(IN := Ti, OUT => AuxDI1);
(* TODO: NW11: Map vendor FB 'T_CONV' (T_CONV_Inst_58) to Sysmac Studio equivalent. *)
Convert_Inst_21(in := AuxDI1, out => Ti_R);
Mul_Inst_27(in1 := Ti_R, in2 := 0.001, out => Ti_R);
Gt_Inst_61(in1 := Ti_R, in2 := 0.0);
Div_Inst_43(in1 := LMN_P, in2 := Ti_R, out => AuxR);
Mul_Inst_47(in1 := AuxR, in2 := DeltaTimeR, out => AuxR);
Add_Inst_42(in1 := AuxR, in2 := LMN_I, out => LMN_I);
Not_Inst_64(in := TRUE);
LMN_I := 0.0;

(* Network 12 — NID: 125 *)
T_CONV_Inst_29(IN := Td, OUT => AuxDI1);
(* TODO: NW12: Map vendor FB 'T_CONV' (T_CONV_Inst_29) to Sysmac Studio equivalent. *)
Convert_Inst_47(in := AuxDI1, out => AuxR);
Mul_Inst_52(in1 := AuxR, in2 := 0.001, out => Td_R);
T_CONV_Inst_76(IN := Tm_lag, OUT => AuxDI1);
(* TODO: NW12: Map vendor FB 'T_CONV' (T_CONV_Inst_76) to Sysmac Studio equivalent. *)
Convert_Inst_79(in := AuxDI1, out => AuxR);
Mul_Inst_82(in1 := AuxR, in2 := 0.001, out => Tm_R);
Sub_Inst_174(in1 := ER, in2 := Last_ER, out => DeltaER);
Gt_Inst_56(in1 := Td_R, in2 := 0.0);
IF NOT Man_ON THEN
    Div_Inst_63(in1 := Tm_R, in2 := Td_R, out => AuxR);
END_IF;
IF NOT Man_ON THEN
    Mul_Inst_86(in1 := AuxR, in2 := DeltaTimeR, out => AuxR);
END_IF;
IF NOT Man_ON THEN
    Add_Inst_109(in1 := AuxR, in2 := 1.0, out => AuxR2);
END_IF;
IF NOT Man_ON THEN
    Div_Inst_117(in1 := Tm_R, in2 := AuxR2, out => AuxR);
END_IF;
IF NOT Man_ON THEN
    Mul_Inst_136(in1 := AuxR, in2 := DeltaER, out => AuxR);
END_IF;
IF NOT Man_ON THEN
    Div_Inst_167(in1 := LMN_D, in2 := AuxR2, out => AuxR2);
END_IF;
IF NOT Man_ON THEN
    Add_Inst_168(in1 := AuxR2, in2 := AuxR, out => LMN_D);
END_IF;
IF NOT Man_ON THEN
    Not_Inst_151(in := NOT Man_ON);
END_IF;
IF NOT Man_ON THEN
    LMN_D := 0.0;
END_IF;
Last_ER := ER;

(* Network 13 — NID: 120 *)
Add_Inst_25(in1 := LMN_P, in2 := LMN_I, in3 := LMN_D, out => Ti_R);
LIMIT_Inst_33(MN := LMN_LO, IN := Ti_R, MX := LMN_HI, OUT => LMN_AUTO);
(* TODO: NW13: Map vendor FB 'LIMIT' (LIMIT_Inst_33) to Sysmac Studio equivalent. *)

(* Network 14 — NID: 130 *)
IF Man_ON THEN
    LIMIT_Inst_40(MN := LMN_LO, IN := MAN, MX := LMN_HI, OUT => LMN);
END_IF;
(* TODO: NW14: Map vendor FB 'LIMIT' (LIMIT_Inst_40) to Sysmac Studio equivalent. *)
IF Man_ON THEN
    Not_Inst_33(in := Man_ON);
END_IF;
IF Man_ON THEN
    LMN := LMN_AUTO;
END_IF;

(* Network 15 — NID: 136 *)
Eq_Inst_23(in1 := LMN_LO, in2 := LMN);
Eq_Inst_41(in1 := LMN_HI, in2 := LMN);
IF Man_ON OR TRUE OR TRUE THEN
    Sub_Inst_45(in1 := LMN, in2 := LMN_P, out => AuxR);
END_IF;
IF Man_ON OR TRUE OR TRUE THEN
    Sub_Inst_33(in1 := AuxR, in2 := LMN_D, out => LMN_I);
END_IF;
