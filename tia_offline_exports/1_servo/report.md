# TIA Portal Offline Extract: Project1

- **Source:** `Samples\1_servo.zap18`
- **TIA Version:** V18 (`Project1.ap18`)
- **PLF Stats:** `2,134,249` bytes | `165` logical blobs (`286` zlib chunks)
- **LAD Extraction:** `10` `<FlgNet>` networks | `37/37` (100.0%) operands resolved

## Hardware MLFBs
- `1FK2103-4AG0x-xMxx`
- `1FK2103-4AGxx-xxxx`
- `6ES7 511-1TK01-0AB0`
- `6ES7 590-1***0-0AA0`
- `6ES7511-1AK00-0AB0`
- `6ES7591-1AA00-0AA0`
- `6SL3210-5HB10-4xFx`

## Technology Objects (Inventory)
- **Types:** `FBT.TO.SMC.TO_Axis.V6.0`, `FBT.TO.SMC.TO_Object.V6.0`, `FBT.TO.SMC.TO_PositioningAxis.V6.0`, `FBT.TO.SMC.TO_SpeedAxis.V6.0`
- **Instances:** `PositioningAxis_1`

## Tag Addresses (Watch Tables)
| Tag | Address |
| --- | --- |
| `PositioningAxis_1_Actor_Interface_AddressIn.G1_ZSW.Probe1Deflected` | `%I266.0` |
| `PositioningAxis_1_Actor_Interface_AddressIn.G1_ZSW.Probe2Deflected` | `%I266.1` |
| `enable_move` | `%M100.0` |
| `enable_home` | `%M100.1` |
| `enable_reset` | `%M100.2` |
| `enable_power` | `%M100.4` |

## Decoded LAD Networks
### Network 01 (`RAW`)
- **Coil**: `operand`=`enable_reset`

### Network 02 (`RAW`)
- **Coil**: `operand`=`enable_home`

### Network 03 (`RAW`)
- **Contact**: `operand`=`PositioningAxis_1_Actor_Interface_AddressIn.G1_ZSW.Probe1Deflected`
- **Coil**: `operand`=`enable_move`

### Network 04 (`RAW`)
- **Contact**: `operand`=`PositioningAxis_1_Actor_Interface_AddressIn.G1_ZSW.Probe2Deflected`
- **Coil**: `operand`=`enable_power`

### Network 05 (`RAW`)
- **Coil**: `operand`=`enable_move`
- **Move**: `in`=`5000.0`, `out1`=`DB_calc.positionSD`

### Network 06 (`BLOB@0x11d2c0`)
- **MC_RESET** (`MC_RESET_DB_1`): `Axis`=`PositioningAxis_1`, `Execute`=`enable_reset`

### Network 07 (`BLOB@0x11d69e`)
- **MC_POWER** (`MC_POWER_DB`): `Axis`=`PositioningAxis_1`, `Enable`=`enable_power`

### Network 08 (`BLOB@0x11da6d`)
- **MC_HOME** (`MC_HOME_DB`): `Axis`=`PositioningAxis_1`, `Execute`=`enable_home`

### Network 09 (`BLOB@0x11de6e`)
- **MC_MOVEABSOLUTE** (`MC_MOVEABSOLUTE_DB`): `Axis`=`PositioningAxis_1`, `Execute`=`enable_move`, `Position`=`DB_calc.positionSD`, `Velocity`=`DB_calc.velocitySD`, `Acceleration`=`3000.0`, `Jerk`=`1.0`

### Network 10 (`BLOB@0x11f9eb`)
- **Coil**: `operand`=`enable_move`
- **Move**: `in`=`250.0`, `out1`=`DB_calc.velocitySD`
- **SEL**: `G`=`PositioningAxis_1_Actor_Interface_AddressIn.G1_ZSW.Probe1Deflected`, `IN0`=`1`, `IN1`=`2`, `OUT`=`MC_MOVEABSOLUTE_DB.Direction`
