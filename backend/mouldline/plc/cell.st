PROGRAM Cell
(* Paint cell sequence. Every movement needs Ready, which falls at once on any trip.
   EStopOk and GuardOk come from a separate safety controller, which itself removes power.
   This program only reports them and restarts in an orderly way. It is not a safety function. *)
VAR_INPUT
  Start, Stop, Reset : BOOL;                 (* push buttons *)
  EStopOk, GuardOk : BOOL;                   (* states from the safety controller *)
  AirOk, ExtractOk, PaintOk : BOOL;          (* air pressure, booth airflow, paint level *)
  PartAtCamera, PartAtGun, PartAtExit : BOOL;
  ExitClear : BOOL;                          (* drying rack has room *)
  VisionDone, VisionGood : BOOL;
  RobotReady, RobotDone, RobotFault : BOOL;
END_VAR
VAR_OUTPUT
  Belt, Camera, RobotGo, GunPower, Fan, Reject : BOOL;
  Lamp : INT;                                (* 0 off, 1 green, 2 amber, 3 red *)
  Alarm : INT;                               (* first cause of the stop, 0 when none *)
  State : INT;
  Good, Bad : INT;
END_VAR
VAR
  Ready, Trip, PartOk : BOOL;
  StartEdge, ResetEdge : R_TRIG;
  FanUp, Purge, StepTime, CamTime, PaintTime : TON;
END_VAR
VAR CONSTANT
  STOPPED : INT := 0;
  STARTING : INT := 1;
  FEED : INT := 2;
  LOOK : INT := 3;
  CARRY : INT := 4;
  PAINT : INT := 5;
  CLEAR : INT := 6;
  FAULT : INT := 9;
END_VAR

StartEdge(CLK := Start);
ResetEdge(CLK := Reset);

(* The booth fan needs three seconds to reach speed. *)
FanUp(IN := Fan, PT := T#3s);

(* First cause wins and stays until someone presses reset. *)
IF Alarm = 0 AND State <> STOPPED THEN
  IF NOT EStopOk THEN Alarm := 1;
  ELSIF NOT GuardOk THEN Alarm := 2;
  ELSIF NOT AirOk THEN Alarm := 3;
  ELSIF FanUp.Q AND NOT ExtractOk THEN Alarm := 4;
  ELSIF RobotFault THEN Alarm := 5;
  ELSIF State = PAINT AND NOT PaintOk THEN Alarm := 9;
  END_IF;
END_IF;
Trip := Alarm <> 0 OR NOT EStopOk OR NOT GuardOk;
IF Trip AND State <> STOPPED THEN
  State := FAULT;
END_IF;

(* Watchdogs: no step may last for ever. *)
StepTime(IN := Belt AND (State = CARRY OR State = CLEAR), PT := T#12s);
CamTime(IN := State = LOOK, PT := T#4s);
PaintTime(IN := State = PAINT, PT := T#90s);
IF Alarm = 0 THEN
  IF StepTime.Q THEN Alarm := 6;
  ELSIF CamTime.Q THEN Alarm := 7;
  ELSIF PaintTime.Q THEN Alarm := 8;
  END_IF;
  IF Alarm <> 0 THEN State := FAULT; END_IF;
END_IF;

CASE State OF
  0: (* stopped: a part left under the gun must be taken away by hand first *)
    IF StartEdge.Q AND NOT Trip AND NOT PartAtGun THEN State := STARTING; END_IF;
  1: (* starting: fan up to speed, robot at home *)
    IF FanUp.Q AND ExtractOk AND RobotReady THEN State := FEED; END_IF;
  2: (* bring a part under the camera *)
    IF Stop THEN State := STOPPED;
    ELSIF PartAtCamera THEN State := LOOK; END_IF;
  3: (* wait for the picture *)
    IF VisionDone THEN
      PartOk := VisionGood;
      State := CARRY;
    END_IF;
  4: (* move on: to the gun if good, straight through if not *)
    IF PartOk AND PartAtGun THEN
      IF PaintOk AND RobotReady THEN State := PAINT; END_IF;
    ELSIF NOT PartOk AND PartAtExit THEN
      Bad := Bad + 1;
      State := FEED;
    END_IF;
  5: (* paint *)
    IF RobotDone THEN State := CLEAR; END_IF;
  6: (* carry the painted part out when there is room *)
    IF PartAtExit THEN
      Good := Good + 1;
      State := FEED;
    END_IF;
  9: (* fault: the cause must be gone before reset works *)
    IF ResetEdge.Q AND EStopOk AND GuardOk AND AirOk AND NOT RobotFault THEN
      Alarm := 0;
      State := STOPPED;
    END_IF;
ELSE
  State := FAULT;
END_CASE;

(* The fan runs whenever the cell does, and for ten seconds after, to clear the mist. *)
Purge(IN := State = STOPPED OR State = FAULT, PT := T#10s);
Fan := EStopOk AND (State <> STOPPED OR NOT Purge.Q);

(* Outputs. Ready is worked out last, so that nothing moves in the scan that trips. *)
Ready := State <> STOPPED AND State <> FAULT AND EStopOk AND GuardOk;
Belt := Ready AND (State = FEED AND NOT PartAtCamera OR State = CARRY AND NOT (PartOk AND PartAtGun) OR State = CLEAR AND ExitClear);
Camera := Ready AND State = LOOK;
RobotGo := Ready AND State = PAINT;
GunPower := RobotGo AND ExtractOk AND AirOk AND PaintOk;
Reject := Ready AND State = CARRY AND NOT PartOk;
IF State = FAULT THEN Lamp := 3;
ELSIF NOT Ready THEN Lamp := 0;
ELSIF State = CARRY AND NOT PaintOk OR State = CLEAR AND NOT ExitClear THEN Lamp := 2;
ELSE Lamp := 1;
END_IF;
END_PROGRAM
