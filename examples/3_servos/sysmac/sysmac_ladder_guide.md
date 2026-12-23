# Sysmac Studio Ladder (LD) Migration Guide: Motion_Control

- **Source TIA Version:** V18
- **Networks:** 10

Paste global tags from `global_variables.csv` into **Global Variables** and FB instances from `local_variables.csv` into the POU **Internals** tab.

### Network 01 (`NID: 22`)
- `[|↑| MC_MOVEVELOCITY_DB_3.InVelocity] -- ( ) MQ_3`
> Note: Sysmac Studio LD supports inline edge contacts (`↑`/`↓`) directly on contacts instead of separate `R_TRIG`/`F_TRIG` blocks.

### Network 02 (`NID: 26`)
- `[| | Transition] -- ( ) MQ_1`

### Network 03 (`NID: 27`)
- `[|↑| MC_MOVEVELOCITY_DB.InVelocity] -- ( ) MQ_2`
> Note: Sysmac Studio LD supports inline edge contacts (`↑`/`↓`) directly on contacts instead of separate `R_TRIG`/`F_TRIG` blocks.

### Network 04 (`NID: 13`)
- **FB `MC_Power`** (Instance: `MC_POWER_DB`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `Enable` | In (Wire) | `[| | Q_Power]` |
  | `Axis` | In | `PositioningAxis_1` |

- **FB `MC_Power`** (Instance: `MC_POWER_DB_1`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `Enable` | In (Wire) | `[| | Q_Power]` |
  | `Axis` | In | `PositioningAxis_2` |

- **FB `MC_Power`** (Instance: `MC_POWER_DB_2`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `Enable` | In (Wire) | `[| | Q_Power]` |
  | `Axis` | In | `PositioningAxis_3` |


### Network 05 (`NID: 14`)
- **FB `MC_Reset`** (Instance: `MC_RESET_DB`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `Axis` | In | `PositioningAxis_1` |
  | `Execute` | In | `M_Reset` |

- **FB `MC_Reset`** (Instance: `MC_RESET_DB_1`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `Axis` | In | `PositioningAxis_2` |
  | `Execute` | In | `M_Reset` |

- **FB `MC_Reset`** (Instance: `MC_RESET_DB_2`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `Axis` | In | `PositioningAxis_3` |
  | `Execute` | In | `M_Reset` |


### Network 06 (`NID: 15`)
- **FB `MC_MoveVelocity`** (Instance: `MC_MOVEVELOCITY_DB`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `Execute` | In (Wire) | `[| | MQ_1]` |
  | `Axis` | In | `PositioningAxis_1` |
  | `Velocity` | In | `18000.0` |
  | `Acceleration` | In | `1800.0` |
  | `Deceleration` | In | `-1.0` |
  | `Direction` | In | `_mcPositiveDirection` |

- **FB `MC_MoveVelocity`** (Instance: `MC_MOVEVELOCITY_DB_3`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `Execute` | In (Wire) | `[| | MQ_2]` |
  | `Axis` | In | `PositioningAxis_2` |
  | `Velocity` | In | `9000.0` |
  | `Acceleration` | In | `900.0` |
  | `Direction` | In | `_mcCurrentDirection` |

- **FB `MC_MoveVelocity`** (Instance: `MC_MOVEVELOCITY_DB_4`)

  | Pin | Direction | Value / Wire |
  | --- | --- | --- |
  | `EN` | In | `PWR` |
  | `Execute` | In (Wire) | `[| | MQ_3]` |
  | `Axis` | In | `PositioningAxis_3` |
  | `Velocity` | In | `9000.0` |
  | `Acceleration` | In | `900.0` |
  | `Direction` | In | `_mcPositiveDirection` |


### Network 07 (`NID: 17`)
- `(([| | PositioningAxis_1_Actor_Interface_AddressIn_G1_ZSW_Probe1Deflected] -- [| | M_Power] OR [| | Q_Power]) -- [|/| M_Stop]) -- [|/| PositioningAxis_1_Actor_Interface_AddressIn_G1_ZSW_Probe2Deflected] -- ( ) Q_Power`

### Network 08 (`NID: 18`)
- `(([| | PositioningAxis_1_Actor_Interface_AddressIn_G1_ZSW_Probe1Deflected] -- [| | Runnig_Servo] OR [| | Transition]) -- [|/| M_Stop]) -- [|/| PositioningAxis_1_Actor_Interface_AddressIn_G1_ZSW_Probe2Deflected] -- ( ) Transition`

### Network 09 (`NID: 29`)
- `[| | MQ_1] -- [| | MQ_2] -- [| | MQ_3] -- ( ) Reversa`

### Network 10 (`NID: 30`)
- `[| | Marca_de_Reversa] OR [| | Reversa] -- ( ) Reversa`
