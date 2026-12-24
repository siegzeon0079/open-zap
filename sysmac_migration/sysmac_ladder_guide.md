# Sysmac Studio Ladder (LD) Migration Guide: PID_V21

- **Source TIA Version:** V21
- **Networks:** 15

Paste global tags from `global_variables.csv` into **Global Variables** and FB instances from `local_variables.csv` into the POU **Internals** tab.

### Network 01 (`NID: 1`)
- `[|/| Always_On] -- (S) Always_On`

### Network 02 (`NID: 110`)
- **FB `Sub`** (Instance: `Sub_Inst_21`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `SP` |
  | `in2` | In | `PV` |
  | `out` | Out | `ER` |


### Network 03 (`NID: 113`)
- **FB `Mul`** (Instance: `Mul_Inst_21`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `ER` |
  | `in2` | In | `Gain` |
  | `out` | Out | `LMN_P` |


### Network 04 (`NID: 5`)
*(Empty network)*

### Network 05 (`NID: 50`)
- **FB `TONR`** (Instance: `IEC_Timer_0`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[| | Always_On]` |
  | `IN` | In (Wire) | `[| | Always_On]` |
  | `R` | In (Wire) | `[| | Reset]` |
  | `PT` | In | `T#24D` |
  | `ET` | Out | `ET` |


### Network 06 (`NID: 4`)
- **FB `T_CONV`** (Instance: `T_CONV_Inst_33`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `IN` | In | `ET` |
  | `OUT` | Out | `AuxDI1` |

- **FB `T_CONV`** (Instance: `T_CONV_Inst_42`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `IN` | In | `Last_Time` |
  | `OUT` | Out | `AuxDI2` |

- **FB `Sub`** (Instance: `Sub_Inst_45`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `AuxDI1` |
  | `in2` | In | `AuxDI2` |
  | `out` | Out | `DeltaTimeDI` |

- **FB `Convert`** (Instance: `Convert_Inst_26`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in` | In | `DeltaTimeDI` |
  | `out` | Out | `Ti_R` |

- **FB `Mul`** (Instance: `Mul_Inst_29`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `Ti_R` |
  | `in2` | In | `0.001` |
  | `out` | Out | `DeltaTimeR` |


### Network 07 (`NID: 38`)
- `PWR -- [MOVE] ET -> Last_Time`
- `[| | Reset] -- [MOVE] T#0MS -> Last_Time`

### Network 08 (`NID: 43`)
- **FB `TONR`** (Instance: `IEC_Timer_1`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[| | Always_On]` |
  | `IN` | In (Wire) | `[| | Always_On]` |
  | `R` | In (Wire) | `[| | Reset]` |
  | `PT` | In | `T#10S` |

- **FB `ResetIECTimerCoil`** (Instance: `ResetIECTimerCoil_Inst_37`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[| | Always_On]` |
  | `in` | In (Wire) | `[| | Always_On]` |
  | `operand` | In | `IEC_Timer_0` |

- **FB `ResetIECTimerCoil`** (Instance: `ResetIECTimerCoil_Inst_23`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[| | Always_On]` |
  | `in` | In (Wire) | `[| | Always_On]` |
  | `operand` | In | `IEC_Timer_1` |

- `[| | Always_On] -- [MOVE] T#0MS -> Last_Time`
- **FB `Not`** (Instance: `Not_Inst_34`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[| | Always_On]` |
  | `in` | In (Wire) | `[| | Always_On]` |

- **FB `Jump`** (Instance: `Jump_Inst_38`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[| | Always_On]` |
  | `in` | In (Wire) | `[| | Always_On]` |
  | `label` | In | `M001` |


### Network 09 (`NID: 50`)
- **FB `TONR`** (Instance: `IEC_Timer_0`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[| | Always_On]` |
  | `IN` | In (Wire) | `[| | Always_On]` |
  | `R` | In (Wire) | `[| | Reset]` |
  | `PT` | In | `T#24D` |
  | `ET` | Out | `ET` |


### Network 10 (`NID: 89`)
- `[| | Reset] -- [MOVE] 0.0 -> LMN`
- **FB `ResetIECTimerCoil`** (Instance: `ResetIECTimerCoil_Inst_71`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[| | Reset]` |
  | `in` | In (Wire) | `[| | Reset]` |
  | `operand` | In | `IEC_Timer_0` |

- `[| | Reset] -- [MOVE] T#0MS -> Last_Time`
- **FB `ResetIECTimerCoil`** (Instance: `ResetIECTimerCoil_Inst_23`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[| | Reset]` |
  | `in` | In (Wire) | `[| | Reset]` |
  | `operand` | In | `IEC_Timer_1` |

- `[| | Reset] -- [MOVE] 0.0 -> DeltaTimeR`
- `[| | Reset] -- [|/| Always_On] -- (S) Always_On`
- `[| | Reset] -- [MOVE] 0.0 -> ER`
- `[| | Reset] -- [MOVE] 0.0 -> Last_ER`
- `[| | Reset] -- [MOVE] 0.0 -> LMN_P`
- `[| | Reset] -- [MOVE] 0.0 -> LMN_I`
- `[| | Reset] -- [MOVE] 0.0 -> LMN_D`
- `[| | Reset] -- [MOVE] 0.0 -> LMN_AUTO`
- **FB `ReturnValue`** (Instance: `ReturnValue_Inst_77`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[| | Reset]` |
  | `in` | In (Wire) | `[| | Reset]` |
  | `operand` | In | `TRUE` |


### Network 11 (`NID: 117`)
- **FB `T_CONV`** (Instance: `T_CONV_Inst_58`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `IN` | In | `Ti` |
  | `OUT` | Out | `AuxDI1` |

- **FB `Convert`** (Instance: `Convert_Inst_21`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in` | In | `AuxDI1` |
  | `out` | Out | `Ti_R` |

- **FB `Mul`** (Instance: `Mul_Inst_27`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `Ti_R` |
  | `in2` | In | `0.001` |
  | `out` | Out | `Ti_R` |

- **FB `Gt`** (Instance: `Gt_Inst_61`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `Ti_R` |
  | `in2` | In | `0.0` |

- **FB `Div`** (Instance: `Div_Inst_43`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `LMN_P` |
  | `in2` | In | `Ti_R` |
  | `out` | Out | `AuxR` |

- **FB `Mul`** (Instance: `Mul_Inst_47`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `AuxR` |
  | `in2` | In | `DeltaTimeR` |
  | `out` | Out | `AuxR` |

- **FB `Add`** (Instance: `Add_Inst_42`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `AuxR` |
  | `in2` | In | `LMN_I` |
  | `out` | Out | `LMN_I` |

- **FB `Not`** (Instance: `Not_Inst_64`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in` | In (Wire) | `PWR` |

- `PWR -- [MOVE] 0.0 -> LMN_I`

### Network 12 (`NID: 125`)
- **FB `T_CONV`** (Instance: `T_CONV_Inst_29`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `IN` | In | `Td` |
  | `OUT` | Out | `AuxDI1` |

- **FB `Convert`** (Instance: `Convert_Inst_47`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in` | In | `AuxDI1` |
  | `out` | Out | `AuxR` |

- **FB `Mul`** (Instance: `Mul_Inst_52`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `AuxR` |
  | `in2` | In | `0.001` |
  | `out` | Out | `Td_R` |

- **FB `T_CONV`** (Instance: `T_CONV_Inst_76`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `IN` | In | `Tm_lag` |
  | `OUT` | Out | `AuxDI1` |

- **FB `Convert`** (Instance: `Convert_Inst_79`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in` | In | `AuxDI1` |
  | `out` | Out | `AuxR` |

- **FB `Mul`** (Instance: `Mul_Inst_82`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `AuxR` |
  | `in2` | In | `0.001` |
  | `out` | Out | `Tm_R` |

- **FB `Sub`** (Instance: `Sub_Inst_174`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `ER` |
  | `in2` | In | `Last_ER` |
  | `out` | Out | `DeltaER` |

- **FB `Gt`** (Instance: `Gt_Inst_56`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `Td_R` |
  | `in2` | In | `0.0` |

- **FB `Div`** (Instance: `Div_Inst_63`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[|/| Man_ON]` |
  | `in1` | In | `Tm_R` |
  | `in2` | In | `Td_R` |
  | `out` | Out | `AuxR` |

- **FB `Mul`** (Instance: `Mul_Inst_86`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[|/| Man_ON]` |
  | `in1` | In | `AuxR` |
  | `in2` | In | `DeltaTimeR` |
  | `out` | Out | `AuxR` |

- **FB `Add`** (Instance: `Add_Inst_109`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[|/| Man_ON]` |
  | `in1` | In | `AuxR` |
  | `in2` | In | `1.0` |
  | `out` | Out | `AuxR2` |

- **FB `Div`** (Instance: `Div_Inst_117`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[|/| Man_ON]` |
  | `in1` | In | `Tm_R` |
  | `in2` | In | `AuxR2` |
  | `out` | Out | `AuxR` |

- **FB `Mul`** (Instance: `Mul_Inst_136`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[|/| Man_ON]` |
  | `in1` | In | `AuxR` |
  | `in2` | In | `DeltaER` |
  | `out` | Out | `AuxR` |

- **FB `Div`** (Instance: `Div_Inst_167`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[|/| Man_ON]` |
  | `in1` | In | `LMN_D` |
  | `in2` | In | `AuxR2` |
  | `out` | Out | `AuxR2` |

- **FB `Add`** (Instance: `Add_Inst_168`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[|/| Man_ON]` |
  | `in1` | In | `AuxR2` |
  | `in2` | In | `AuxR` |
  | `out` | Out | `LMN_D` |

- **FB `Not`** (Instance: `Not_Inst_151`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[|/| Man_ON]` |
  | `in` | In (Wire) | `[|/| Man_ON]` |

- `[|/| Man_ON] -- [MOVE] 0.0 -> LMN_D`
- `PWR -- [MOVE] ER -> Last_ER`

### Network 13 (`NID: 120`)
- **FB `Add`** (Instance: `Add_Inst_25`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `LMN_P` |
  | `in2` | In | `LMN_I` |
  | `in3` | In | `LMN_D` |
  | `out` | Out | `Ti_R` |

- **FB `LIMIT`** (Instance: `LIMIT_Inst_33`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `MN` | In | `LMN_LO` |
  | `IN` | In | `Ti_R` |
  | `MX` | In | `LMN_HI` |
  | `OUT` | Out | `LMN_AUTO` |


### Network 14 (`NID: 130`)
- **FB `LIMIT`** (Instance: `LIMIT_Inst_40`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[| | Man_ON]` |
  | `MN` | In | `LMN_LO` |
  | `IN` | In | `MAN` |
  | `MX` | In | `LMN_HI` |
  | `OUT` | Out | `LMN` |

- **FB `Not`** (Instance: `Not_Inst_33`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[| | Man_ON]` |
  | `in` | In (Wire) | `[| | Man_ON]` |

- `[| | Man_ON] -- [MOVE] LMN_AUTO -> LMN`

### Network 15 (`NID: 136`)
- **FB `Eq`** (Instance: `Eq_Inst_23`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `LMN_LO` |
  | `in2` | In | `LMN` |

- **FB `Eq`** (Instance: `Eq_Inst_41`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `in1` | In | `LMN_HI` |
  | `in2` | In | `LMN` |

- **FB `Sub`** (Instance: `Sub_Inst_45`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[| | Man_ON] OR PWR OR PWR` |
  | `in1` | In | `LMN` |
  | `in2` | In | `LMN_P` |
  | `out` | Out | `AuxR` |

- **FB `Sub`** (Instance: `Sub_Inst_33`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `[| | Man_ON] OR PWR OR PWR` |
  | `in1` | In | `AuxR` |
  | `in2` | In | `LMN_D` |
  | `out` | Out | `LMN_I` |
