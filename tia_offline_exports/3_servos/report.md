# TIA Portal Offline Extract: Motion_Control

- **Source:** `Samples\3_servos.zap18`
- **TIA Version:** V18 (`Motion_Control.ap18`)
- **PLF Stats:** `2,727,500` bytes | `206` logical blobs (`534` zlib chunks)
- **LAD Extraction:** `10` `<FlgNet>` networks | `73/73` (100.0%) operands resolved

## Hardware MLFBs
- `1FK2103-4AG0x-xMxx`
- `1FK2103-4AGxx-xxxx`
- `6AV2 104-0xxxx-xxxx`
- `6ES7 511-1TK01-0AB0`
- `6ES7 590-1***0-0AA0`
- `6ES7511-1AK00-0AB0`
- `6ES7591-1AA00-0AA0`
- `6SL3210-5HB10-4UF0`
- `6SL3210-5HB10-4XFX`
- `6SL3210-5HB10-4xFx`

## Technology Objects (Inventory)
- **Types:** `FBT.TO.SMC.TO_Axis.V6.0`, `FBT.TO.SMC.TO_Object.V6.0`, `FBT.TO.SMC.TO_PositioningAxis.V6.0`, `FBT.TO.SMC.TO_SpeedAxis.V6.0`
- **Instances:** `PositioningAxis_1`, `PositioningAxis_2`, `PositioningAxis_3`

## WinCC HMI (Inventory)
- **Runtime file (`RtData.plf`) present:** True
- **Screens:** `Screen_1`
- **Widgets:** `Button_1`, `Button_2`, `Button_3`, `Button_4`, `Circle_1`, `Circle_2`, `Circle_3`, `Text field_1`, `Text field_2`, `Text field_3`

## Tag Addresses (Watch Tables)
| Tag | Address |
| --- | --- |
| `PositioningAxis_1_Actor_Interface_AddressIn.G1_ZSW.Probe1Deflected` | `%I266.0` |
| `PositioningAxis_1_Actor_Interface_AddressIn.G1_ZSW.Probe2Deflected` | `%I266.1` |
| `M_Power` | `%M0.0` |
| `M_Reset` | `%M0.1` |
| `M_Stop` | `%M0.2` |
| `Runnig_Servo` | `%M100.0` |

## Decoded LAD Networks
### Network 01 (`RAW`)
- **PContact**: `bit`=`M_InVelocity3`, `operand`=`MC_MOVEVELOCITY_DB_3.InVelocity`
- **Coil**: `operand`=`MQ_3`

### Network 02 (`RAW`)
- **Contact**: `operand`=`Transition`
- **Coil**: `operand`=`MQ_1`

### Network 03 (`RAW`)
- **PContact**: `bit`=`M_InVelocity1`, `operand`=`MC_MOVEVELOCITY_DB.InVelocity`
- **Coil**: `operand`=`MQ_2`

### Network 04 (`BLOB@0x142822`)
- **Contact**: `operand`=`Q_Power`
- **MC_POWER** (`MC_POWER_DB`): `Axis`=`PositioningAxis_1`
- **Contact**: `operand`=`Q_Power`
- **MC_POWER** (`MC_POWER_DB_1`): `Axis`=`PositioningAxis_2`
- **Contact**: `operand`=`Q_Power`
- **MC_POWER** (`MC_POWER_DB_2`): `Axis`=`PositioningAxis_3`

### Network 05 (`BLOB@0x142deb`)
- **MC_RESET** (`MC_RESET_DB`): `Axis`=`PositioningAxis_1`, `Execute`=`M_Reset`
- **MC_RESET** (`MC_RESET_DB_1`): `Axis`=`PositioningAxis_2`, `Execute`=`M_Reset`
- **MC_RESET** (`MC_RESET_DB_2`): `Axis`=`PositioningAxis_3`, `Execute`=`M_Reset`

### Network 06 (`BLOB@0x14330b`)
- **Contact**: `operand`=`MQ_1`
- **MC_MOVEVELOCITY** (`MC_MOVEVELOCITY_DB`): `Axis`=`PositioningAxis_1`, `Velocity`=`18000.0`, `Acceleration`=`1800.0`, `Deceleration`=`-1.0`, `Direction`=`1`
- **Contact**: `operand`=`MQ_2`
- **MC_MOVEVELOCITY** (`MC_MOVEVELOCITY_DB_3`): `Axis`=`PositioningAxis_2`, `Velocity`=`9000.0`, `Acceleration`=`900.0`, `Direction`=`0`
- **Contact**: `operand`=`MQ_3`
- **MC_MOVEVELOCITY** (`MC_MOVEVELOCITY_DB_4`): `Axis`=`PositioningAxis_3`, `Velocity`=`9000.0`, `Acceleration`=`900.0`, `Direction`=`1`

### Network 07 (`BLOB@0x14399e`)
- **Contact**: `operand`=`PositioningAxis_1_Actor_Interface_AddressIn.G1_ZSW.Probe1Deflected`
- **Contact**: `operand`=`M_Power`
- **Contact**: `operand`=`Q_Power`
- **O**
- **Contact**: `operand`=`M_Stop`
- **Contact**: `operand`=`PositioningAxis_1_Actor_Interface_AddressIn.G1_ZSW.Probe2Deflected`
- **Coil**: `operand`=`Q_Power`

### Network 08 (`BLOB@0x143da9`)
- **Contact**: `operand`=`PositioningAxis_1_Actor_Interface_AddressIn.G1_ZSW.Probe1Deflected`
- **Contact**: `operand`=`Runnig_Servo`
- **Contact**: `operand`=`Transition`
- **O**
- **Contact**: `operand`=`M_Stop`
- **Contact**: `operand`=`PositioningAxis_1_Actor_Interface_AddressIn.G1_ZSW.Probe2Deflected`
- **Coil**: `operand`=`Transition`

### Network 09 (`BLOB@0x145166`)
- **Contact**: `operand`=`MQ_1`
- **Contact**: `operand`=`MQ_2`
- **Contact**: `operand`=`MQ_3`
- **Coil**: `operand`=`Reversa`

### Network 10 (`BLOB@0x1454dd`)
- **Contact**: `operand`=`Marca_de_Reversa`
- **Contact**: `operand`=`Reversa`
- **O**
- **Coil**: `operand`=`Reversa`
