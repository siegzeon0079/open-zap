# Sysmac Studio Migration Checklist: Motion_Control

- **Source TIA Version:** V18
- **Networks Translated:** 10

## Hardware MLFB Mapping
- [ ] `1FK2103-4AG0x-xMxx` -> Select equivalent Omron NJ/NX CPU, EtherCAT servo drive (1S / G5), or NX I/O slice.
- [ ] `1FK2103-4AGxx-xxxx` -> Select equivalent Omron NJ/NX CPU, EtherCAT servo drive (1S / G5), or NX I/O slice.
- [ ] `6AV2 104-0xxxx-xxxx` -> Select equivalent Omron NJ/NX CPU, EtherCAT servo drive (1S / G5), or NX I/O slice.
- [ ] `6ES7 511-1TK01-0AB0` -> Select equivalent Omron NJ/NX CPU, EtherCAT servo drive (1S / G5), or NX I/O slice.
- [ ] `6ES7 590-1***0-0AA0` -> Select equivalent Omron NJ/NX CPU, EtherCAT servo drive (1S / G5), or NX I/O slice.
- [ ] `6ES7511-1AK00-0AB0` -> Select equivalent Omron NJ/NX CPU, EtherCAT servo drive (1S / G5), or NX I/O slice.
- [ ] `6ES7591-1AA00-0AA0` -> Select equivalent Omron NJ/NX CPU, EtherCAT servo drive (1S / G5), or NX I/O slice.
- [ ] `6SL3210-5HB10-4UF0` -> Select equivalent Omron NJ/NX CPU, EtherCAT servo drive (1S / G5), or NX I/O slice.
- [ ] `6SL3210-5HB10-4XFX` -> Select equivalent Omron NJ/NX CPU, EtherCAT servo drive (1S / G5), or NX I/O slice.
- [ ] `6SL3210-5HB10-4xFx` -> Select equivalent Omron NJ/NX CPU, EtherCAT servo drive (1S / G5), or NX I/O slice.

## Technology Objects & Axis Settings
- [ ] `PositioningAxis_1` (`_sAXIS_REF`): configure EtherCAT node PDO mapping, gear ratio, lead screw pitch, homing mode, and software/hardware limits in Sysmac Axis Settings.
- [ ] `PositioningAxis_2` (`_sAXIS_REF`): configure EtherCAT node PDO mapping, gear ratio, lead screw pitch, homing mode, and software/hardware limits in Sysmac Axis Settings.
- [ ] `PositioningAxis_3` (`_sAXIS_REF`): configure EtherCAT node PDO mapping, gear ratio, lead screw pitch, homing mode, and software/hardware limits in Sysmac Axis Settings.

## HMI Screen Migration (WinCC -> NA Series)
- [ ] `Screen_1` -> Recreate screen layout and tag bindings in Sysmac NA HMI.

## Manual Review Items (`TODO`)
- [ ] NW01 — replace rising edge contact on MC_MOVEVELOCITY_DB_3_InVelocity with R_TRIG
- [ ] NW03 — replace rising edge contact on MC_MOVEVELOCITY_DB_InVelocity with R_TRIG
