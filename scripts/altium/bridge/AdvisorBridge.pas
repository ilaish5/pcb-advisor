{ PCB advisor <-> Altium bridge. Runs inside Altium Designer (DelphiScript).

  The request/response-through-files idea and the way a script is started from the command line are adapted from
  altium-mcp (MIT, Copyright (c) 2025 Siddharth Ahuja, see LICENSE-altium-mcp). Everything else is our own.

  The Python side (scripts/altium/bridge.py) writes <exchange>\request.txt: one command per line, fields separated
  by TAB, a line break inside a text written as the two characters \n. This script runs the commands in order and
  writes <exchange>\response.txt (START first, then one OK/ERR line per command, DONE last) and flushes
  <exchange>\log.txt after every step, so a runtime error (which try/except does not catch and which leaves the
  executor paused) still shows the statement that failed.

  RULE: never rely on try/except for a call that may fail. Altium's script debugger stops at a runtime exception even when
  it is raised inside a try block (seen live: a script paused on a line inside try, and neither -REditScript:Stop nor Run
  from outside released it; only Run (F9) in the script editor did). So CHECK FIRST (nil, count, object kind) and answer
  with Say('ERR ...') and Exit, so that no exception is ever raised. Every PreProcess has its PostProcess in a finally (a stopped step must not leave
  Altium's undo open), Run reports an escaped error, and otherwise the remaining try blocks, none avoidable by a check:
  SaveRetry (a file that is locked) and LibFootprintsBatch (one primitive line Altium refuses).
  The first line of request.txt is TOKEN<TAB>x. The script CONSUMES request.txt when it starts (a RunScript that Altium
  starts late finds none and does nothing, so a request runs at most once), writes start-x.flag once the script runs and
  end-x.flag once, at the very end: a flag of an earlier run (a paused one that was resumed) is never taken for this
  run's. Python only stats log.txt while the script runs (it must never open these files then; Altium saves them without
  sharing) and reads them after the end flag. Without a TOKEN line the flags are start.flag and end.flag.

  Commands:  PROJECT prj | SCH path | PCB path | SAVEPRJ prj | CLEAR path | PARAM path name value | OUTJOB path medium base kind | UNMARK path
             FRAME path x y w h text | TITLEBLOCK path | SAVE path | PING
             RULE pcb kind name scope1 scope2 priority prop=value... | RULESIN pcb | ADDDOC prj path | OUTJOB path medium basepath

  Library commands (stage L2, see "project library" below):
             LIBRELEASE prj intlib | LIBCLOSE libpkg schlib pcblib intlib | FPBATCH pcblib spec | FPREMOVE pcblib name
             SYMBATCH schlib spec | SYMREMOVE schlib name | SYMLINK schlib linksfile | SYMPROPS schlib propsfile
             SYMPARAMS schlib paramsfile | HIDEPINS schlib hidefile | ATTACH3D spec | SAVELIB path kind
             COMPILE libpkg intlib | CHECKINST intlib

  Drawing a sheet (scripts/altium/draw.py makes the lines): DRAWCHECK path replace | REVERT path (close without saving) | REOPEN path PCB|SCH (close without saving, then open the same file again) | DRAWBEGIN path replace [style: 0 = A4, 1 = A3] | PLACE path ref libref schlib x y pins [desx desy comx comy]
             WIRE path x1 y1 x2 y2 | NETLABEL path x y rot text | POWER path x y rot style text | NOERC path x y

  The create-footprints-batch and create-symbols-batch code below (LibFootprintsBatch, LibMakeSymbol,
  LibSymbolsBatch and their helpers PField, SFloat, PinElec, PinOrient) is ported from altium-mcp,
  server/AltiumScript/pcb_utils.pas and schematic_utils.pas:
      MIT License, Copyright (c) 2025 Siddharth Ahuja (full text in LICENSE-altium-mcp, next to this file).
  The link / properties / 3D / compile code is ported from our own kiln-board LibTool.pas. }

const
    REPLACEALL = 1;
    TAG = '[advisor]';

var
    LogLines : TStringList;
    Resp     : TStringList;
    Dir      : String;
    CurPrj   : String;
    Failed   : Boolean;
    Token    : String;
    Touched  : TStringList;

{ The other side (Python) only stats these files while the script runs and reads them after the end flag. The retries are a
  second line of defence: a save that finds the file locked would otherwise stop the whole script. }
procedure SaveRetry(SL: TStringList; Path: String);
var
    n : Integer;
    ok : Boolean;
begin
    ok := False;
    n := 0;
    while (not ok) and (n < 6) do
    begin
        try
            SL.SaveToFile(Path);
            ok := True;
        except
            Sleep(50);
        end;
        n := n + 1;
    end;
end;

procedure Flag(Name: String);
var
    F : TStringList;
begin
    F := TStringList.Create;
    try
        F.Add(Name);
        SaveRetry(F, Dir + Name);
    finally
        F.Free;
    end;
end;

{ start / end flag of this run: start-x.flag, end-x.flag (x = the token Python wrote), start.flag / end.flag without a token }
function FlagName(Kind: String): String;
begin
    if (Token = '') then Result := Kind + '.flag'
    else Result := Kind + '-' + Token + '.flag';
end;

procedure Log(Msg: String);
begin
    LogLines.Add(Msg);
    SaveRetry(LogLines, Dir + 'log.txt');
end;

procedure Say(Msg: String);
begin
    if (Copy(Msg, 1, 3) = 'ERR') then Failed := True;
    Resp.Add(Msg);
    SaveRetry(Resp, Dir + 'response.txt');
end;

{ TAB separated field accessor, 0-based; '' past the end }
function Field(S: String; Index: Integer): String;
var
    i, start, idx : Integer;
begin
    Result := '';
    idx := 0;
    start := 1;
    for i := 1 to Length(S) do
    begin
        if (S[i] = #9) then
        begin
            if (idx = Index) then
            begin
                Result := Copy(S, start, i - start);
                Exit;
            end;
            idx := idx + 1;
            start := i + 1;
        end;
    end;
    if (idx = Index) then
        Result := Copy(S, start, Length(S) - start + 1);
end;

{ Writes the file for sure: the document is marked modified first, a plain save of an unmodified new document does nothing }
{ The open document of a file, or nil. Compared case-insensitively with the separators the same: a path spelled differently was not
  found and the file was opened a second time (or reloaded over unsaved edits). Short 8.3 names are expanded by the Python side.
  Ported from altium-mcp (MIT), server/AltiumScript/other_utils.pas FindOpenDocument, commit c0f86da. }
function SamePathText(Path: String): String;
begin
    Result := LowerCase(StringReplace(Trim(Path), '/', '\', REPLACEALL));
end;

function OpenDocOf(Path: String): IServerDocument;
var
    Module : IServerModule;
    i, j   : Integer;
    Want   : String;
begin
    Result := nil;
    Want := SamePathText(Path);
    if (Want = '') then Exit;       { no path names no document: an unsaved one has an empty FileName and must not be taken for it }
    Result := Client.GetDocumentByPath(Path);
    if (Result <> nil) then Exit;
    for i := 0 to Client.Count - 1 do
    begin
        Module := Client.ServerModule[i];
        if (Module <> nil) then
            for j := 0 to Module.DocumentCount - 1 do
                if (Result = nil) then
                    if (Module.Documents[j] <> nil) then
                        if (SamePathText(Module.Documents[j].FileName) = Want) then Result := Module.Documents[j];
    end;
end;

procedure SaveByPath(Path: String);
var
    D : IDispatch;
begin
    D := OpenDocOf(Path);
    if (D = nil) then
    begin
        Say('ERR not open in Altium: ' + Path);
        Exit;
    end;
    D.Modified := True;
    D.DoFileSave('');
    { saved is saved: a mark that stays on (the save itself, a repour, a rule check) would make the next step refuse the board as
      'unsaved changes'; the Python side reads the file back after every save, so a save that did not happen shows there }
    if (IntToStr(D.Modified) <> '0') then
    begin
        D.SetModified(False);
        Log('cleared the modified mark left after the save');
    end;
    Log('saved ' + Path);
end;

procedure OpenProject(Path: String);
var
    P : IDispatch;
begin
    P := GetWorkspace.DM_GetProjectFromPath(Path);
    if (P = nil) then
    begin
        ResetParameters;
        AddStringParameter('ObjectKind', 'Project');
        AddStringParameter('FileName', Path);
        RunProcess('WorkspaceManager:OpenObject');
        P := GetWorkspace.DM_GetProjectFromPath(Path);
    end;
    if (P = nil) then
    begin
        Say('ERR could not open project ' + Path);
        Exit;
    end;
    P.DM_SetAsCurrentProject;
    CurPrj := Path;
    Log('project ' + Path);
end;

function SameFile(A: String; B: String): Boolean;
begin
    Result := (UpperCase(A) = UpperCase(B));
end;

{ A new document is created in the focused project, renamed and written to Path }
procedure NewDocument(Kind: String; Path: String);
var
    D, P : IDispatch;
    i    : Integer;
    Listed : Boolean;
begin
    GetWorkspace.DM_CreateNewDocument(Kind);
    D := Client.CurrentView.OwnerDocument;
    D.DoSafeChangeFileNameAndSave(Path, Kind);
    Log('renamed ' + Path);
    SaveByPath(Path);
    P := GetWorkspace.DM_GetProjectFromPath(CurPrj);
    if (P <> nil) then
    begin
        { a new PCB lands in Free Documents; a new sheet lands in whatever project has the focus, which is no longer this one
          after the first new sheet: add it to the project unless the project lists it already }
        Listed := False;
        for i := 0 to P.DM_LogicalDocumentCount - 1 do
            if SameFile(P.DM_LogicalDocuments(i).DM_FullPath, Path) then Listed := True;
        if (not Listed) then
        begin
            P.DM_AddSourceDocument(Path);
            Log('added to project ' + Path);
        end;
    end;
end;

function SchOf(Path: String): IDispatch;
begin
    Result := SchServer.GetSchDocumentByPath(Path);
    if (Result = nil) then
    begin
        if (OpenDocOf(Path) = nil) then Client.OpenDocument('SCH', Path)
        else Path := OpenDocOf(Path).FileName;
        Result := SchServer.GetSchDocumentByPath(Path);
    end;
end;

{ The sheet the drawing code (draw.py: SHEET_STYLE, AREA, GRID) assumes: A4 (SheetStyle 0) on a 100 mil snap and visible grid. A new
  sheet keeps Altium's default (Letter, a 5 mm snap grid), so every object placed on the 100 mil grid was reported off grid and frames
  crossed the border. Set when a sheet is drawn (DRAWBEGIN) and when its skeleton is made (TITLEBLOCK). }
procedure SheetSetupStyle(Sch: IDispatch; Style: Integer);
begin
    Sch.UseCustomSheet := False;
    Sch.SheetStyle := Style;
    Sch.SnapGridSize := MilsToCoord(100);
    Sch.VisibleGridSize := MilsToCoord(100);
    Sch.SnapGridOn := True;
    Sch.VisibleGridOn := True;
    Sch.GraphicallyInvalidate;
    Log('sheet style ' + IntToStr(Style) + ', 100 mil grid');
end;

{ A4 (style 0) unless a drawing asks for a bigger sheet (DRAWBEGIN's 4th field: 1 = A3) }
procedure SheetSetup(Sch: IDispatch);
begin
    SheetSetupStyle(Sch, 0);
end;

{ Removes every text frame whose text starts with the advisor tag (one at a time, an iterator does not survive a removal) }
procedure ClearFrames(Path: String);
var
    Sch, It, O, Found : IDispatch;
    n : Integer;
begin
    Sch := SchOf(Path);
    n := 0;
    repeat
        Found := nil;
        It := Sch.SchIterator_Create;
        It.AddFilter_ObjectSet(MkSet(eTextFrame));
        O := It.FirstSchObject;
        while (O <> nil) and (Found = nil) do
        begin
            if (Pos(TAG, O.Text) = 1) then Found := O;
            O := It.NextSchObject;
        end;
        Sch.SchIterator_Destroy(It);
        if (Found <> nil) then
        begin
            Sch.RemoveSchObject(Found);
            n := n + 1;
        end;
    until (Found = nil);
    if (n > 0) then Sch.GraphicallyInvalidate;
    Log('cleared ' + IntToStr(n) + ' frames in ' + Path);
end;

procedure SetParam(Path: String; Name: String; Value: String);
var
    Sch, It, O, Mine : IDispatch;
begin
    Sch := SchOf(Path);
    Mine := nil;
    It := Sch.SchIterator_Create;
    It.AddFilter_ObjectSet(MkSet(eParameter));
    O := It.FirstSchObject;
    while (O <> nil) do
    begin
        if (UpperCase(O.Name) = UpperCase(Name)) then Mine := O;
        O := It.NextSchObject;
    end;
    Sch.SchIterator_Destroy(It);
    if (Mine <> nil) then
        Mine.Text := Value
    else
    begin
        Mine := SchServer.SchObjectFactory(eParameter, eCreate_Default);
        Mine.Name := Name;
        Mine.Text := Value;
        Mine.IsHidden := True;
        Sch.AddSchObject(Mine);
    end;
    Log('param ' + Name);
end;

procedure AddFrame(Path: String; X, Y, W, H: Integer; Txt: String);
var
    Sch, F : IDispatch;
begin
    Sch := SchOf(Path);
    F := SchServer.SchObjectFactory(eTextFrame, eCreate_Default);
    F.Location := Point(MilsToCoord(X), MilsToCoord(Y));
    F.Corner := Point(MilsToCoord(X + W), MilsToCoord(Y + H));
    F.Text := Txt;
    F.ShowBorder := True;
    F.IsSolid := False;                  { a tall frame must not paint over the parts inside it }
    F.WordWrap := True;
    Sch.RegisterSchObjectInContainer(F);
    Log('frame at ' + IntToStr(X) + ',' + IntToStr(Y));
end;

{ True when the sheet holds a component: its size was chosen for what is drawn on it (an A3 sheet stays A3) }
function SheetHasParts(Sch: IDispatch): Boolean;
var
    It, O : IDispatch;
begin
    It := Sch.SchIterator_Create;
    It.AddFilter_ObjectSet(MkSet(eSchComponent));
    O := It.FirstSchObject;
    Result := (O <> nil);
    Sch.SchIterator_Destroy(It);
end;

procedure TitleBlock(Path: String);
var
    Sch : IDispatch;
begin
    Sch := SchOf(Path);
    if (Sch = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    { a skeleton run on a sheet that is already drawn must not reset an A3 sheet to A4: only a sheet with no part gets the standard style }
    if SheetHasParts(Sch) then
        Log('sheet style kept: the sheet has parts')
    else
        SheetSetup(Sch);
    Sch.TitleBlockOn := True;
    Log('title block on');
end;

{ The PCB of a path: the open one, else opened. PCBServer does not exist until a PCB was opened once. }
function BoardOf(Path: String): IDispatch;
var
    D : IDispatch;
begin
    Result := nil;
    if (PCBServer <> nil) then
        Result := PCBServer.GetPCBBoardByPath(Path);
    if (Result = nil) then
    begin
        D := OpenDocOf(Path);
        if (D = nil) then D := Client.OpenDocument('PCB', Path)
        else Path := D.FileName;
        if (D <> nil) then D.Focus;
        if (PCBServer <> nil) then
            Result := PCBServer.GetPCBBoardByPath(Path);
    end;
end;

function FindRule(Board: IDispatch; Name: String): IDispatch;
var
    It, R : IDispatch;
begin
    Result := nil;
    It := Board.BoardIterator_Create;
    It.AddFilter_ObjectSet(MkSet(eRuleObject));
    It.AddFilter_LayerSet(AllLayers);
    It.AddFilter_Method(eProcessAll);
    R := It.FirstPCBObject;
    while (R <> nil) and (Result = nil) do
    begin
        if (R.Name = Name) then Result := R;
        R := It.NextPCBObject;
    end;
    Board.BoardIterator_Destroy(It);
end;

function NewRule(Kind: String): IDispatch;
begin
    Result := nil;
    if (Kind = 'Clearance') then Result := PCBServer.PCBRuleFactory(eRule_Clearance)
    else if (Kind = 'Width') then Result := PCBServer.PCBRuleFactory(eRule_MaxMinWidth)
    else if (Kind = 'RoutingVias') then Result := PCBServer.PCBRuleFactory(eRule_RoutingViaStyle)
    else if (Kind = 'HoleSize') then Result := PCBServer.PCBRuleFactory(eRule_MaxMinHoleSize)
    else if (Kind = 'MinimumAnnularRing') then Result := PCBServer.PCBRuleFactory(eRule_MinimumAnnularRing)
    else if (Kind = 'SolderMaskExpansion') then Result := PCBServer.PCBRuleFactory(eRule_SolderMaskExpansion)
    else if (Kind = 'PasteMaskExpansion') then Result := PCBServer.PCBRuleFactory(eRule_PasteMaskExpansion)
    else if (Kind = 'HoleToHoleClearance') then Result := PCBServer.PCBRuleFactory(eRule_HoleToHoleClearance)
    else if (Kind = 'SilkToSolderMaskClearance') then Result := PCBServer.PCBRuleFactory(eRule_SilkToSolderMaskClearance)
    else if (Kind = 'SilkToSilkClearance') then Result := PCBServer.PCBRuleFactory(eRule_SilkToSilkClearance)
    else if (Kind = 'ComponentClearance') then Result := PCBServer.PCBRuleFactory(eRule_ComponentClearance)
    else if (Kind = 'MinimumSolderMaskSliver') then Result := PCBServer.PCBRuleFactory(eRule_MinimumSolderMaskSliver)
    else if (Kind = 'ViasUnderSMD') then Result := PCBServer.PCBRuleFactory(eRule_ViasUnderSMD)
    else if (Kind = 'BoardOutlineClearance') then Result := PCBServer.PCBRuleFactory(eRule_BoardOutlineClearance);
end;

{ One rule property; lengths arrive as integers in Altium's internal unit (1 mil = 10000) }
procedure SetProp(R: IDispatch; Name: String; Value: Integer);
var
    L : Integer;
begin
    if (Name = 'Gap') then R.Gap := Value
    else if (Name = 'VerticalGap') then R.VerticalGap := Value
    else if (Name = 'MinSolderMaskSliver') then R.MinSolderMaskSliver := Value
    else if (Name = 'SilkToMaskGap') then R.SilkToMaskGap := Value
    else if (Name = 'SilkToSilkClearance') then R.SilkToSilkClearance := Value
    else if (Name = 'Expansion') then R.Expansion := Value
    else if (Name = 'MinLimit') then R.MinLimit := Value
    else if (Name = 'MaxLimit') then R.MaxLimit := Value
    else if (Name = 'MinimumRing') then R.Minimum := Value
    else if (Name = 'MinHoleWidth') then R.MinHoleWidth := Value
    else if (Name = 'MaxHoleWidth') then R.MaxHoleWidth := Value
    else if (Name = 'PreferedHoleWidth') then R.PreferedHoleWidth := Value
    else if (Name = 'MinWidth') then R.MinWidth := Value
    else if (Name = 'MaxWidth') then R.MaxWidth := Value
    else if (Name = 'PreferedWidth') then R.PreferedWidth := Value
    else if (Name = 'Allowed') then R.Allowed := (Value <> 0)
    { R06, differential pair rule: only ever set on the board's own rule (FindRule). Names confirmed on Altium 26.8 (11/12/2026):
      widths per layer MinWidth[L] / MaxWidth[L] / PreferedWidth[L] (L 1..32), the gap is MinLimit / MaxLimit / MostFrequentGap
      (the file keys MINLIMIT, MAXLIMIT, MOSTFREQGAP); MinGap / MaxGap / PreferedGap do not exist and stop the script. }
    else if (Name = 'DPMinWidth') then begin for L := 1 to 32 do R.MinWidth[L] := Value; end
    else if (Name = 'DPMaxWidth') then begin for L := 1 to 32 do R.MaxWidth[L] := Value; end
    else if (Name = 'DPPrefWidth') then begin for L := 1 to 32 do R.PreferedWidth[L] := Value; end
    else if (Name = 'DPMinGap') then R.MinLimit := Value
    else if (Name = 'DPMaxGap') then R.MaxLimit := Value
    else if (Name = 'DPPrefGap') then R.MostFrequentGap := Value
    else if (Name = 'LayerMinWidth') then begin for L := 1 to 32 do R.MinWidth[L] := Value; end
    else if (Name = 'LayerMaxWidth') then begin for L := 1 to 32 do R.MaxWidth[L] := Value; end
    else if (Name = 'LayerFavoredWidth') then begin for L := 1 to 32 do R.FavoredWidth[L] := Value; end
    else Say('ERR unknown rule property ' + Name);
end;

{ A whole number, optionally negative: checked before StrToInt, whose failure inside PreProcess/PostProcess would leave
  the editor in a command (every later save then asks about a copy) }
function IsInt(S: String): Boolean;
var
    i : Integer;
begin
    Result := (S <> '') and (S <> '-');
    for i := 1 to Length(S) do
        if not (((S[i] >= '0') and (S[i] <= '9')) or ((i = 1) and (S[i] = '-'))) then Result := False;
end;

{ RULE pcb kind name scope1 scope2 priority prop=value ...  updates the rule of that name, else adds one (the priority field is unused: Altium refuses it).
  The editor's own model is told (PreProcess, BoardRegisteration / BeginModify+EndModify messages, PostProcess), as altium-mcp does:
  a rule only added to the board object can be missing from what a later save from Altium writes. No Exit between PreProcess and PostProcess. }
procedure ApplyRule(Line: String);
var
    B, R : IDispatch;
    Old  : Boolean;
    i, p : Integer;
    Item : String;
begin
    B := BoardOf(Field(Line, 1));
    if (B = nil) then
    begin
        Say('ERR could not open the PCB ' + Field(Line, 1));
        Exit;
    end;
    R := FindRule(B, Field(Line, 3));
    Old := (R <> nil);
    if not Old then R := NewRule(Field(Line, 2));
    if (R = nil) then
    begin
        Say('ERR rule kind not supported ' + Field(Line, 2));
        Exit;
    end;
    i := 7;
    while (Field(Line, i) <> '') do
    begin
        Item := Field(Line, i);
        if not IsInt(Copy(Item, Pos('=', Item) + 1, Length(Item))) then
        begin
            Say('ERR rule value is not a whole number ' + Item);
            Exit;
        end;
        i := i + 1;
    end;
    PCBServer.PreProcess;
    try
        if Old then
        begin
            PCBServer.SendMessageToRobots(R.I_ObjectAddress, c_Broadcast, PCBM_BeginModify, c_NoEventData);
            R.BeginModify;
        end;
        R.Name := Field(Line, 3);
        R.Scope1Expression := Field(Line, 4);
        R.Scope2Expression := Field(Line, 5);
        i := 7;
        while (Field(Line, i) <> '') do
        begin
            Item := Field(Line, i);
            p := Pos('=', Item);
            SetProp(R, Copy(Item, 1, p - 1), StrToInt(Copy(Item, p + 1, Length(Item))));
            i := i + 1;
        end;
        if Old then
        begin
            R.EndModify;
            PCBServer.SendMessageToRobots(R.I_ObjectAddress, c_Broadcast, PCBM_EndModify, c_NoEventData);
        end
        else
        begin
            B.AddPCBObject(R);
            PCBServer.SendMessageToRobots(B.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, R.I_ObjectAddress);
        end;
    finally
        PCBServer.PostProcess;
    end;
    Log('rule ' + Field(Line, 3));
end;

{ MASKSYNC pcb  Altium caches the solder and paste mask expansion of every pad and via whose mask follows the rules, and a rule
  changed by a script does not refresh that cache: the DRC and the Gerbers then use the old expansion (seen live 11/12/2026).
  Setting the mode to "rule" again inside a modify makes Altium look the rule up again. Manual (per-pad) settings are left alone.
  Log "MASKSYNC n" (objects refreshed), "MASKSYNC none" when the board is not open. No Exit between PreProcess and PostProcess. }
procedure MaskSync(Path: String);
var
    B, It, P : IDispatch;
    N : Integer;
    Hit : Boolean;
begin
    B := nil;
    if (PCBServer <> nil) then B := PCBServer.GetPCBBoardByPath(Path);
    if (B = nil) then
    begin
        Log('MASKSYNC none');
        Exit;
    end;
    N := 0;
    It := B.BoardIterator_Create;
    It.AddFilter_ObjectSet(MkSet(ePadObject, eViaObject));
    It.AddFilter_LayerSet(AllLayers);
    It.AddFilter_Method(eProcessAll);
    PCBServer.PreProcess;
    try
        P := It.FirstPCBObject;
        while (P <> nil) do
        begin
            Hit := (P.SolderMaskExpansionMode = 1);                        { 1 = eMaskExpansionMode_Rule }
            if (P.ObjectId = ePadObject) then Hit := Hit or (P.PasteMaskExpansionMode = 1);
            if Hit then
            begin
                PCBServer.SendMessageToRobots(P.I_ObjectAddress, c_Broadcast, PCBM_BeginModify, c_NoEventData);
                P.BeginModify;
                if (P.SolderMaskExpansionMode = 1) then P.SolderMaskExpansionMode := 1;
                if (P.ObjectId = ePadObject) then
                    if (P.PasteMaskExpansionMode = 1) then P.PasteMaskExpansionMode := 1;
                P.EndModify;
                PCBServer.SendMessageToRobots(P.I_ObjectAddress, c_Broadcast, PCBM_EndModify, c_NoEventData);
                N := N + 1;
            end;
            P := It.NextPCBObject;
        end;
    finally
        PCBServer.PostProcess;
    end;
    B.BoardIterator_Destroy(It);
    Log('MASKSYNC ' + IntToStr(N));
end;

{ RULESIN pcb  the names of the rules on the board Altium holds in memory (not the file): log lines "RULEIN name", then
  "RULESIN n" (the end marker). "RULESIN none" when that board is not open. }
procedure RulesIn(Path: String);
var
    B, It, R : IDispatch;
    N : Integer;
begin
    B := nil;
    if (PCBServer <> nil) then B := PCBServer.GetPCBBoardByPath(Path);
    if (B = nil) then
    begin
        Log('RULESIN none');
        Exit;
    end;
    N := 0;
    It := B.BoardIterator_Create;
    It.AddFilter_ObjectSet(MkSet(eRuleObject));
    It.AddFilter_LayerSet(AllLayers);
    It.AddFilter_Method(eProcessAll);
    R := It.FirstPCBObject;
    while (R <> nil) do
    begin
        Log('RULEIN ' + R.Name);
        N := N + 1;
        R := It.NextPCBObject;
    end;
    B.BoardIterator_Destroy(It);
    Log('RULESIN ' + IntToStr(N));
end;

{ An existing document (an OutJob) becomes part of the project }
procedure AddDocument(Prj: String; Path: String);
var
    P : IDispatch;
    i : Integer;
    Listed : Boolean;
begin
    P := GetWorkspace.DM_GetProjectFromPath(Prj);
    if (P = nil) then
    begin
        Say('ERR project not open ' + Prj);
        Exit;
    end;
    { a document the project lists already is not added again: that would write a second DocumentN entry }
    Listed := False;
    for i := 0 to P.DM_LogicalDocumentCount - 1 do
        if SameFile(P.DM_LogicalDocuments(i).DM_FullPath, Path) then Listed := True;
    if (not Listed) then
    begin
        P.DM_AddSourceDocument(Path);
        Log('added to project ' + Path);
    end;
end;

{ ======================================================================== project library (stage L2) }

{ pipe separated field accessor, 0-based; '' past the end (a spec file line) }
function PField(S: String; Index: Integer): String;
var
    i, start, idx : Integer;
begin
    Result := '';
    idx := 0;
    start := 1;
    for i := 1 to Length(S) do
    begin
        if (S[i] = '|') then
        begin
            if (idx = Index) then
            begin
                Result := Copy(S, start, i - start);
                Exit;
            end;
            idx := idx + 1;
            start := i + 1;
        end;
    end;
    if (idx = Index) then
        Result := Copy(S, start, Length(S) - start + 1);
end;

{ locale safe StrToFloat: the spec files always use '.' }
function SFloat(S: String): Double;
begin
    S := Trim(S);
    if (S = '') then
    begin
        Result := 0;
        Exit;
    end;
    S := StringReplace(S, '.', DecimalSeparator, REPLACEALL);
    Result := StrToFloat(S);
end;

{ Opens (or finds) a library document, brings it to the front and checks that the FOCUSED document is the one
  asked for: the batch code writes into whatever is focused, and a wrong focus puts parts into another library. }
function FocusLib(Path: String; Kind: String): Boolean;
var
    D, V : IDispatch;
    N : Integer;
begin
    Result := False;
    D := OpenDocOf(Path);
    if (D = nil) then D := Client.OpenDocument(Kind, Path);
    if (D = nil) then
    begin
        Say('ERR cannot open ' + Path);
        Exit;
    end;
    { the focus can lag behind ShowDocument (a SchLib saved a moment ago still in front): ask again }
    for N := 1 to 5 do
    begin
        Client.ShowDocument(D);
        Sleep(500);
        V := Client.CurrentView;
        if (V <> nil) then
            if SameFile(V.OwnerDocument.FileName, Path) then Break;
    end;
    if (V = nil) then
    begin
        Say('ERR no focused document after opening ' + Path);
        Exit;
    end;
    if (not SameFile(V.OwnerDocument.FileName, Path)) then
    begin
        Say('ERR the focused document is ' + V.OwnerDocument.FileName + ', not ' + Path);
        Exit;
    end;
    Log('focus ' + Path);
    Result := True;
end;

{ OUTJOB path medium basepath: generate the files of one Folder Structure container of the OutJob }
procedure RunOutJob(Path: String; Medium: String; Base: String; Kind: String);
var
    P, D : IDispatch;
begin
    { an OutJob Altium holds under Free Documents (the project file lists it, the open project does not) has no
      data source: GenerateReport writes nothing. It joins the open project first. }
    P := GetWorkspace.DM_GetProjectFromPath(CurPrj);
    if (P = nil) then
    begin
        Say('ERR project not open ' + CurPrj);
        Exit;
    end;
    D := GetWorkspace.DM_GetDocumentFromPath(Path);
    if (D <> nil) then
        if (not SameFile(D.DM_Project.DM_ProjectFullPath, CurPrj)) then D := nil;
    if (D = nil) then
    begin
        P.DM_AddSourceDocument(Path);
        Log('added to project ' + Path);
    end;
    { GenerateReport runs the FOCUSED OutJob: an already open one left behind the PcbDoc wrote nothing }
    if (not FocusLib(Path, 'OUTPUTJOB')) then Exit;
    D := GetWorkspace.DM_GetDocumentFromPath(Path);
    if (D = nil) then
    begin
        Say('ERR the OutJob is not in the open project ' + CurPrj);
        Exit;
    end;
    if (not SameFile(D.DM_Project.DM_ProjectFullPath, CurPrj)) then
    begin
        Say('ERR the OutJob is open under ' + D.DM_Project.DM_ProjectFullPath + ', not ' + CurPrj);
        Exit;
    end;
    ResetParameters;
    if (Kind = 'Publish') then
    begin
        { a PDF container is published, not generated: GenerateReport on it prints nothing ("Documents Printed: 0") }
        AddStringParameter('Action', 'PublishToPDF');
        AddStringParameter('OutputMedium', Medium);
        AddStringParameter('ObjectKind', 'OutputBatch');
        AddStringParameter('DisableDialog', 'True');
        RunProcess('WorkspaceManager:Print');
        Log('outjob published ' + Medium);
        Exit;
    end;
    AddStringParameter('Action', 'Run');
    AddStringParameter('OutputMedium', Medium);
    AddStringParameter('ObjectKind', 'OutputBatch');
    AddStringParameter('OutputBasePath', Base);
    RunProcess('WorkspaceManager:GenerateReport');
    Log('outjob ran ' + Medium);
end;

{ UNMARK path: a document the advisor's own step left marked modified without changing the design (plotting the outputs) is
  marked saved again. Sent only for a document that was saved before that step. Changes nothing on the disk. }
procedure Unmark(Path: String);
var
    D : IDispatch;
begin
    D := OpenDocOf(Path);
    if (D = nil) then Exit;
    if (IntToStr(D.Modified) <> '0') then
    begin
        D.SetModified(False);
        Log('cleared the modified mark the outputs left on ' + Path);
    end;
end;

procedure SaveLib(Path: String; Kind: String);
var
    D : IDispatch;
begin
    D := OpenDocOf(Path);
    if (D = nil) then
    begin
        Say('ERR not open in Altium: ' + Path);
        Exit;
    end;
    D.SetModified(True);
    D.DoFileSave(Kind);
    if (IntToStr(D.Modified) <> '0') then D.SetModified(False);        { saved is saved: see SaveByPath }
    Log('saved ' + Path);
end;

{ closes a document without saving, every instance of it }
procedure CloseDocByPath(Path: String);
var
    D : IDispatch;
    n : Integer;
begin
    n := 0;
    D := OpenDocOf(Path);
    while (D <> nil) and (n < 5) do
    begin
        D.SetModified(False);
        Client.CloseDocument(D);
        n := n + 1;
        D := OpenDocOf(Path);
    end;
    if (n > 0) then Log('closed ' + Path);
end;

{ REOPEN path kind: Reload from disk. Closes the document without saving (what Altium holds unsaved is dropped), then opens the SAME file again
  and brings it to the front: the document stays open in Altium, as the file on disk has it. kind is PCB or SCH. }
procedure ReopenDoc(Path: String; Kind: String);
var
    D : IDispatch;
begin
    CloseDocByPath(Path);
    if (OpenDocOf(Path) <> nil) then          { Altium kept it open: opening it again would hand back the same, half-changed document }
    begin
        Say('ERR could not close ' + Path);
        Exit;
    end;
    if (not FileExists(Path)) then            { a document the step never created: nothing on disk to reopen, and nothing left open }
    begin
        Log('nothing to reopen ' + Path);
        Exit;
    end;
    D := Client.OpenDocument(Kind, Path);
    if (D = nil) then
    begin
        Say('ERR cannot reopen ' + Path);
        Exit;
    end;
    D.Focus;
    Log('reopened ' + Path);
end;

{ Saves a schematic and reloads its open tab in Altium so a changed SheetStyle (A4 -> A3) and removed frames redraw cleanly. }
procedure SaveAndRefreshSch(Path: String);
var
    Sch, D : IDispatch;
begin
    Sch := SchServer.GetSchDocumentByPath(Path);
    if (Sch <> nil) then Sch.GraphicallyInvalidate;
    SaveByPath(Path);
    if Failed then Exit;
    CloseDocByPath(Path);
    D := Client.OpenDocument('SCH', Path);
    if (D <> nil) then D.Focus;
    Log('reopened ' + Path);
end;

{ LIBCLOSE libpkg schlib pcblib intlib: nothing of the old library stays open or installed, so the files can be replaced }
procedure LibClose(LibPkg: String; SchLib: String; PcbLib: String; IntLib: String);
var
    Prj : IDispatch;
    i   : Integer;
    Paths : TStringList;
begin
    Prj := GetWorkspace.DM_GetProjectFromPath(LibPkg);
    if (Prj <> nil) then
    begin
        Paths := TStringList.Create;
        for i := 0 to Prj.DM_LogicalDocumentCount - 1 do
            Paths.Add(Prj.DM_LogicalDocuments(i).DM_FullPath);
        for i := 0 to Paths.Count - 1 do
            CloseDocByPath(Paths[i]);
        Paths.Free;
        Prj.DM_SetAsCurrentProject;
        ResetParameters;
        AddStringParameter('ObjectKind', 'FocusedProject');
        RunProcess('WorkspaceManager:CloseObject');
        Log('closed the library package');
    end;
    CloseDocByPath(SchLib);
    CloseDocByPath(PcbLib);
    if (FileExists(IntLib)) then
    begin
        IntegratedLibraryManager.UninstallLibrary(IntLib);
        Log('uninstalled ' + IntLib);
    end;
end;

{ LIBRELEASE prj intlib: the IntLib is a library of the open Altium project (a document of it), and Altium holds such a library
  open: compiling the package then fails with "Could not create integrated library". Closes the IntLib and takes it out of the
  open project (the file stays on disk); the caller adds it back with ADDDOC + SAVEPRJ once the new IntLib is compiled. }
procedure LibRelease(Prj: String; IntLib: String);
var
    P : IDispatch;
    i : Integer;
    Listed : Boolean;
begin
    P := GetWorkspace.DM_GetProjectFromPath(Prj);
    if (P = nil) then
    begin
        Log('project not open, nothing to release ' + Prj);
        Exit;
    end;
    Listed := False;
    for i := 0 to P.DM_LogicalDocumentCount - 1 do
        if SameFile(P.DM_LogicalDocuments(i).DM_FullPath, IntLib) then Listed := True;
    CloseDocByPath(IntLib);
    if Listed then
    begin
        P.DM_RemoveSourceDocument(IntLib);
        Log('released from project ' + IntLib);
    end;
end;

{ A layer by its name. String2Layer gave 0 (no layer) for 'Multi-Layer', which left through-hole pads on no layer, and it does not
  take 'Keep-Out Layer' either: the keep-out regions came out as Top copper (W25). The constants are used for those two. }
function LayerOf(Name: String): Integer;
begin
    if (UpperCase(Name) = 'MULTI-LAYER') or (UpperCase(Name) = 'MULTI LAYER') then
        Result := eMultiLayer
    else if (UpperCase(Name) = 'KEEP-OUT LAYER') or (UpperCase(Name) = 'KEEPOUT LAYER') or (UpperCase(Name) = 'KEEP OUT LAYER') then
        Result := eKeepOutLayer
    else
        Result := String2Layer(Name);
end;

{ ---------------------------------------------------------------- footprints }

{ FPBATCH pcblib spec: ported from altium-mcp CreateFootprintsBatch. Spec lines (mils, relative to the library origin):
    FPLIB|path (ignored here: the path is the command's field)  FOOTPRINT|name|description
    PAD|name|x|y|rot|layer|plated|hole|hole_type|hole_w|hole_rot|xsize|ysize|shape[|corner_pct[|mode|...]]
    TRACK|x1|y1|x2|y2|width|layer   ARC|cx|cy|r|start|end|width|layer   FILL|x1|y1|x2|y2|rot|layer
    REGION|layer|kind|x1|y1|x2|y2|...   TEXT|x|y|size|width|rot|layer|mirror|ttf|text
    PASTE|expansion_mil (a manual paste mask expansion, negative = smaller opening, of the PAD line right before it;
    read together with that PAD line) }
procedure LibFootprintsBatch(LibPath: String; SpecPath: String);
var
    PcbLib  : IPCB_Library;
    LibComp : IPCB_LibComponent;
    Lines   : TStringList;
    Pad     : IPCB_Pad;
    Track   : IPCB_Track;
    Arc     : IPCB_Arc;
    Fill    : IPCB_Fill;
    Text    : IPCB_Text;
    Region  : IPCB_Region;
    Contour : IPCB_Contour;
    PadCache : TPadCache;
    Line, Kind, FieldValue : String;
    Created, Errors, i, V : Integer;
begin
    if (not FileExists(SpecPath)) then
    begin
        Say('ERR spec file not found ' + SpecPath);
        Exit;
    end;
    if (not FocusLib(LibPath, 'PcbLib')) then Exit;
    PcbLib := PCBServer.GetCurrentPCBLibrary;
    if (PcbLib = nil) then
    begin
        Say('ERR no PCB library is active');
        Exit;
    end;
    Lines := TStringList.Create;
    Lines.LoadFromFile(SpecPath);
    LibComp := nil;
    Created := 0;
    Errors := 0;
    for i := 0 to Lines.Count - 1 do
    begin
        Line := Lines[i];
        Kind := UpperCase(Trim(PField(Line, 0)));
        try
            if (Kind = 'FOOTPRINT') then
            begin
                LibComp := PCBServer.CreatePCBLibComp;
                LibComp.Name := Trim(PField(Line, 1));
                LibComp.Description := PField(Line, 2);
                PcbLib.RegisterComponent(LibComp);
                Created := Created + 1;
                Log('footprint ' + LibComp.Name);
            end
            else if (LibComp <> nil) and (Kind = 'PAD') then
            begin
                Pad := PCBServer.PCBObjectFactory(ePadObject, eNoDimension, eCreate_Default);
                Pad.Name := PField(Line, 1);
                FieldValue := Trim(PField(Line, 15));
                if (FieldValue <> '') then
                    Pad.Mode := StrToInt(FieldValue)
                else
                    Pad.Mode := ePadMode_Simple;
                Pad.x := MilsToCoord(SFloat(PField(Line, 2)));
                Pad.y := MilsToCoord(SFloat(PField(Line, 3)));
                Pad.Layer := LayerOf(Trim(PField(Line, 5)));
                Pad.Plated := (Trim(PField(Line, 6)) = '1');
                Pad.HoleSize := MilsToCoord(SFloat(PField(Line, 7)));
                Pad.HoleType := StrToInt(Trim(PField(Line, 8)));
                Pad.HoleWidth := MilsToCoord(SFloat(PField(Line, 9)));
                Pad.HoleRotation := SFloat(PField(Line, 10));
                Pad.TopXSize := MilsToCoord(SFloat(PField(Line, 11)));
                Pad.TopYSize := MilsToCoord(SFloat(PField(Line, 12)));
                Pad.TopShape := StrToInt(Trim(PField(Line, 13)));
                FieldValue := Trim(PField(Line, 14));
                if (FieldValue <> '') then
                    Pad.StackCRPctOnLayer[eTopLayer] := StrToInt(FieldValue);
                if (Pad.Mode <> ePadMode_Simple) then
                begin
                    Pad.MidXSize := MilsToCoord(SFloat(PField(Line, 16)));
                    Pad.MidYSize := MilsToCoord(SFloat(PField(Line, 17)));
                    Pad.MidShape := StrToInt(Trim(PField(Line, 18)));
                    Pad.BotXSize := MilsToCoord(SFloat(PField(Line, 19)));
                    Pad.BotYSize := MilsToCoord(SFloat(PField(Line, 20)));
                    Pad.BotShape := StrToInt(Trim(PField(Line, 21)));
                end;
                Pad.Rotation := SFloat(PField(Line, 4));
                { DelphiScript evaluates both sides of "and": the index test is its own if }
                if (i < Lines.Count - 1) then
                    if (UpperCase(Trim(PField(Lines[i + 1], 0))) = 'PASTE') then
                    try
                        PadCache := Pad.GetState_Cache;
                        PadCache.PasteMaskExpansionValid := eCacheManual;
                        PadCache.PasteMaskExpansion := MilsToCoord(SFloat(PField(Lines[i + 1], 1)));
                        Pad.SetState_Cache := PadCache;
                    except
                        Errors := Errors + 1;
                        Log('paste opening refused on line ' + IntToStr(i + 2));
                    end;
                LibComp.AddPCBObject(Pad);
                PCBServer.SendMessageToRobots(Pad.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, c_NoEventData);
            end
            else if (LibComp <> nil) and (Kind = 'TRACK') then
            begin
                Track := PCBServer.PCBObjectFactory(eTrackObject, eNoDimension, eCreate_Default);
                Track.x1 := MilsToCoord(SFloat(PField(Line, 1)));
                Track.y1 := MilsToCoord(SFloat(PField(Line, 2)));
                Track.x2 := MilsToCoord(SFloat(PField(Line, 3)));
                Track.y2 := MilsToCoord(SFloat(PField(Line, 4)));
                Track.Width := MilsToCoord(SFloat(PField(Line, 5)));
                Track.Layer := LayerOf(Trim(PField(Line, 6)));
                LibComp.AddPCBObject(Track);
                PCBServer.SendMessageToRobots(Track.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, c_NoEventData);
            end
            else if (LibComp <> nil) and (Kind = 'ARC') then
            begin
                Arc := PCBServer.PCBObjectFactory(eArcObject, eNoDimension, eCreate_Default);
                Arc.XCenter := MilsToCoord(SFloat(PField(Line, 1)));
                Arc.YCenter := MilsToCoord(SFloat(PField(Line, 2)));
                Arc.Radius := MilsToCoord(SFloat(PField(Line, 3)));
                Arc.StartAngle := SFloat(PField(Line, 4));
                Arc.EndAngle := SFloat(PField(Line, 5));
                Arc.LineWidth := MilsToCoord(SFloat(PField(Line, 6)));
                Arc.Layer := LayerOf(Trim(PField(Line, 7)));
                if (Arc.Layer = eKeepOutLayer) then Arc.IsKeepout := True;
                LibComp.AddPCBObject(Arc);
                PCBServer.SendMessageToRobots(Arc.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, c_NoEventData);
            end
            else if (LibComp <> nil) and (Kind = 'FILL') then
            begin
                Fill := PCBServer.PCBObjectFactory(eFillObject, eNoDimension, eCreate_Default);
                Fill.x1Location := MilsToCoord(SFloat(PField(Line, 1)));
                Fill.y1Location := MilsToCoord(SFloat(PField(Line, 2)));
                Fill.x2Location := MilsToCoord(SFloat(PField(Line, 3)));
                Fill.y2Location := MilsToCoord(SFloat(PField(Line, 4)));
                Fill.Rotation := SFloat(PField(Line, 5));
                Fill.Layer := LayerOf(Trim(PField(Line, 6)));
                LibComp.AddPCBObject(Fill);
                PCBServer.SendMessageToRobots(Fill.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, c_NoEventData);
            end
            else if (LibComp <> nil) and (Kind = 'REGION') then
            begin
                Region := PCBServer.PCBObjectFactory(eRegionObject, eNoDimension, eCreate_Default);
                Contour := PCBServer.PCBContourFactory;
                V := 3;
                while (Trim(PField(Line, V)) <> '') do
                begin
                    Contour.AddPoint(MilsToCoord(SFloat(PField(Line, V))), MilsToCoord(SFloat(PField(Line, V + 1))));
                    V := V + 2;
                end;
                Region.SetOutlineContour(Contour);
                Region.Layer := LayerOf(Trim(PField(Line, 1)));
                Region.Kind := StrToInt(Trim(PField(Line, 2)));
                if (Region.Layer = eKeepOutLayer) then Region.IsKeepout := True;
                LibComp.AddPCBObject(Region);
                PCBServer.SendMessageToRobots(Region.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, c_NoEventData);
            end
            else if (LibComp <> nil) and (Kind = 'TEXT') then
            begin
                Text := PCBServer.PCBObjectFactory(eTextObject, eNoDimension, eCreate_Default);
                Text.XLocation := MilsToCoord(SFloat(PField(Line, 1)));
                Text.YLocation := MilsToCoord(SFloat(PField(Line, 2)));
                Text.Size := MilsToCoord(SFloat(PField(Line, 3)));
                Text.Width := MilsToCoord(SFloat(PField(Line, 4)));
                Text.Layer := LayerOf(Trim(PField(Line, 6)));
                Text.MirrorFlag := (Trim(PField(Line, 7)) = '1');
                Text.UseTTFonts := (Trim(PField(Line, 8)) = '1');
                Text.Text := PField(Line, 9);
                Text.Rotation := SFloat(PField(Line, 5));
                LibComp.AddPCBObject(Text);
                PCBServer.SendMessageToRobots(Text.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, c_NoEventData);
            end;
        except
            Errors := Errors + 1;
            Log('primitive error on line ' + IntToStr(i + 1) + ': ' + Copy(Line, 1, 60));
        end;
    end;
    Lines.Free;
    Log('footprints created ' + IntToStr(Created) + ', primitive errors ' + IntToStr(Errors));
    if (Errors > 0) then Say('ERR ' + IntToStr(Errors) + ' footprint primitives were refused (see the log)');
end;

procedure LibFootprintRemove(LibPath: String; Name: String);
var
    PcbLib : IPCB_Library;
    Comp   : IPCB_LibComponent;
begin
    if (not FocusLib(LibPath, 'PcbLib')) then Exit;
    PcbLib := PCBServer.GetCurrentPCBLibrary;
    Comp := PcbLib.GetComponentByName(Name);
    if (Comp = nil) then
    begin
        Log('footprint ' + Name + ' not present');
        Exit;
    end;
    PcbLib.RemoveComponent(Comp);
    Log('removed footprint ' + Name + ', left ' + IntToStr(PcbLib.ComponentCount));
end;

{ ATTACH3D spec: LIB|pcblib then FP|footprint|step|rx|ry|rz|dx_mil|dy_mil|seat (ported from LibTool.pas).
  seat=1 puts an SMD model's bottom on the board; seat=0 keeps a through-hole model's own Z. }
procedure LibAttach3D(SpecPath: String);
var
    Lines  : TStringList;
    i      : Integer;
    Line, Path : String;
    PcbLib : IPCB_Library;
    Comp   : IPCB_LibComponent;
    Body   : IPCB_ComponentBody;
    Model  : IPCB_Model;
    It     : IPCB_GroupIterator;
    Prim   : IPCB_Primitive;
    R      : TCoordRect;
    X0, Y0, Added : Integer;
    Has3D  : Boolean;
begin
    Lines := TStringList.Create;
    Lines.LoadFromFile(SpecPath);
    Path := '';
    PcbLib := nil;
    Added := 0;
    X0 := 0;
    Y0 := 0;
    for i := 0 to Lines.Count - 1 do
    begin
        Line := Lines[i];
        if (PField(Line, 0) = 'LIB') then
        begin
            if (Path <> '') then SaveLib(Path, 'PcbLib');
            Path := PField(Line, 1);
            if (not FocusLib(Path, 'PcbLib')) then Exit;
            PcbLib := PCBServer.GetCurrentPCBLibrary;
            X0 := PcbLib.Board.XOrigin;
            Y0 := PcbLib.Board.YOrigin;
            Log('3D into ' + Path);
        end
        else if (PField(Line, 0) = 'FP') and (PcbLib <> nil) then
        begin
            Comp := PcbLib.GetComponentByName(PField(Line, 1));
            if (Comp = nil) then
            begin
                Say('ERR footprint not found for 3D: ' + PField(Line, 1));
                Exit;
            end;
            { only the current footprint's primitives are live on the board }
            PcbLib.SetBoardToComponentByName(PField(Line, 1));
            Has3D := False;
            It := Comp.GroupIterator_Create;
            It.AddFilter_ObjectSet(MkSet(eComponentBodyObject));
            Prim := It.FirstPCBObject;
            if (Prim <> nil) then Has3D := True;
            Comp.GroupIterator_Destroy(It);
            if Has3D then
            begin
                Log('FP ' + PField(Line, 1) + ' already has a 3D body, skipped');
                Continue;
            end;
            Log('FP ' + PField(Line, 1));
            Body := PCBServer.PCBObjectFactory(eComponentBodyObject, eNoDimension, eCreate_Default);
            Model := Body.ModelFactory_FromFilename(PField(Line, 2), False);
            Model.SetState(SFloat(PField(Line, 3)), SFloat(PField(Line, 4)), SFloat(PField(Line, 5)), 0);
            Body.Model := Model;
            Body.SetState_FromModel;
            Log('  raw standoff=' + FloatToStr(CoordToMils(Body.StandoffHeight)));
            if (PField(Line, 8) = '1') and (Abs(CoordToMils(Body.StandoffHeight)) > 0.5) then
            begin
                Model.SetState(SFloat(PField(Line, 3)), SFloat(PField(Line, 4)), SFloat(PField(Line, 5)), -Body.StandoffHeight);
                Body.Model := Model;
                Body.SetState_FromModel;
            end;
            { a new body sits at absolute 0,0; the footprint origin is the board origin }
            Body.MoveByXY(X0 + MilsToCoord(SFloat(PField(Line, 6))), Y0 + MilsToCoord(SFloat(PField(Line, 7))));
            PCBServer.PreProcess;
            try
                PcbLib.Board.AddPCBObject(Body);
                PCBServer.SendMessageToRobots(PcbLib.Board.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, Body.I_ObjectAddress);
            finally
                PCBServer.PostProcess;
            end;
            PcbLib.Board.ViewManager_FullUpdate;
            R := Body.BoundingRectangle;
            Log('  body x[' + FloatToStr(CoordToMils(R.Left - X0)) + '..' + FloatToStr(CoordToMils(R.Right - X0)) +
                '] y[' + FloatToStr(CoordToMils(R.Bottom - Y0)) + '..' + FloatToStr(CoordToMils(R.Top - Y0)) +
                '] h=' + FloatToStr(CoordToMils(Body.OverallHeight)) + ' standoff=' + FloatToStr(CoordToMils(Body.StandoffHeight)));
            Added := Added + 1;
        end;
    end;
    if (Path <> '') then SaveLib(Path, 'PcbLib');
    Lines.Free;
    Log('3D bodies attached ' + IntToStr(Added));
end;

{ FPINFO pcblib name: logs what the footprint holds in Altium's memory (debug aid) }
procedure LibFootprintInfo(LibPath: String; Name: String);
var
    PcbLib : IPCB_Library;
    Comp   : IPCB_LibComponent;
    It     : IPCB_GroupIterator;
    Prim   : IPCB_Primitive;
    nPad, nOther : Integer;
begin
    if (not FocusLib(LibPath, 'PcbLib')) then Exit;
    PcbLib := PCBServer.GetCurrentPCBLibrary;
    Comp := PcbLib.GetComponentByName(Name);
    if (Comp = nil) then
    begin
        Say('ERR no footprint ' + Name);
        Exit;
    end;
    PcbLib.SetBoardToComponentByName(Name);
    nPad := 0;
    nOther := 0;
    It := Comp.GroupIterator_Create;
    Prim := It.FirstPCBObject;
    while (Prim <> nil) do
    begin
        if (Prim.ObjectId = ePadObject) then
        begin
            nPad := nPad + 1;
            Log('pad [' + Prim.Name + '] layer ' + IntToStr(Prim.Layer));
        end
        else
            nOther := nOther + 1;
        Prim := It.NextPCBObject;
    end;
    Comp.GroupIterator_Destroy(It);
    Log('footprint ' + Name + ': pads ' + IntToStr(nPad) + ', other ' + IntToStr(nOther));
end;

{ ---------------------------------------------------------------- symbols }

function PinElec(ElecType: String): TPinElectrical;
begin
    if (ElecType = 'eElectricHiZ') then Result := eElectricHiZ
    else if (ElecType = 'eElectricInput') then Result := eElectricInput
    else if (ElecType = 'eElectricIO') then Result := eElectricIO
    else if (ElecType = 'eElectricOpenCollector') then Result := eElectricOpenCollector
    else if (ElecType = 'eElectricOpenEmitter') then Result := eElectricOpenEmitter
    else if (ElecType = 'eElectricOutput') then Result := eElectricOutput
    else if (ElecType = 'eElectricPower') then Result := eElectricPower
    else Result := eElectricPassive;
end;

function PinOrient(Orient: String): TRotationBy90;
begin
    if (Orient = 'eRotate90') then Result := eRotate90
    else if (Orient = 'eRotate180') then Result := eRotate180
    else if (Orient = 'eRotate270') then Result := eRotate270
    else Result := eRotate0;
end;

{ One symbol into the focused SchLib (ported from altium-mcp CreateSchematicSymbol / BatchCreateOne).
  Pins: number|name|electrical|orientation|x|y|owner_part|length.  Graphics: kind|part|width|... as in the spec. }
function LibMakeSymbol(SymName: String; SymDesc: String; Pins: TStringList; Gfx: TStringList): Boolean;
var
    CurrentLib : ISch_Lib;
    Comp       : ISch_Component;
    SchPin     : ISch_Pin;
    R          : ISch_Rectangle;
    SchLine    : ISch_Line;
    Poly       : ISch_Polyline;
    Pg         : ISch_Polygon;
    SchArc     : ISch_Arc;
    I, V, VCount, GPart, GWidth, MinX, MaxY, PX, PY : Integer;
    Entry, GType, FieldValue : String;
begin
    Result := False;
    CurrentLib := SchServer.GetCurrentSchDocument;
    if (CurrentLib = nil) then Exit;
    if (CurrentLib.ObjectID <> eSchLib) then Exit;
    Comp := SchServer.SchObjectFactory(eSchComponent, eCreate_Default);
    if (Comp = nil) then Exit;
    Comp.CurrentPartID := 1;
    Comp.DisplayMode := 0;
    Comp.PartCount := 1;
    Comp.LibReference := SymName;
    Comp.ComponentDescription := SymDesc;
    Comp.Designator.Text := 'U?';

    MinX := 9999;
    MaxY := -9999;
    for I := 0 to Pins.Count - 1 do
    begin
        PX := StrToInt(Trim(PField(Pins[I], 4)));
        PY := StrToInt(Trim(PField(Pins[I], 5)));
        if (PX < MinX) then MinX := PX;
        if (PY > MaxY) then MaxY := PY;
    end;
    if (Pins.Count = 0) then
    begin
        MinX := 300;
        MaxY := 1000;
    end;
    Comp.Designator.Location := Point(MilsToCoord(MinX), MilsToCoord(MaxY + 100));

    for I := 0 to Gfx.Count - 1 do
    begin
        Entry := Trim(Gfx[I]);
        if (Entry = '') then Continue;
        GType := LowerCase(Trim(PField(Entry, 0)));
        FieldValue := Trim(PField(Entry, 1));
        if (FieldValue <> '') then GPart := StrToInt(FieldValue) else GPart := 1;
        FieldValue := Trim(PField(Entry, 2));
        if (FieldValue <> '') then GWidth := StrToInt(FieldValue) else GWidth := 1;
        if (GType = 'line') then
        begin
            SchLine := SchServer.SchObjectFactory(eLine, eCreate_Default);
            SchLine.LineWidth := GWidth;
            SchLine.Location := Point(MilsToCoord(SFloat(PField(Entry, 3))), MilsToCoord(SFloat(PField(Entry, 4))));
            SchLine.Corner := Point(MilsToCoord(SFloat(PField(Entry, 5))), MilsToCoord(SFloat(PField(Entry, 6))));
            SchLine.OwnerPartId := GPart;
            SchLine.OwnerPartDisplayMode := 0;
            Comp.AddSchObject(SchLine);
        end
        else if (GType = 'polyline') then
        begin
            Poly := SchServer.SchObjectFactory(ePolyline, eCreate_Default);
            Poly.LineWidth := GWidth;
            VCount := 0;
            while (Trim(PField(Entry, 3 + VCount)) <> '') do VCount := VCount + 1;
            VCount := VCount div 2;
            Poly.VerticesCount := VCount;
            for V := 1 to VCount do
                Poly.Vertex[V] := Point(MilsToCoord(SFloat(PField(Entry, 3 + (V - 1) * 2))),
                                        MilsToCoord(SFloat(PField(Entry, 4 + (V - 1) * 2))));
            Poly.OwnerPartId := GPart;
            Poly.OwnerPartDisplayMode := 0;
            Comp.AddSchObject(Poly);
        end
        else if (GType = 'polygon') then
        begin
            Pg := SchServer.SchObjectFactory(ePolygon, eCreate_Default);
            Pg.LineWidth := GWidth;
            Pg.IsSolid := (Trim(PField(Entry, 3)) = '1');
            Pg.AreaColor := $00B0FFFF;
            Pg.Color := $00FF0000;
            VCount := 0;
            while (Trim(PField(Entry, 4 + VCount)) <> '') do VCount := VCount + 1;
            VCount := VCount div 2;
            Pg.VerticesCount := VCount;
            for V := 1 to VCount do
                Pg.Vertex[V] := Point(MilsToCoord(SFloat(PField(Entry, 4 + (V - 1) * 2))),
                                      MilsToCoord(SFloat(PField(Entry, 5 + (V - 1) * 2))));
            Pg.OwnerPartId := GPart;
            Pg.OwnerPartDisplayMode := 0;
            Comp.AddSchObject(Pg);
        end
        else if (GType = 'rectangle') then
        begin
            R := SchServer.SchObjectFactory(eRectangle, eCreate_Default);
            R.LineWidth := GWidth;
            R.IsSolid := (Trim(PField(Entry, 3)) = '1');
            R.AreaColor := $00B0FFFF;
            R.Color := $00FF0000;
            R.Location := Point(MilsToCoord(SFloat(PField(Entry, 4))), MilsToCoord(SFloat(PField(Entry, 5))));
            R.Corner := Point(MilsToCoord(SFloat(PField(Entry, 6))), MilsToCoord(SFloat(PField(Entry, 7))));
            R.OwnerPartId := GPart;
            R.OwnerPartDisplayMode := 0;
            Comp.AddSchObject(R);
        end
        else if (GType = 'arc') then
        begin
            SchArc := SchServer.SchObjectFactory(eArc, eCreate_Default);
            SchArc.LineWidth := GWidth;
            SchArc.Location := Point(MilsToCoord(SFloat(PField(Entry, 3))), MilsToCoord(SFloat(PField(Entry, 4))));
            SchArc.Radius := MilsToCoord(SFloat(PField(Entry, 5)));
            SchArc.StartAngle := SFloat(PField(Entry, 6));
            SchArc.EndAngle := SFloat(PField(Entry, 7));
            SchArc.OwnerPartId := GPart;
            SchArc.OwnerPartDisplayMode := 0;
            Comp.AddSchObject(SchArc);
        end;
    end;

    for I := 0 to Pins.Count - 1 do
    begin
        Entry := Pins[I];
        SchPin := SchServer.SchObjectFactory(ePin, eCreate_Default);
        if (SchPin = nil) then Continue;
        SchPin.Designator := Trim(PField(Entry, 0));
        SchPin.Name := PField(Entry, 1);
        SchPin.Electrical := PinElec(Trim(PField(Entry, 2)));
        SchPin.Orientation := PinOrient(Trim(PField(Entry, 3)));
        SchPin.Location := Point(MilsToCoord(StrToInt(Trim(PField(Entry, 4)))), MilsToCoord(StrToInt(Trim(PField(Entry, 5)))));
        FieldValue := Trim(PField(Entry, 7));
        if (FieldValue <> '') then SchPin.PinLength := MilsToCoord(SFloat(FieldValue));
        FieldValue := Trim(PField(Entry, 6));
        if (FieldValue <> '') then SchPin.OwnerPartId := StrToInt(FieldValue) else SchPin.OwnerPartId := 1;
        SchPin.OwnerPartDisplayMode := 0;
        Comp.AddSchObject(SchPin);
    end;

    CurrentLib.AddSchComponent(Comp);
    SchServer.RobotManager.SendMessage(nil, c_BroadCast, SCHM_PrimitiveRegistration, Comp.I_ObjectAddress);
    CurrentLib.CurrentSchComponent := Comp;
    CurrentLib.GraphicallyInvalidate;
    Result := True;
end;

{ SYMBATCH schlib spec: ported from altium-mcp CreateSymbolsBatch. SYMBOL|name|description|parts, then its PIN| and GRAPHIC| lines }
procedure LibSymbolsBatch(LibPath: String; SpecPath: String);
var
    Lines, Pins, Gfx : TStringList;
    Line, Kind, CurName, CurDesc : String;
    i, Created, Failed2 : Integer;
begin
    if (not FileExists(SpecPath)) then
    begin
        Say('ERR spec file not found ' + SpecPath);
        Exit;
    end;
    if (not FocusLib(LibPath, 'SchLib')) then Exit;
    Lines := TStringList.Create;
    Pins := TStringList.Create;
    Gfx := TStringList.Create;
    Lines.LoadFromFile(SpecPath);
    CurName := '';
    CurDesc := '';
    Created := 0;
    Failed2 := 0;
    for i := 0 to Lines.Count do
    begin
        if (i < Lines.Count) then
        begin
            Line := Lines[i];
            Kind := UpperCase(Trim(PField(Line, 0)));
        end
        else
        begin
            Line := '';
            Kind := 'SYMBOL';        { flush the last symbol }
        end;
        if (Kind = 'SYMBOL') then
        begin
            if (CurName <> '') then
            begin
                Log('symbol ' + CurName);
                if LibMakeSymbol(CurName, CurDesc, Pins, Gfx) then
                    Created := Created + 1
                else
                begin
                    Failed2 := Failed2 + 1;
                    Log('symbol refused: ' + CurName);
                end;
            end;
            Pins.Clear;
            Gfx.Clear;
            CurName := Trim(PField(Line, 1));
            CurDesc := PField(Line, 2);
        end
        else if (Kind = 'PIN') then
            Pins.Add(Copy(Line, 5, Length(Line)))
        else if (Kind = 'GRAPHIC') then
            Gfx.Add(Copy(Line, 9, Length(Line)));
    end;
    Lines.Free;
    Pins.Free;
    Gfx.Free;
    Log('symbols created ' + IntToStr(Created) + ', refused ' + IntToStr(Failed2));
    if (Failed2 > 0) then Say('ERR ' + IntToStr(Failed2) + ' symbols were refused (see the log)');
end;

procedure LibSymbolRemove(LibPath: String; Name: String);
var
    Lib    : ISch_Lib;
    It     : ISch_Iterator;
    Comp, Victim : ISch_Component;
begin
    if (not FocusLib(LibPath, 'SchLib')) then Exit;
    Lib := SchServer.GetCurrentSchDocument;
    if (Lib = nil) then
    begin
        Say('ERR no schematic library is open in Altium');
        Exit;
    end;
    if (Lib.ObjectID <> eSchLib) then
    begin
        Say('ERR the open document is not a schematic library');
        Exit;
    end;
    Victim := nil;
    It := Lib.SchLibIterator_Create;
    It.AddFilter_ObjectSet(MkSet(eSchComponent));
    Comp := It.FirstSchObject;
    while (Comp <> nil) do
    begin
        if (Comp.LibReference = Name) then Victim := Comp;
        Comp := It.NextSchObject;
    end;
    Lib.SchIterator_Destroy(It);
    if (Victim <> nil) then
    begin
        Lib.RemoveSchComponent(Victim);
        Log('removed symbol ' + Name);
    end
    else
        Log('symbol ' + Name + ' not present');
end;

{ SYMLINK schlib linksfile: Symbol=Footprint lines; the footprint is linked by NAME (never a file path) }
procedure LibLinkFootprints(LibPath: String; LinksPath: String);
var
    Lib   : ISch_Lib;
    It    : ISch_Iterator;
    Comp  : ISch_Component;
    Impl  : ISch_Implementation;
    Links : TStringList;
    Fp    : String;
    n     : Integer;
begin
    if (not FocusLib(LibPath, 'SchLib')) then Exit;
    Lib := SchServer.GetCurrentSchDocument;
    if (Lib = nil) then
    begin
        Say('ERR no schematic library is open in Altium');
        Exit;
    end;
    if (Lib.ObjectID <> eSchLib) then
    begin
        Say('ERR the open document is not a schematic library');
        Exit;
    end;
    Links := TStringList.Create;
    Links.LoadFromFile(LinksPath);
    n := 0;
    It := Lib.SchLibIterator_Create;
    It.AddFilter_ObjectSet(MkSet(eSchComponent));
    Comp := It.FirstSchObject;
    while (Comp <> nil) do
    begin
        Fp := Links.Values[Comp.LibReference];
        if (Fp <> '') then
        begin
            Impl := Comp.AddSchImplementation;
            Impl.ModelName := Fp;
            Impl.ModelType := 'PCBLIB';
            Impl.IsCurrent := True;
            Impl.UseComponentLibrary := True;
            n := n + 1;
        end;
        Comp := It.NextSchObject;
    end;
    Lib.SchIterator_Destroy(It);
    Links.Free;
    Lib.GraphicallyInvalidate;
    Log('linked ' + IntToStr(n));
end;

{ SYMPROPS schlib propsfile: Symbol=Prefix|Comment  ->  designator "Prefix?" and the comment }
procedure LibSetProps(LibPath: String; PropsPath: String);
var
    Lib   : ISch_Lib;
    It, PIt : ISch_Iterator;
    Comp  : ISch_Component;
    Prm   : ISch_Parameter;
    Props : TStringList;
    V     : String;
    n     : Integer;
begin
    if (not FocusLib(LibPath, 'SchLib')) then Exit;
    Lib := SchServer.GetCurrentSchDocument;
    if (Lib = nil) then
    begin
        Say('ERR no schematic library is open in Altium');
        Exit;
    end;
    if (Lib.ObjectID <> eSchLib) then
    begin
        Say('ERR the open document is not a schematic library');
        Exit;
    end;
    Props := TStringList.Create;
    Props.LoadFromFile(PropsPath);
    n := 0;
    It := Lib.SchLibIterator_Create;
    It.AddFilter_ObjectSet(MkSet(eSchComponent));
    Comp := It.FirstSchObject;
    while (Comp <> nil) do
    begin
        V := Props.Values[Comp.LibReference];
        if (V <> '') then
        begin
            Comp.Designator.Text := PField(V, 0) + '?';
            Comp.Comment.Text := PField(V, 1);
            { the Comment parameter by name too: the property alone did not always persist }
            PIt := Comp.SchIterator_Create;
            PIt.AddFilter_ObjectSet(MkSet(eParameter));
            Prm := PIt.FirstSchObject;
            while (Prm <> nil) do
            begin
                if (UpperCase(Prm.Name) = 'COMMENT') then Prm.Text := PField(V, 1);
                Prm := PIt.NextSchObject;
            end;
            Comp.SchIterator_Destroy(PIt);
            n := n + 1;
        end;
        Comp := It.NextSchObject;
    end;
    Lib.SchIterator_Destroy(It);
    Props.Free;
    Lib.GraphicallyInvalidate;
    Log('designator and comment set on ' + IntToStr(n));
end;

function FindParam(Comp: ISch_Component; Name: String): ISch_Parameter;
var
    PIt : ISch_Iterator;
    Prm : ISch_Parameter;
begin
    Result := nil;
    PIt := Comp.SchIterator_Create;
    PIt.AddFilter_ObjectSet(MkSet(eParameter));
    Prm := PIt.FirstSchObject;
    while (Prm <> nil) do
    begin
        if (UpperCase(Prm.Name) = UpperCase(Name)) then Result := Prm;
        Prm := PIt.NextSchObject;
    end;
    Comp.SchIterator_Destroy(PIt);
end;

{ SYMPARAMS schlib paramsfile: lines Symbol|Name|Value  ->  a hidden parameter on the symbol (changed when it exists) }
procedure LibSetParams(LibPath: String; ParamsPath: String);
var
    Lib   : ISch_Lib;
    It    : ISch_Iterator;
    Comp  : ISch_Component;
    Prm   : ISch_Parameter;
    Pars  : TStringList;
    i, n  : Integer;
begin
    if (not FocusLib(LibPath, 'SchLib')) then Exit;
    Lib := SchServer.GetCurrentSchDocument;
    if (Lib = nil) then
    begin
        Say('ERR no schematic library is open in Altium');
        Exit;
    end;
    if (Lib.ObjectID <> eSchLib) then
    begin
        Say('ERR the open document is not a schematic library');
        Exit;
    end;
    Pars := TStringList.Create;
    Pars.LoadFromFile(ParamsPath);
    n := 0;
    It := Lib.SchLibIterator_Create;
    It.AddFilter_ObjectSet(MkSet(eSchComponent));
    Comp := It.FirstSchObject;
    while (Comp <> nil) do
    begin
        for i := 0 to Pars.Count - 1 do
            if (PField(Pars[i], 0) = Comp.LibReference) and (PField(Pars[i], 1) <> '') then
            begin
                Prm := FindParam(Comp, PField(Pars[i], 1));
                if (Prm <> nil) then
                    Prm.Text := PField(Pars[i], 2)
                else
                begin
                    Prm := SchServer.SchObjectFactory(eParameter, eCreate_Default);
                    Prm.Name := PField(Pars[i], 1);
                    Prm.Text := PField(Pars[i], 2);
                    Prm.IsHidden := True;
                    Comp.AddSchObject(Prm);
                    SchServer.RobotManager.SendMessage(Comp.I_ObjectAddress, c_BroadCast, SCHM_PrimitiveRegistration, Prm.I_ObjectAddress);
                end;
                n := n + 1;
            end;
        Comp := It.NextSchObject;
    end;
    Lib.SchIterator_Destroy(It);
    Pars.Free;
    Lib.GraphicallyInvalidate;
    Log('parameters set ' + IntToStr(n));
end;

function PinCountOf(C: ISch_Component): Integer;
var
    PIt : ISch_Iterator;
    P   : ISch_Pin;
begin
    Result := 0;
    PIt := C.SchIterator_Create;
    PIt.AddFilter_ObjectSet(MkSet(ePin));
    P := PIt.FirstSchObject;
    while (P <> nil) do
    begin
        Result := Result + 1;
        P := PIt.NextSchObject;
    end;
    C.SchIterator_Destroy(PIt);
end;

{ HIDEPINS schlib hidefile: pin NAMES off on every 2-pin symbol and on every symbol listed in hidefile (Name=1 lines: its pin
  names do not fit in the body); the numbers stay }
procedure LibHidePinNames(LibPath: String; HidePath: String);
var
    Lib   : ISch_Lib;
    It, PIt : ISch_Iterator;
    C     : ISch_Component;
    P     : ISch_Pin;
    Hide  : TStringList;
    changed : Integer;
begin
    if (not FocusLib(LibPath, 'SchLib')) then Exit;
    Lib := SchServer.GetCurrentSchDocument;
    if (Lib = nil) then
    begin
        Say('ERR no schematic library is open in Altium');
        Exit;
    end;
    if (Lib.ObjectID <> eSchLib) then
    begin
        Say('ERR the open document is not a schematic library');
        Exit;
    end;
    Hide := TStringList.Create;
    if (HidePath <> '') then Hide.LoadFromFile(HidePath);
    changed := 0;
    It := Lib.SchLibIterator_Create;
    It.AddFilter_ObjectSet(MkSet(eSchComponent));
    C := It.FirstSchObject;
    while (C <> nil) do
    begin
        if (PinCountOf(C) = 2) or (Hide.Values[C.LibReference] <> '') then
        begin
            PIt := C.SchIterator_Create;
            PIt.AddFilter_ObjectSet(MkSet(ePin));
            P := PIt.FirstSchObject;
            while (P <> nil) do
            begin
                if P.ShowName then
                begin
                    P.ShowName := False;
                    changed := changed + 1;
                end;
                P := PIt.NextSchObject;
            end;
            C.SchIterator_Destroy(PIt);
        end;
        C := It.NextSchObject;
    end;
    Lib.SchIterator_Destroy(It);
    Hide.Free;
    Lib.GraphicallyInvalidate;
    Log('pin names hidden ' + IntToStr(changed));
end;

{ ---------------------------------------------------------------- package }

{ Altium resolves a placed part's library by FILE NAME: another installed library of the same name (an older copy of the
  project) would win. Uninstalls every other one and logs "uninstalled same-name <path>". }
procedure UninstallSameName(IntLib: String);
var
    i : Integer;
    P : String;
begin
    for i := IntegratedLibraryManager.InstalledLibraryCount - 1 downto 0 do
    begin
        P := IntegratedLibraryManager.InstalledLibraryPath(i);
        if (UpperCase(ExtractFileName(P)) = UpperCase(ExtractFileName(IntLib))) and (not SameFile(P, IntLib)) then
        begin
            IntegratedLibraryManager.UninstallLibrary(P);
            Log('uninstalled same-name ' + P);
        end;
    end;
end;

{ COMPILE libpkg intlib: closes the package's open documents, compiles and installs the IntLib (ported from LibTool.pas).
  A source document that is open (a Free Document) is silently left out of the IntLib, and a modified one raises a
  "save?" box nobody can answer, so: refuse when one is modified. }
procedure LibCompile(LibPkg: String; IntLib: String);
var
    Prj  : IDispatch;
    Doc  : IDispatch;
    i, Dirty : Integer;
    OutPath : String;
begin
    Prj := GetWorkspace.DM_GetProjectFromPath(LibPkg);
    if (Prj = nil) then Prj := GetWorkspace.DM_OpenProject(LibPkg, True);
    if (Prj = nil) then
    begin
        Say('ERR cannot open ' + LibPkg);
        Exit;
    end;
    OutPath := Prj.DM_GetOutputPath + '\' + ChangeFileExt(ExtractFileName(LibPkg), '.IntLib');
    Log('output ' + OutPath);
    Dirty := 0;
    for i := 0 to Prj.DM_LogicalDocumentCount - 1 do
    begin
        Doc := OpenDocOf(Prj.DM_LogicalDocuments(i).DM_FullPath);
        if (Doc <> nil) then
            if Doc.Modified then
            begin
                Dirty := Dirty + 1;
                Log('modified: ' + Doc.FileName);
            end;
    end;
    if (Dirty > 0) then
    begin
        Say('ERR ' + IntToStr(Dirty) + ' modified source documents are open; they were not saved');
        Exit;
    end;
    for i := 0 to Prj.DM_LogicalDocumentCount - 1 do
        CloseDocByPath(Prj.DM_LogicalDocuments(i).DM_FullPath);
    IntegratedLibraryManager.UninstallLibrary(IntLib);
    Prj.DM_Compile;
    Log('compiled');
    UninstallSameName(IntLib);
    IntegratedLibraryManager.InstallLibrary(IntLib);
    Log('installed, components=' + IntToStr(IntegratedLibraryManager.GetComponentCount(IntLib)));
end;

{ INSTALL intlib: (re)install an IntLib that exists on disk, used to put the previous library back after a failed build }
procedure LibInstall(IntLib: String);
begin
    if (not FileExists(IntLib)) then
    begin
        Say('ERR no such file ' + IntLib);
        Exit;
    end;
    IntegratedLibraryManager.UninstallLibrary(IntLib);
    UninstallSameName(IntLib);
    IntegratedLibraryManager.InstallLibrary(IntLib);
    Log('installed ' + IntLib);
end;

{ CHECKINST intlib: logs INSTALLED yes/no from Altium's own list of installed libraries }
procedure LibCheckInstalled(IntLib: String);
var
    i, n : Integer;
    Found : Boolean;
begin
    Found := False;
    n := IntegratedLibraryManager.InstalledLibraryCount;
    for i := 0 to n - 1 do
        if SameFile(IntegratedLibraryManager.InstalledLibraryPath(i), IntLib) then Found := True;
    if Found then
        Log('INSTALLED yes ' + IntLib)
    else
        Log('INSTALLED no ' + IntLib);
end;

{ ---- drawing a sheet: parts from the project SchLib, wire stubs, net labels, power ports, No ERC.
  The layout and every coordinate come from Python (scripts/altium/draw.py); this side only creates the objects. ---- }

function RotOf(N: Integer): Integer;
begin
    if (N = 1) then Result := eRotate90
    else if (N = 2) then Result := eRotate180
    else if (N = 3) then Result := eRotate270
    else Result := eRotate0;
end;

function CountKind(Sch: IDispatch; Kind: Integer): Integer;
var
    It, O : IDispatch;
begin
    Result := 0;
    It := Sch.SchIterator_Create;
    It.AddFilter_ObjectSet(MkSet(Kind));
    O := It.FirstSchObject;
    while (O <> nil) do
    begin
        Result := Result + 1;
        O := It.NextSchObject;
    end;
    Sch.SchIterator_Destroy(It);
end;

{ removes every object of a kind, one at a time (an iterator does not survive a removal) }
procedure RemoveKind(Sch: IDispatch; Kind: Integer);
var
    It, O, Found : IDispatch;
begin
    repeat
        Found := nil;
        It := Sch.SchIterator_Create;
        It.AddFilter_ObjectSet(MkSet(Kind));
        Found := It.FirstSchObject;
        Sch.SchIterator_Destroy(It);
        if (Found <> nil) then Sch.RemoveSchObject(Found);
    until (Found = nil);
    Sch.GraphicallyInvalidate;
end;

{ everything the drawing commands make or wipe, counted (a sheet with wires and labels but no part is not empty either) }
function DrawnCount(Sch: IDispatch): Integer;
begin
    Result := CountKind(Sch, eSchComponent) + CountKind(Sch, eWire) + CountKind(Sch, eNetLabel) + CountKind(Sch, ePowerObject)
              + CountKind(Sch, eNoERC) + CountKind(Sch, eJunction) + CountKind(Sch, ePort);
end;

{ DRAWCHECK path replace: the sheet may be drawn on. Refused when Altium holds unsaved changes in it (a backup of the file would
  not cover them) or when anything is on it and replace is not 1. Changes nothing. }
procedure DrawCheck(Path: String; Replace: String);
var
    Sch, D : IDispatch;
    n      : Integer;
begin
    D := OpenDocOf(Path);
    if (D <> nil) then
        if (IntToStr(D.Modified) <> '0') then      { 'if D.Modified' reads a true value as false here }
        begin
            Say('ERR the sheet is open in Altium with unsaved changes; save or close it first. Nothing was changed');
            Exit;
        end;
    Sch := SchOf(Path);
    if (Sch = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    n := DrawnCount(Sch);
    if (n > 0) and (Replace <> '1') then
    begin
        Say('ERR the sheet already has ' + IntToStr(n) + ' objects (parts, wires, labels); nothing was changed');
        Exit;
    end;
    Log('drawcheck ' + IntToStr(n) + ' objects');
end;

{ DRAWBEGIN path replace: the sheet is wiped only when replace is 1 (DRAWCHECK ran before, this is the second lock) }
procedure DrawBegin(Path: String; Replace: String; Style: String);
var
    Sch : IDispatch;
    n   : Integer;
begin
    Sch := SchOf(Path);
    if (Sch = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    n := DrawnCount(Sch);
    if (n > 0) and (Replace <> '1') then
    begin
        Say('ERR the sheet already has ' + IntToStr(n) + ' objects (parts, wires, labels); nothing was changed');
        Exit;
    end;
    if (n > 0) then
    begin
        RemoveKind(Sch, eSchComponent);
        RemoveKind(Sch, eWire);
        RemoveKind(Sch, eNetLabel);
        RemoveKind(Sch, ePowerObject);
        RemoveKind(Sch, eNoERC);
        RemoveKind(Sch, eJunction);
        RemoveKind(Sch, ePort);
    end;
    if (Style = '1') then SheetSetupStyle(Sch, 1) else SheetSetupStyle(Sch, 0);      { only A4 and A3 are drawn }
    ClearFrames(Path);
    Log('drawbegin ' + IntToStr(n) + ' objects removed');
end;

{ PLACE path ref libref schlib x y pins: the component comes from the SchLib FILE (an IntLib name or path gives nil, and a
  part placed any other way has no pins). It must have the pin count the library symbol has, or the run stops.
  Optional DesX DesY ComX ComY (mils, sheet coordinates, '' = leave where the library symbol has it): the lower left corner of the
  designator text and of the comment text, so draw.py puts both clear of every pin, label and power port (the library symbol's own
  spots sit on top of them). }
procedure PlacePart(Path: String; Ref: String; LibRef: String; SchLib: String; X, Y, Pins: Integer;
                    DesX, DesY, ComX, ComY: String);
var
    Sch  : IDispatch;
    C    : ISch_Component;
    Got  : Integer;
begin
    Sch := SchOf(Path);
    if (Sch = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    C := SchServer.LoadComponentFromLibrary(LibRef, SchLib);
    if (C = nil) then
    begin
        Say('ERR ' + Ref + ': symbol ' + LibRef + ' not found in ' + SchLib);
        Exit;
    end;
    C.Designator.Text := Ref;
    Sch.AddSchObject(C);
    C.MoveToXY(MilsToCoord(X), MilsToCoord(Y));       { after the add: this moves the pins too, setting Location does not }
    Got := PinCountOf(C);
    if (Got <> Pins) then
    begin
        Say('ERR ' + Ref + ' (' + LibRef + ') was placed with ' + IntToStr(Got) + ' pins, the library symbol has ' + IntToStr(Pins));
        Exit;
    end;
    if (DesX <> '') and (DesY <> '') then
    begin
        C.Designator.Orientation := eRotate0;
        C.Designator.Justification := eJustify_BottomLeft;      { the planner's text boxes start at the spot and run right and up }
        C.Designator.Location := Point(MilsToCoord(StrToInt(DesX)), MilsToCoord(StrToInt(DesY)));
    end;
    if (ComX <> '') and (ComY <> '') then
    begin
        C.Comment.Orientation := eRotate0;
        C.Comment.Justification := eJustify_BottomLeft;
        C.Comment.Location := Point(MilsToCoord(StrToInt(ComX)), MilsToCoord(StrToInt(ComY)));
    end;
    Log('placed ' + Ref + ' ' + LibRef + ' pins=' + IntToStr(Got));
end;

procedure DrawWire(Path: String; X1, Y1, X2, Y2: Integer);
var
    Sch, W : IDispatch;
begin
    Sch := SchOf(Path);
    if (Sch = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    W := SchServer.SchObjectFactory(eWire, eCreate_Default);
    W.InsertVertex := 1;
    W.SetState_Vertex(1, Point(MilsToCoord(X1), MilsToCoord(Y1)));
    W.InsertVertex := 2;
    W.SetState_Vertex(2, Point(MilsToCoord(X2), MilsToCoord(Y2)));
    Sch.RegisterSchObjectInContainer(W);
end;

procedure DrawNetLabel(Path: String; X, Y, Rot: Integer; Txt: String);
var
    Sch, L : IDispatch;
begin
    Sch := SchOf(Path);
    if (Sch = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    L := SchServer.SchObjectFactory(eNetLabel, eCreate_Default);
    L.Location := Point(MilsToCoord(X), MilsToCoord(Y));
    L.Text := Txt;
    L.Orientation := RotOf(Rot);
    Sch.RegisterSchObjectInContainer(L);
end;

procedure DrawPower(Path: String; X, Y, Rot, Style: Integer; Txt: String);
var
    Sch, P : IDispatch;
begin
    Sch := SchOf(Path);
    if (Sch = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    P := SchServer.SchObjectFactory(ePowerObject, eCreate_Default);
    P.Location := Point(MilsToCoord(X), MilsToCoord(Y));
    P.Text := Txt;
    P.Style := Style;
    P.Orientation := RotOf(Rot);
    Sch.RegisterSchObjectInContainer(P);
end;

procedure DrawNoErc(Path: String; X, Y: Integer);
var
    Sch, N : IDispatch;
begin
    Sch := SchOf(Path);
    if (Sch = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    N := SchServer.SchObjectFactory(eNoERC, eCreate_Default);
    N.Location := Point(MilsToCoord(X), MilsToCoord(Y));
    Sch.RegisterSchObjectInContainer(N);
end;

{ ---------------------------------------------------------------- PCB placement and routing (scripts/altium/layout.py makes the lines)
  Every command works on the board of the path. Positions are mm. }

function MmCoord(S: String): Integer;
begin
    Result := MilsToCoord(SFloat(S) / 0.0254);
end;

{ what a student can have drawn on a board is not ours to count or wipe: only components and copper (signal layers, vias) are }
function PcbIsCopper(O: IDispatch; Kind: Integer): Boolean;
begin
    Result := False;
    if (Kind <> eComponentObject) and (Kind <> eNetObject) then
        if O.InComponent then Exit;                  { the copper of a footprint belongs to the footprint: never counted, never removed }
    Result := True;
    if (Kind = eComponentObject) or (Kind = eViaObject) or (Kind = eNetObject) then Exit;
    { the polygon cut-outs this tool draws (CUTOUT) are ours as well: ROUTEBEGIN replace removes them, or they pile up on every reroute }
    if (Kind = eRegionObject) and (O.Kind <> eRegionKind_Copper) and (O.Kind <> eRegionKind_Cutout) then
    begin
        Result := False;
        Exit;
    end;
    Result := (O.Layer = eTopLayer) or (O.Layer = eBottomLayer) or ((O.Layer >= eMidLayer1) and (O.Layer <= eMidLayer30));
end;

function PcbObjCount(B: IDispatch; Kind: Integer): Integer;
var
    It, O : IDispatch;
begin
    Result := 0;
    It := B.BoardIterator_Create;
    It.AddFilter_ObjectSet(MkSet(Kind));
    It.AddFilter_LayerSet(AllLayers);
    It.AddFilter_Method(eProcessAll);
    O := It.FirstPCBObject;
    while (O <> nil) do
    begin
        if PcbIsCopper(O, Kind) then Result := Result + 1;
        O := It.NextPCBObject;
    end;
    B.BoardIterator_Destroy(It);
end;

{ removes every object of a kind from the board, one at a time (an iterator does not survive a removal) }
procedure PcbRemoveKind(B: IDispatch; Kind: Integer);
var
    It, O : IDispatch;
    L     : TInterfaceList;
    i     : Integer;
begin
    L := TInterfaceList.Create;          { collected first (an iterator does not survive a removal), then removed: linear, not quadratic }
    It := B.BoardIterator_Create;
    It.AddFilter_ObjectSet(MkSet(Kind));
    It.AddFilter_LayerSet(AllLayers);
    It.AddFilter_Method(eProcessAll);
    O := It.FirstPCBObject;
    while (O <> nil) do
    begin
        if PcbIsCopper(O, Kind) then L.Add(O);
        O := It.NextPCBObject;
    end;
    B.BoardIterator_Destroy(It);
    PCBServer.PreProcess;
    try
        for i := 0 to L.Count - 1 do
        begin
            O := L.Items[i];
            B.RemovePCBObject(O);
        end;
    finally
        PCBServer.PostProcess;
    end;
    L.Free;
end;

function PcbPlacedCount(B: IDispatch): Integer;
begin
    Result := PcbObjCount(B, eComponentObject) + PcbObjCount(B, eTrackObject) + PcbObjCount(B, eViaObject)
              + PcbObjCount(B, eArcObject) + PcbObjCount(B, ePolyObject) + PcbObjCount(B, eRegionObject) + PcbObjCount(B, eFillObject);
end;

{ PCBCHECK path replace: the board may be placed on. Refused when Altium holds unsaved changes in it or anything is on it and
  replace is not 1. Logs the outline box (mils) so that the Python side can tell the placeholder outline of a new board from a drawn one. }
procedure PcbCheck(Path: String; Replace: String; Mode: String);
var
    B, D, O, R, S1, S2 : IDispatch;
    n, i, rectok       : Integer;
    straight           : Integer;
    bx0, bx1, by0, by1 : Integer;
begin
    D := OpenDocOf(Path);
    if (D <> nil) then
        if (IntToStr(D.Modified) <> '0') then
        begin
            Say('ERR the board is open in Altium with unsaved changes; save or close it first. Nothing was changed');
            Exit;
        end;
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    n := PcbPlacedCount(B);
    if (Mode = 'route') then n := n - PcbObjCount(B, eComponentObject);        { routing: only the copper counts, parts are meant to be there }
    O := B.BoardOutline;
    R := O.BoundingRectangle;
    { BoundingRectangle is cached: right after OUTLINE changed the corners (same session, before the file is reopened) it still
      holds the old box although the corners and the saved file are new. Straight edges: take the box from the corners. }
    straight := 1;
    for i := 0 to O.PointCount - 1 do
        if (O.Segments[i].Kind <> 0) then straight := 0;
    if (straight = 1) and (O.PointCount >= 3) then
    begin
        bx0 := O.Segments[0].vx; bx1 := bx0; by0 := O.Segments[0].vy; by1 := by0;
        for i := 1 to O.PointCount - 1 do
        begin
            S1 := O.Segments[i];
            if (S1.vx < bx0) then bx0 := S1.vx;
            if (S1.vx > bx1) then bx1 := S1.vx;
            if (S1.vy < by0) then by0 := S1.vy;
            if (S1.vy > by1) then by1 := S1.vy;
        end;
    end
    else
    begin
        bx0 := R.Left; bx1 := R.Right; by0 := R.Bottom; by1 := R.Top;
    end;
    rectok := 0;                                   { four points and every edge horizontal or vertical: a real rectangle }
    if (O.PointCount = 4) then
    begin
        rectok := 1;
        for i := 0 to 3 do
        begin
            S1 := O.Segments[i];
            S2 := O.Segments[(i + 1) mod 4];
            if (S1.vx <> S2.vx) and (S1.vy <> S2.vy) then rectok := 0;
        end;
        if (bx1 = bx0) or (by1 = by0) then rectok := 0;
    end;
    Log('pcbcheck rect=' + IntToStr(rectok) + ' objects=' + IntToStr(n) + ' parts=' + IntToStr(PcbObjCount(B, eComponentObject)) + ' tracks=' + IntToStr(PcbObjCount(B, eTrackObject)) + ' vias=' + IntToStr(PcbObjCount(B, eViaObject)) + ' arcs=' + IntToStr(PcbObjCount(B, eArcObject))
        + ' polys=' + IntToStr(PcbObjCount(B, ePolyObject)) + ' regions=' + IntToStr(PcbObjCount(B, eRegionObject)) + ' fills=' + IntToStr(PcbObjCount(B, eFillObject))
        + ' outline_pts=' + IntToStr(O.PointCount) + ' box_mil=' + IntToStr(CoordToMils(bx0)) + ',' + IntToStr(CoordToMils(by0)) + ','
        + IntToStr(CoordToMils(bx1)) + ',' + IntToStr(CoordToMils(by1)));
    if (n > 0) and (Replace <> '1') then
    begin
        if (Mode = 'route') then Say('ERR the board already has ' + IntToStr(n) + ' tracks, vias or pours; nothing was changed')
        else Say('ERR the board already has ' + IntToStr(n) + ' parts or copper objects; nothing was changed');
        Exit;
    end;
end;

function NetOf(B: IDispatch; Name: String): IDispatch;
var
    It, N : IDispatch;
begin
    Result := nil;
    It := B.BoardIterator_Create;
    It.AddFilter_ObjectSet(MkSet(eNetObject));
    It.AddFilter_LayerSet(AllLayers);
    It.AddFilter_Method(eProcessAll);
    N := It.FirstPCBObject;
    while (N <> nil) and (Result = nil) do
    begin
            if (N.Name = Name) then Result := N;
        N := It.NextPCBObject;
    end;
    B.BoardIterator_Destroy(It);
    if (Result = nil) then
    begin
        Result := PCBServer.PCBObjectFactory(eNetObject, eNoDimension, eCreate_Default);
        Result.Name := Name;
        B.AddPCBObject(Result);
    end;
end;

{ The nets that got scripted copper: their ratsnest is brought up to date once, before the board is saved and when the run ends,
  or the lines the copper now connects stay drawn and a routed net looks open.
  Ported from altium-mcp (MIT), server/AltiumScript/pcb_layout.pas (AnalyzeNet after placed copper), commit c0f86da. }
procedure Touch(Path: String; NetName: String);
begin
    if (Touched.IndexOf(Path + #9 + NetName) < 0) then Touched.Add(Path + #9 + NetName);
end;

procedure AnalyzeTouched;
var
    B, N : IDispatch;
    i    : Integer;
begin
    for i := 0 to Touched.Count - 1 do
    begin
        { a board the run has closed again (REVERT) is not opened for this }
        B := nil;
        if (OpenDocOf(Field(Touched[i], 0)) <> nil) then B := BoardOf(Field(Touched[i], 0));
        if (B <> nil) then
        begin
            N := NetOf(B, Field(Touched[i], 1));
            if (N <> nil) then B.AnalyzeNet(N);
        end;
    end;
    if (Touched.Count > 0) then Log('ratsnest updated for ' + IntToStr(Touched.Count) + ' nets');
    Touched.Clear;
end;

{ ROUTEBEGIN path replace: with replace 1 the copper on signal layers (tracks, vias, arcs, pours, copper regions, the cut-outs of CUTOUT, fills) goes; parts,
  footprint objects and keep-out layer objects stay. With replace 2 (the rest run beside kept copper) nothing goes: the new copper is added to what is
  there, and TRACKDEL / VIADEL take up exactly the objects the rest run moves. With replace 0 a board that has copper is refused. }
procedure PcbRouteBegin(Path: String; Replace: String);
var
    B : IDispatch;
    n : Integer;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    n := PcbPlacedCount(B) - PcbObjCount(B, eComponentObject);
    if (n > 0) and (Replace <> '1') and (Replace <> '2') then
    begin
        Say('ERR the board already has ' + IntToStr(n) + ' tracks, vias or pours; nothing was changed');
        Exit;
    end;
    if (n > 0) and (Replace = '1') then
    begin
        PcbRemoveKind(B, eTrackObject);
        Log('removed tracks');
        PcbRemoveKind(B, eViaObject);
        Log('removed vias');
        PcbRemoveKind(B, eArcObject);
        PcbRemoveKind(B, ePolyObject);
        PcbRemoveKind(B, eRegionObject);
        PcbRemoveKind(B, eFillObject);
        Log('removed the rest of the copper');
    end;
    Log('routebegin ' + IntToStr(n) + ' objects removed');
end;

{ TRACK path layer x1 y1 x2 y2 width net: layer is top, bottom, mid1 or mid2 }
procedure PcbTrack(Path: String; Layer: String; X1, Y1, X2, Y2, W, NetName: String);
var
    B, T, N : IDispatch;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    N := NetOf(B, NetName);
    PCBServer.PreProcess;
    try
        T := PCBServer.PCBObjectFactory(eTrackObject, eNoDimension, eCreate_Default);
        T.X1 := MmCoord(X1);
        T.Y1 := MmCoord(Y1);
        T.X2 := MmCoord(X2);
        T.Y2 := MmCoord(Y2);
        T.Width := MmCoord(W);
        if (Layer = 'bottom') then T.Layer := eBottomLayer
        else if (Layer = 'mid1') then T.Layer := eMidLayer1
        else if (Layer = 'mid2') then T.Layer := eMidLayer2
        else T.Layer := eTopLayer;
        B.AddPCBObject(T);
        T.Net := N;
        N.AddPCBObject(T);
        PCBServer.SendMessageToRobots(B.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, T.I_ObjectAddress);
        Touch(Path, NetName);
    finally
        PCBServer.PostProcess;
    end;
end;

{ VIA path x y diameter hole net: a through via, top to bottom }
procedure PcbVia(Path: String; X, Y, Dia, Hole, NetName: String);
var
    B, V, N : IDispatch;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    N := NetOf(B, NetName);
    PCBServer.PreProcess;
    try
        V := PCBServer.PCBObjectFactory(eViaObject, eNoDimension, eCreate_Default);
        V.X := MmCoord(X);
        V.Y := MmCoord(Y);
        V.Size := MmCoord(Dia);
        V.HoleSize := MmCoord(Hole);
        V.LowLayer := eTopLayer;
        V.HighLayer := eBottomLayer;
        { W29/A50: the tool tents the vias it draws, on both sides (no mask opening): a bare via on HASL needs 0.2 mm to every other
          opening and makes mask webs. The saved file keeps the tent flags only when the via's own mask mode is manual (2); in rule
          mode (1, the default) they read False after a save. So the mode is set first, then the flags, and again once the via is on
          the board. This procedure cannot see what the save keeps: the route reads the saved file and says how many vias are open. }
        V.SolderMaskExpansionMode := 2;
        V.IsTenting_Top := True;
        V.IsTenting_Bottom := True;
        B.AddPCBObject(V);
        V.Net := N;
        N.AddPCBObject(V);
        V.SolderMaskExpansionMode := 2;
        V.IsTenting_Top := True;
        V.IsTenting_Bottom := True;
        PCBServer.SendMessageToRobots(B.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, V.I_ObjectAddress);
        Touch(Path, NetName);
    finally
        PCBServer.PostProcess;
    end;
end;

{ POLY path layer net x0 y0 x1 y1: a solid copper pour of the net on the layer (top, bottom, mid1 or mid2) over the box, poured over the same net only, dead copper
  removed, poured once the tracks are there (the pour keeps the board's clearance rule around everything else) }
procedure PcbPoly(Path: String; Layer: String; NetName: String; X0, Y0, X1, Y1: String);
var
    B, P, N, S : IDispatch;
    i          : Integer;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    N := NetOf(B, NetName);
    PCBServer.PreProcess;
    try
        P := PCBServer.PCBObjectFactory(ePolyObject, eNoDimension, eCreate_Default);
        P.PolyHatchStyle := ePolySolid;
        P.PourOver := ePolygonPourOver_SameNet;
        P.RemoveDead := True;
        if (Layer = 'bottom') then P.Layer := eBottomLayer
        else if (Layer = 'mid1') then P.Layer := eMidLayer1
        else if (Layer = 'mid2') then P.Layer := eMidLayer2
        else P.Layer := eTopLayer;
        P.PointCount := 4;
        for i := 0 to 3 do
        begin
            S := P.Segments[i];
            S.Kind := ePolySegmentLine;
            if (i = 0) or (i = 3) then S.vx := MmCoord(X0) else S.vx := MmCoord(X1);
            if (i = 0) or (i = 1) then S.vy := MmCoord(Y0) else S.vy := MmCoord(Y1);
            P.Segments[i] := S;
        end;
        B.AddPCBObject(P);
        P.Net := N;
        N.AddPCBObject(P);
        PCBServer.SendMessageToRobots(B.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, P.I_ObjectAddress);
        P.Rebuild;
        Touch(Path, NetName);
    finally
        PCBServer.PostProcess;
    end;
    Log('poly ' + NetName + ' ' + Layer + ' ' + X0 + ' ' + Y0 + ' ' + X1 + ' ' + Y1);
end;

{ CUTOUT path layer x0 y0 x1 y1: a polygon cut-out region (mm, layer top, bottom, mid1 or mid2) that the pour on that layer leaves free: keep-outs and
  unplated holes. Drawn before the POLY, so the pour is ONE polygon with holes in it, never several rectangles side by side. }
procedure PcbCutout(Path: String; Layer: String; X0, Y0, X1, Y1: String);
var
    B, R, Contour : IDispatch;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    PCBServer.PreProcess;
    try
        R := PCBServer.PCBObjectFactory(eRegionObject, eNoDimension, eCreate_Default);
        Contour := PCBServer.PCBContourFactory;
        Contour.AddPoint(MmCoord(X0), MmCoord(Y0));
        Contour.AddPoint(MmCoord(X1), MmCoord(Y0));
        Contour.AddPoint(MmCoord(X1), MmCoord(Y1));
        Contour.AddPoint(MmCoord(X0), MmCoord(Y1));
        R.SetOutlineContour(Contour);
        if (Layer = 'bottom') then R.Layer := eBottomLayer
        else if (Layer = 'mid1') then R.Layer := eMidLayer1
        else if (Layer = 'mid2') then R.Layer := eMidLayer2
        else R.Layer := eTopLayer;
        R.Kind := eRegionKind_Cutout;
        B.AddPCBObject(R);
        PCBServer.SendMessageToRobots(B.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, R.I_ObjectAddress);
    finally
        PCBServer.PostProcess;
    end;
    Log('cutout ' + Layer + ' ' + X0 + ' ' + Y0 + ' ' + X1 + ' ' + Y1);
end;

{ POLYDEL path: removes every polygon (the pour); tracks, vias and pads stay. Logs "polydel N". }
procedure PcbPolyDelete(Path: String);
var
    B : IDispatch;
    n : Integer;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    n := PcbObjCount(B, ePolyObject);
    PcbRemoveKind(B, ePolyObject);
    Log('polydel ' + IntToStr(n));
end;

{ pours every polygon on the board again (outline and settings kept), as Altium's Repour All does; returns how many }
function RepourAll(B: IDispatch): Integer;
var
    It, O : IDispatch;
begin
    Result := 0;
    It := B.BoardIterator_Create;
    It.AddFilter_ObjectSet(MkSet(ePolyObject));
    It.AddFilter_LayerSet(AllLayers);
    It.AddFilter_Method(eProcessAll);
    O := It.FirstPCBObject;
    while (O <> nil) do
    begin
        PCBServer.PreProcess;
        try
            O.Rebuild;
        finally
            PCBServer.PostProcess;
        end;
        Result := Result + 1;
        O := It.NextPCBObject;
    end;
    B.BoardIterator_Destroy(It);
end;

{ REPOUR path: RepourAll. The route that keeps the hand work adds tracks through a pour it leaves in place: without this the saved pour is
  'modified but not repoured'. Logs "repour N". }
procedure PcbRepour(Path: String);
var
    B : IDispatch;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    Log('repour ' + IntToStr(RepourAll(B)));
end;

{ ---- Altium's own autorouter (Situs) as the fallback after our router (docs/router-research-2026-12-13.md, Q5) ---- }

function InBars(List, Item: String): Boolean;
begin
    Result := (Item <> '') and (Pos('|' + Item + '|', '|' + List + '|') > 0);
end;

{ the routing layers the rule allows are set per layer; the same BeginModify / EndModify messages as ApplyRule }
procedure SetRuleLayer(B, R: IDispatch; L: Integer; On_: Boolean);
begin
    PCBServer.SendMessageToRobots(R.I_ObjectAddress, c_Broadcast, PCBM_BeginModify, c_NoEventData);
    R.BeginModify;
    R.SetState_RoutingLayers(L, On_);
    R.EndModify;
    PCBServer.SendMessageToRobots(R.I_ObjectAddress, c_Broadcast, PCBM_EndModify, c_NoEventData);
end;

{ SITUS path locknets offlayers: locks the tracks and vias of the nets named in locknets ('|' between names), keeps the inner layers named in
  offlayers ('|' between mid1, mid2 ...) off the Routing Layers rule, runs Altium's autorouter (PCB:AutoRoute, Action All: it opens the Situs
  dialog, which the Python side presses from outside) and, whatever happens, puts the rule back, unlocks what it locked and pours the polygons
  again. Logs "situs ok <seconds> locked=<n>" and "situs rule restored". }
{ the board open in a view of its own and in front: PCB:AutoRoute acts on the current PCB view and quietly does nothing without one (live 17/12:
  a board the script had reopened was loaded with no view, and the autorouter returned at once without its dialog) }
function FrontBoard(Path: String): Boolean;
var
    D, C : IDispatch;
    N    : Integer;
begin
    Result := False;
    D := OpenDocOf(Path);
    if (D = nil) then D := Client.OpenDocument('PCB', Path);
    if (D = nil) then Exit;
    for N := 1 to 5 do
    begin
        Client.ShowDocument(D);
        Sleep(500);
        C := PCBServer.GetCurrentPCBBoard;
        if (C <> nil) then
            if SameFile(C.FileName, Path) then
            begin
                Result := True;
                Exit;
            end;
    end;
end;

procedure PcbSitus(Path, LockNets, OffLayers: String);
var
    B, It, O, R, Made : IDispatch;
    Locked            : TInterfaceList;
    Was               : TStringList;
    i, k, L, nLock    : Integer;
    t0                : Double;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    if (not FrontBoard(Path)) then
    begin
        Say('ERR the board could not be brought to the front in Altium for its autorouter');
        Exit;
    end;
    B := BoardOf(Path);       { the board of the view now open (the same document) }
    Locked := TInterfaceList.Create;
    Was := TStringList.Create;
    Made := nil;
    t0 := Now;
    for k := 0 to 1 do
    begin
        It := B.BoardIterator_Create;
        if (k = 0) then It.AddFilter_ObjectSet(MkSet(eTrackObject)) else It.AddFilter_ObjectSet(MkSet(eViaObject));
        It.AddFilter_LayerSet(AllLayers);
        It.AddFilter_Method(eProcessAll);
        O := It.FirstPCBObject;
        while (O <> nil) do
        begin
            if (O.Net <> nil) and (not O.InComponent) and O.Moveable then
                if InBars(LockNets, O.Net.Name) then
                begin
                    Locked.Add(O);
                    O.Moveable := False;
                end;
            O := It.NextPCBObject;
        end;
        B.BoardIterator_Destroy(It);
    end;
    nLock := Locked.Count;
    { the Routing Layers rule: the first one of the board, else a temporary one that is removed again }
    R := nil;
    It := B.BoardIterator_Create;
    It.AddFilter_ObjectSet(MkSet(eRuleObject));
    It.AddFilter_LayerSet(AllLayers);
    It.AddFilter_Method(eProcessAll);
    O := It.FirstPCBObject;
    while (O <> nil) and (R = nil) do
    begin
        if (O.RuleKind = eRule_RoutingLayers) then R := O;
        O := It.NextPCBObject;
    end;
    B.BoardIterator_Destroy(It);
    if (R = nil) and (OffLayers <> '') then
    begin
        Made := PCBServer.PCBRuleFactory(eRule_RoutingLayers);
        Made.Name := 'AdvisorSitusLayers';
        Made.Scope1Expression := 'All';
        Made.Scope2Expression := 'All';
        B.AddPCBObject(Made);
        PCBServer.SendMessageToRobots(B.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, Made.I_ObjectAddress);
        R := Made;
    end;
    try
        if (R <> nil) then
            for L := 2 to 31 do
                if InBars(OffLayers, 'mid' + IntToStr(L - 1)) then
                begin
                    if R.GetState_RoutingLayers(L) then Was.Add(IntToStr(L)) ;
                    SetRuleLayer(B, R, L, False);
                end;
        O := OpenDocOf(Path);
        if (O <> nil) then O.Focus;          { PCB:AutoRoute acts on the focused PCB document }
        B.ConnectivelyValidateNets;          { live 17/12: a board the script opened (REVERT) has no connection lines until this: PCB:AutoRoute then
                                             found nothing to route and returned at once, without its dialog }
        ResetParameters;
        AddStringParameter('Action', 'All');
        RunProcess('PCB:AutoRoute');
    finally
        if (R <> nil) then
            for i := 0 to Was.Count - 1 do SetRuleLayer(B, R, StrToInt(Was[i]), True);
        if (Made <> nil) then
        begin
            PCBServer.PreProcess;
            try
                B.RemovePCBObject(Made);
            finally
                PCBServer.PostProcess;
            end;
        end;
        for i := 0 to Locked.Count - 1 do
        begin
            O := Locked.Items[i];
            O.Moveable := True;
        end;
        Log('situs rule restored');
    end;
    It := B.BoardIterator_Create;
    It.AddFilter_ObjectSet(MkSet(ePolyObject));
    It.AddFilter_LayerSet(AllLayers);
    It.AddFilter_Method(eProcessAll);
    O := It.FirstPCBObject;
    while (O <> nil) do
    begin
        O.Rebuild;
        O := It.NextPCBObject;
    end;
    B.BoardIterator_Destroy(It);
    Locked.Free;
    Was.Free;
    Log('situs ok ' + IntToStr(Round((Now - t0) * 86400)) + ' locked=' + IntToStr(nLock));
end;

{ TRACKDEL path layer x1 y1 x2 y2 [strict]: removes the one track on that layer (layer code, mm) whose ends are those points (either order), if it is
  not part of a footprint: a dead stub left by a router, or a track the rest run takes up. Logs "trackdel 1" or "trackdel 0"; with strict 1 a track
  that is not there stops the run (ERR), so the rest run never draws beside copper it meant to take up. }
procedure PcbTrackDelete(Path, Layer, X1, Y1, X2, Y2, Strict: String);
var
    B, It, O, Hit : IDispatch;
    Tol           : Integer;
    ax, ay, bx, by : Integer;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    Tol := MilsToCoord(0.1);
    ax := MmCoord(X1); ay := MmCoord(Y1); bx := MmCoord(X2); by := MmCoord(Y2);
    Hit := nil;
    It := B.BoardIterator_Create;
    It.AddFilter_ObjectSet(MkSet(eTrackObject));
    It.AddFilter_LayerSet(AllLayers);
    It.AddFilter_Method(eProcessAll);
    O := It.FirstPCBObject;
    while (O <> nil) and (Hit = nil) do
    begin
        if (not O.InComponent) and (IntToStr(O.Layer) = Layer) then
            if ((Abs(O.X1 - ax) <= Tol) and (Abs(O.Y1 - ay) <= Tol) and (Abs(O.X2 - bx) <= Tol) and (Abs(O.Y2 - by) <= Tol))
               or ((Abs(O.X1 - bx) <= Tol) and (Abs(O.Y1 - by) <= Tol) and (Abs(O.X2 - ax) <= Tol) and (Abs(O.Y2 - ay) <= Tol)) then Hit := O;
        O := It.NextPCBObject;
    end;
    B.BoardIterator_Destroy(It);
    if (Hit = nil) then
    begin
        Log('trackdel 0');
        if (Strict = '1') then Say('ERR the track to take up at ' + X1 + ' ' + Y1 + ' - ' + X2 + ' ' + Y2 + ' mm is not on the board; nothing more was changed');
        Exit;
    end;
    PCBServer.PreProcess;
    try
        B.RemovePCBObject(Hit);
    finally
        PCBServer.PostProcess;
    end;
    Log('trackdel 1');
end;

{ VIADEL path x y net: removes the one via at that point (mm) that is not part of a footprint and is on that net (any net when net is
  empty): a via the rest run takes up to route it again. A via that is not there stops the run (ERR). Logs "viadel 1". }
procedure PcbViaDelete(Path, X, Y, NetName: String);
var
    B, It, O, Hit : IDispatch;
    Tol           : Integer;
    ax, ay        : Integer;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    Tol := MilsToCoord(0.1);
    ax := MmCoord(X); ay := MmCoord(Y);
    Hit := nil;
    It := B.BoardIterator_Create;
    It.AddFilter_ObjectSet(MkSet(eViaObject));
    It.AddFilter_LayerSet(AllLayers);
    It.AddFilter_Method(eProcessAll);
    O := It.FirstPCBObject;
    while (O <> nil) and (Hit = nil) do
    begin
        if (not O.InComponent) and (Abs(O.X - ax) <= Tol) and (Abs(O.Y - ay) <= Tol) then
            if (NetName = '') then Hit := O
            else if (O.Net <> nil) then
                if (O.Net.Name = NetName) then Hit := O;
        O := It.NextPCBObject;
    end;
    B.BoardIterator_Destroy(It);
    if (Hit = nil) then
    begin
        Say('ERR the via of ' + NetName + ' to take up at ' + X + ' ' + Y + ' mm is not on the board; nothing more was changed');
        Exit;
    end;
    PCBServer.PreProcess;
    try
        B.RemovePCBObject(Hit);
    finally
        PCBServer.PostProcess;
    end;
    Log('viadel 1');
end;

procedure PcbBegin(Path: String; Replace: String);
var
    B : IDispatch;
    n : Integer;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    n := PcbPlacedCount(B);
    if (n > 0) and (Replace <> '1') then
    begin
        Say('ERR the board already has ' + IntToStr(n) + ' parts or copper objects; nothing was changed');
        Exit;
    end;
    if (n > 0) then
    begin
        PcbRemoveKind(B, eTrackObject);
        Log('removed tracks');
        PcbRemoveKind(B, eViaObject);
        Log('removed vias');
        PcbRemoveKind(B, eArcObject);
        Log('removed arcs');
        PcbRemoveKind(B, ePolyObject);
        Log('removed polys');
        PcbRemoveKind(B, eRegionObject);
        Log('removed regions');
        PcbRemoveKind(B, eFillObject);
        Log('removed fills');
        PcbRemoveKind(B, eComponentObject);
        Log('removed components');
        PcbRemoveKind(B, eNetObject);
    end;
    Log('pcbbegin ' + IntToStr(n) + ' objects removed');
end;

{ OUTLINE path x0 y0 x1 y1: the four corners of the board outline (a new board starts with a four point placeholder) }
procedure PcbOutline(Path: String; X0, Y0, X1, Y1: String);
var
    B, O, S : IDispatch;
    i       : Integer;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    O := B.BoardOutline;
    if (O.PointCount <> 4) then
    begin
        Say('ERR the board outline has ' + IntToStr(O.PointCount) + ' points, not the 4 of a rectangle; nothing was changed');
        Exit;
    end;
    PCBServer.PreProcess;
    try
        O.Invalidate;
        for i := 0 to 3 do
        begin
            S := O.Segments[i];
            if (i = 0) or (i = 3) then S.vx := MmCoord(X0) else S.vx := MmCoord(X1);
            if (i = 0) or (i = 1) then S.vy := MmCoord(Y0) else S.vy := MmCoord(Y1);
            O.Segments[i] := S;
        end;
        O.Rebuild;
        O.Validate;
    finally
        PCBServer.PostProcess;
    end;
    Log('outline ' + X0 + ' ' + Y0 + ' ' + X1 + ' ' + Y1);
end;

{ number of free (not part of a footprint) tracks and arcs on Mechanical 1 }
function PcbOutlineLayerCount(B: IDispatch): Integer;
var
    It, O : IDispatch;
    k     : Integer;
begin
    Result := 0;
    for k := 0 to 1 do
    begin
        It := B.BoardIterator_Create;
        if (k = 0) then It.AddFilter_ObjectSet(MkSet(eTrackObject)) else It.AddFilter_ObjectSet(MkSet(eArcObject));
        It.AddFilter_LayerSet(MkSet(eMechanical1));
        It.AddFilter_Method(eProcessAll);
        O := It.FirstPCBObject;
        while (O <> nil) do
        begin
            if (not O.InComponent) then Result := Result + 1;
            O := It.NextPCBObject;
        end;
        B.BoardIterator_Destroy(It);
    end;
end;

{ OUTLINEDRAW path x0 y0 x1 y1 width: the rectangle as four closed tracks on Mechanical 1 (what Design > Board Shape > Create Primitives
  From Board Shape draws; the OutJob's outline Gerber .GM1 comes from that layer). A drawing somebody made there is never touched:
  nothing is drawn when the layer already holds a free track or arc. Logs "outlinedraw drawn=4" or "outlinedraw drawn=0 existing=N". }
procedure PcbOutlineDraw(Path: String; X0, Y0, X1, Y1, W: String);
var
    B, T : IDispatch;
    n, i : Integer;
    ax, ay, bx, by : Integer;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    n := PcbOutlineLayerCount(B);
    if (n > 0) then
    begin
        Log('outlinedraw drawn=0 existing=' + IntToStr(n));
        Exit;
    end;
    PCBServer.PreProcess;
    try
        for i := 0 to 3 do
        begin
            if (i = 0) then begin ax := MmCoord(X0); ay := MmCoord(Y0); bx := MmCoord(X1); by := MmCoord(Y0); end;
            if (i = 1) then begin ax := MmCoord(X1); ay := MmCoord(Y0); bx := MmCoord(X1); by := MmCoord(Y1); end;
            if (i = 2) then begin ax := MmCoord(X1); ay := MmCoord(Y1); bx := MmCoord(X0); by := MmCoord(Y1); end;
            if (i = 3) then begin ax := MmCoord(X0); ay := MmCoord(Y1); bx := MmCoord(X0); by := MmCoord(Y0); end;
            T := PCBServer.PCBObjectFactory(eTrackObject, eNoDimension, eCreate_Default);
            T.X1 := ax;
            T.Y1 := ay;
            T.X2 := bx;
            T.Y2 := by;
            T.Width := MmCoord(W);
            T.Layer := eMechanical1;
            B.AddPCBObject(T);
            PCBServer.SendMessageToRobots(B.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, T.I_ObjectAddress);
        end;
    finally
        PCBServer.PostProcess;
    end;
    Log('outlinedraw drawn=4 existing=0');
end;

{ OUTLINERESIZE path x0 y0 x1 y1 width: a board that is already placed gets another rectangle: the four corners move (OUTLINE) and, when
  Mechanical 1 holds exactly four free tracks and each of them runs between corners of the old outline (our own rectangle drawing), they
  are removed and drawn again at the new size
  (OUTLINEDRAW). A drawing of any other kind (arcs, more or fewer tracks) is never touched: the log says "outlineresize drawn=0
  kept=N" and the caller warns. Parts, tracks and pours stay where they are. Logs "outlineresize drawn=4|0 ...". }
function NearCoord(A, B: Integer): Boolean;
begin
    Result := (Abs(A - B) <= MilsToCoord(1));
end;

{ a free track whose two ends both sit on corners of the old outline rectangle (ox0..ox1, oy0..oy1): our own drawing of the board shape }
function TrackOnCorners(T: IDispatch; ox0, oy0, ox1, oy1: Integer): Boolean;
begin
    Result := (NearCoord(T.X1, ox0) or NearCoord(T.X1, ox1)) and (NearCoord(T.Y1, oy0) or NearCoord(T.Y1, oy1))
          and (NearCoord(T.X2, ox0) or NearCoord(T.X2, ox1)) and (NearCoord(T.Y2, oy0) or NearCoord(T.Y2, oy1));
end;

procedure PcbOutlineResize(Path: String; X0, Y0, X1, Y1, W: String);
var
    B, It, O : IDispatch;
    L        : TInterfaceList;
    i, n, k  : Integer;
    ox0, oy0, ox1, oy1 : Integer;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    if (B.BoardOutline.PointCount <> 4) then
    begin
        Say('ERR the board outline has ' + IntToStr(B.BoardOutline.PointCount) + ' points, not the 4 of a rectangle; nothing was changed');
        Exit;
    end;
    { the corners of the outline as it is now: only tracks on those corners are our drawing of it }
    ox0 := B.BoardOutline.Segments[0].vx; ox1 := ox0; oy0 := B.BoardOutline.Segments[0].vy; oy1 := oy0;
    for i := 1 to 3 do
    begin
        if (B.BoardOutline.Segments[i].vx < ox0) then ox0 := B.BoardOutline.Segments[i].vx;
        if (B.BoardOutline.Segments[i].vx > ox1) then ox1 := B.BoardOutline.Segments[i].vx;
        if (B.BoardOutline.Segments[i].vy < oy0) then oy0 := B.BoardOutline.Segments[i].vy;
        if (B.BoardOutline.Segments[i].vy > oy1) then oy1 := B.BoardOutline.Segments[i].vy;
    end;
    PcbOutline(Path, X0, Y0, X1, Y1);
    n := PcbOutlineLayerCount(B);
    L := TInterfaceList.Create;
    It := B.BoardIterator_Create;
    It.AddFilter_ObjectSet(MkSet(eTrackObject));
    It.AddFilter_LayerSet(MkSet(eMechanical1));
    It.AddFilter_Method(eProcessAll);
    O := It.FirstPCBObject;
    while (O <> nil) do
    begin
        if (not O.InComponent) then L.Add(O);
        O := It.NextPCBObject;
    end;
    B.BoardIterator_Destroy(It);
    k := 0;
    for i := 0 to L.Count - 1 do
    begin
        O := L.Items[i];
        if TrackOnCorners(O, ox0, oy0, ox1, oy1) then k := k + 1;
    end;
    if (n = 0) then
        PcbOutlineDraw(Path, X0, Y0, X1, Y1, W)
    else if (n = 4) and (L.Count = 4) and (k = 4) then
    begin
        PCBServer.PreProcess;
        try
            for i := 0 to L.Count - 1 do
            begin
                O := L.Items[i];
                B.RemovePCBObject(O);
            end;
        finally
            PCBServer.PostProcess;
        end;
        PcbOutlineDraw(Path, X0, Y0, X1, Y1, W);
    end
    else
        Log('outlineresize drawn=0 kept=' + IntToStr(n));
    L.Free;
end;

{ PLACEFP path ref footprint pcblib x y rot libref: the footprint comes from the project PcbLib and is linked the way Update PCB
  links it (designator, source designator, library reference, footprint library) so that a later Update PCB matches it }
procedure PcbPlace(Path: String; Ref: String; Pattern: String; PcbLib: String; X, Y, Rot, LibRef, Value, LX, LY, LH, LLine, SrcId, SrcPath, LRot: String);
var
    B, Lib, C, It, P, Txt : IDispatch;
    n                : Integer;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    if (B.GetPcbComponentByRefDes(Ref) <> nil) then
    begin
        Say('ERR ' + Ref + ' is already on the board');
        Exit;
    end;
    Lib := PCBServer.LoadCompFromLibrary(Pattern, PcbLib);
    if (Lib = nil) then
    begin
        Say('ERR ' + Ref + ': footprint ' + Pattern + ' not found in ' + PcbLib);
        Exit;
    end;
    PCBServer.PreProcess;
    try
        C := PCBServer.PCBObjectFactory(eComponentObject, eNoDimension, eCreate_Default);
        C.Pattern := Pattern;
        C.Name.Text := Ref;
        C.Layer := eTopLayer;
        n := 0;
        It := Lib.GroupIterator_Create;
        P := It.FirstPCBObject;
        while (P <> nil) do
        begin
            C.AddPCBObject(P.Replicate);
            n := n + 1;
            P := It.NextPCBObject;
        end;
        Lib.GroupIterator_Destroy(It);
        B.AddPCBObject(C);
        C.SourceDesignator := Ref;
        C.SourceLibReference := LibRef;
        C.SourceFootprintLibrary := ExtractFileName(PcbLib);
        if (SrcId <> '') then C.SourceUniqueId := SrcId;
        if (SrcPath <> '') then C.SourceHierarchicalPath := SrcPath;
        C.MoveToXY(MmCoord(X), MmCoord(Y));
        C.Rotation := SFloat(Rot);
        if (Value <> '') then C.Comment.Text := Value;
        C.CommentOn := False;
        C.NameOn := True;
        if (LH <> '') then
        begin
            C.Name.UseTTFonts := False;
            if (LRot = '') then LRot := '0';
            C.Name.Rotation := SFloat(LRot);        { 0 or 90 only: a part at 180 must not carry its designator upside down }
            C.Name.Size := MmCoord(LH);
            C.Name.Width := MmCoord(LLine);
            C.Name.XLocation := MmCoord(LX) - MmCoord(FloatToStr(Length(Ref) * 0.6 * SFloat(LH) / 2));
            C.Name.YLocation := MmCoord(LY) - MmCoord(FloatToStr(SFloat(LH) / 2));
            C.NameAutoPosition := eAutoPos_Manual;      { or Altium snaps the label back on the next move }
        end;
        PCBServer.SendMessageToRobots(B.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, C.I_ObjectAddress);
    finally
        PCBServer.PostProcess;
    end;
    { the DRC checks a cached copy of a text's strokes that a scripted move leaves stale; rebuilt after the undo group closes (inside it
      the rebuild does not stick). Ported from altium-mcp (MIT), server/AltiumScript/pcb_utils.pas, commit c0f86da. }
    if (LH <> '') then
    begin
        Txt := C.Name;
        Txt.BeginModify;
        Txt.SetState_XSizeYSize;
        Txt.EndModify;
        Txt.GraphicallyInvalidate;
    end;
    Log('placed ' + Ref + ' ' + Pattern + ' primitives=' + IntToStr(n));
end;

procedure PcbPadNet(Path: String; Ref: String; PadName: String; NetName: String);
var
    B, C, P, N, It : IDispatch;
    k              : Integer;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    C := B.GetPcbComponentByRefDes(Ref);
    if (C = nil) then
    begin
        Say('ERR ' + Ref + ' is not on the board');
        Exit;
    end;
    k := 0;
    PCBServer.PreProcess;
    try
        N := NetOf(B, NetName);
        It := C.GroupIterator_Create;
        It.AddFilter_ObjectSet(MkSet(ePadObject));
        P := It.FirstPCBObject;
        while (P <> nil) do
        begin
            if (P.Name = PadName) then
            begin
                P.Net := N;
                N.AddPCBObject(P);          { without this the pad shows the net in Altium but the saved file has none }
                k := k + 1;
            end;
            P := It.NextPCBObject;
        end;
        C.GroupIterator_Destroy(It);
    finally
        PCBServer.PostProcess;
    end;
    if (k = 0) then Say('ERR ' + Ref + ': the footprint ' + C.Pattern + ' has no pad ' + PadName)
    else Log('padnet ' + Ref + '-' + PadName + ' ' + NetName + ' x' + IntToStr(k));
end;

{ PCBEXTENT path ref: the bounding box Altium itself gives the placed part (without its designator and comment), mils }
procedure PcbExtent(Path: String; Ref: String);
var
    B, C, R : IDispatch;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    C := B.GetPcbComponentByRefDes(Ref);
    if (C = nil) then
    begin
        Say('ERR ' + Ref + ' is not on the board');
        Exit;
    end;
    R := C.BoundingRectangleNoNameComment;
    Log('extent ' + Ref + ' ' + IntToStr(CoordToMils(R.Left)) + ' ' + IntToStr(CoordToMils(R.Bottom)) + ' ' + IntToStr(CoordToMils(R.Right)) + ' '
        + IntToStr(CoordToMils(R.Top)));
end;

{ DRC path report: the batch design rule check by script (no dialog); the text report is written to report }
procedure PcbDrc(Path: String; Report: String);
var
    B  : IDispatch;
    ok : Boolean;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    if FileExists(Report) then DeleteFile(Report);
    RepourAll(B);       { live 17/12: a pour left unpoured (hand edits, copper deleted) stops the batch DRC on a modal question; Altium's own answer is to repour first. The repour stays in Altium's copy only (the step wrapper keeps the document's modified flag as it was); a write step reopens the file first (REVERT) }
    ok := B.RunBatchDesignRuleCheck(Report, eDRC_Text, False, False);       { False also means 'violations found' }
    if (not FileExists(Report)) then
    begin
        Say('ERR the design rule check did not write its report');
        Exit;
    end;
    Log('drc ' + Report + ' clean=' + BoolToStr(ok, True));
end;

{ 1 when Altium holds the document open with unsaved changes (0 when closed or clean) }
function DocDirty(Path: String): Integer;
var
    D : IDispatch;
begin
    Result := 0;
    D := OpenDocOf(Path);
    if (D <> nil) then
        if (IntToStr(D.Modified) <> '0') then Result := 1;
end;

{ DOCSTATE path: logs whether Altium holds the document open with unsaved changes. Changes nothing. }
procedure DocState(Path: String);
var
    D : IDispatch;
begin
    D := OpenDocOf(Path);
    if (D = nil) then Log('docstate closed')
    else Log('docstate open modified=' + IntToStr(DocDirty(Path)));
end;

{ FOCUSDOC path: brings the document to the front when Altium holds it open (nothing is opened or changed). The tools that act on the
  focused board (the MCP tools, the student's next click) then act on the project's board, not on the one open last. }
procedure FocusDoc(Path: String);
var
    D : IDispatch;
begin
    D := OpenDocOf(Path);
    if (D = nil) then
    begin
        Log('focus: not open ' + Path);
        Exit;
    end;
    D.Focus;
    Log('focused ' + Path);
end;

{ Walks the layer stack top to bottom and logs "stacklayer <name>" for each copper layer, then "stack <signal layers>". }
procedure StackWalk(LS: IDispatch);
var
    L : IDispatch;
    n : Integer;
begin
    if (LS = nil) then
    begin
        Say('ERR the board has no layer stack');
        Exit;
    end;
    L := LS.FirstLayer;
    n := 0;
    while (L <> nil) and (n < 40) do
    begin
        Log('stacklayer ' + L.Name);
        L := LS.NextLayer(L);
        n := n + 1;
    end;
    Log('stack ' + IntToStr(LS.SignalLayerCount));
end;

{ STACKINFO path: the copper layers of the board's stack (read only) }
procedure PcbStackInfo(Path: String);
var
    B : IDispatch;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    StackWalk(B.LayerStack_V7);
end;

{ STACKDIEL path: what Altium itself holds for each electrical layer, top down: the copper thickness and the dielectric below it (read
  only). The layer objects are declared with their types: the copper thickness read through the untyped V7 objects raises an Altium
  error dialog (docs/next-tasks/stack-write-spike.md, 5b).
  Ported from altium-mcp (MIT), server/AltiumScript/pcb_utils.pas GetPCBLayerStackup, commit c0f86da. }
procedure PcbStackDiel(Path: String);
var
    B    : IPCB_Board;
    It   : IPCB_LayerObjectIterator;
    L    : IPCB_LayerObject;
    D    : IDispatch;
    n    : Integer;
    Line : String;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    It := B.ElectricalLayerIterator;
    if (It = nil) then
    begin
        Say('ERR the board has no electrical layers');
        Exit;
    end;
    n := 0;
    while It.Next and (n < 40) do
    begin
        L := It.LayerObject;
        if (L <> nil) then
        begin
            Line := 'stackdiel ' + L.Name + '|copper_mil=' + FloatToStr(CoordToMils(L.CopperThickness));
            D := L.Dielectric;
            if (D <> nil) then
                if (D.DielectricType <> eNoDielectric) then
                    Line := Line + '|type=' + IntToStr(D.DielectricType) + '|height_mil=' +
                            FloatToStr(CoordToMils(D.DielectricHeight)) + '|er=' + FloatToStr(D.DielectricConstant);
            Log(Line);
        end;
        n := n + 1;
    end;
    if (n = 0) then Say('ERR the board has no electrical layers');
end;

{ STACK path layers: a 4 layer board gets the two inner copper layers (Mid-Layer 1 and 2, signal layers: the planes of this tool are
  pours on them) under the top layer, with the JLC04161H-7628 numbers (shared/reference/jlc/pcb-capabilities.en.md): 7628 prepreg
  0.2104 mm (8.2835 mil, Er 4.4), core 1.065 mm (41.929 mil, Er 4.6), copper 1.6 mil outside and 0.6 mil inside. A board that has
  the layers already is left as it is. Saves nothing: the caller saves. Logs "stack N". }
procedure PcbStack(Path: String; Count: String);
var
    B, LS, Top, Bot, M1, M2, R : IDispatch;
begin
    B := BoardOf(Path);
    if (B = nil) then
    begin
        Say('ERR could not open ' + Path);
        Exit;
    end;
    LS := B.LayerStack_V7;
    if (LS = nil) then
    begin
        Say('ERR the board has no layer stack');
        Exit;
    end;
    if (Count = '2') then
    begin
        if (LS.SignalLayerCount <> 2) then Say('ERR the board has ' + IntToStr(LS.SignalLayerCount) + ' copper layers; taking layers out is not done by this tool');
        StackWalk(LS);
        Exit;
    end;
    if (Count <> '4') then
    begin
        Say('ERR a stack of ' + Count + ' layers is not supported (2 or 4)');
        Exit;
    end;
    if (LS.SignalLayerCount = 4) then
    begin
        Log('stack already has 4 layers');
        StackWalk(LS);
        Exit;
    end;
    if (LS.SignalLayerCount <> 2) then
    begin
        Say('ERR the board has ' + IntToStr(LS.SignalLayerCount) + ' copper layers; only a 2 layer board gets its inner layers added');
        Exit;
    end;
    Top := LS.LayerObject_V7[eTopLayer];
    Bot := LS.LayerObject_V7[eBottomLayer];
    if (Top = nil) or (Bot = nil) then
    begin
        Say('ERR the board has no top or bottom layer in its stack');
        Exit;
    end;
    Log('stack step: top and bottom found');
    { ALL the checks come before the first change to the stack. The board is known to have exactly 2 signal layers here (any other
      count was refused above), and a board has at most 32 (top, bottom, 30 mid layers), so there is room for the two inner layers.
      The first inner layer is fetched now (FirstAvailableSignalLayer names it without changing anything). The second can be fetched
      only once the first is in (it then names another layer), so its nil check below is the one thing not known in advance. }
    M1 := LS.FirstAvailableSignalLayer;
    if (M1 = nil) then
    begin
        Say('ERR the stack has no free signal layer for the first inner layer; nothing was changed');
        Exit;
    end;
    Log('stack step: first inner layer ' + M1.Name);
    R := LS.InsertInStackBelow(Top, M1);
    Log('stack step: first inner layer inserted');
    M2 := LS.FirstAvailableSignalLayer;
    if (M2 = nil) then
    begin
        { not expected after the capacity check above; the first layer is in the open board and nothing is saved after an ERR }
        Say('ERR the stack has no free signal layer for the second inner layer (the first inner layer was already inserted in the open board)');
        Exit;
    end;
    Log('stack step: second inner layer ' + M2.Name);
    R := LS.InsertInStackBelow(M1, M2);
    Log('stack step: second inner layer inserted');
    StackWalk(LS);
end;

procedure DispatchStep(Line: String);
var
    Cmd : String;
begin
    Cmd := Field(Line, 0);
    Log('> ' + Cmd);
    if (Cmd = 'PROJECT') then OpenProject(Field(Line, 1))
    else if (Cmd = 'SCH') then NewDocument('SCH', Field(Line, 1))
    else if (Cmd = 'PCB') then NewDocument('PCB', Field(Line, 1))
    else if (Cmd = 'SAVEPRJ') then SaveByPath(Field(Line, 1))
    else if (Cmd = 'SAVE') then
    begin
        if (Length(Field(Line, 1)) >= 7) and (UpperCase(Copy(Field(Line, 1), Length(Field(Line, 1)) - 6, 7)) = '.SCHDOC') then
            SaveAndRefreshSch(Field(Line, 1))
        else
            SaveByPath(Field(Line, 1));
    end
    else if (Cmd = 'CLEAR') then ClearFrames(Field(Line, 1))
    else if (Cmd = 'PARAM') then SetParam(Field(Line, 1), Field(Line, 2), Field(Line, 3))
    else if (Cmd = 'TITLEBLOCK') then TitleBlock(Field(Line, 1))
    else if (Cmd = 'FRAME') then
        AddFrame(Field(Line, 1), StrToInt(Field(Line, 2)), StrToInt(Field(Line, 3)),
                 StrToInt(Field(Line, 4)), StrToInt(Field(Line, 5)),
                 StringReplace(Field(Line, 6), '\n', #13#10, REPLACEALL))
    else if (Cmd = 'RULE') then ApplyRule(Line)
    else if (Cmd = 'RULESIN') then RulesIn(Field(Line, 1))
    else if (Cmd = 'MASKSYNC') then MaskSync(Field(Line, 1))
    else if (Cmd = 'ADDDOC') then AddDocument(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'OUTJOB') then RunOutJob(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4))
    else if (Cmd = 'UNMARK') then Unmark(Field(Line, 1))
    else if (Cmd = 'LIBRELEASE') then LibRelease(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'LIBCLOSE') then LibClose(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4))
    else if (Cmd = 'FPBATCH') then LibFootprintsBatch(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'FPREMOVE') then LibFootprintRemove(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'SYMBATCH') then LibSymbolsBatch(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'SYMREMOVE') then LibSymbolRemove(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'SYMLINK') then LibLinkFootprints(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'SYMPROPS') then LibSetProps(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'SYMPARAMS') then LibSetParams(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'HIDEPINS') then LibHidePinNames(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'ATTACH3D') then LibAttach3D(Field(Line, 1))
    else if (Cmd = 'SAVELIB') then SaveLib(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'COMPILE') then LibCompile(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'INSTALL') then LibInstall(Field(Line, 1))
    else if (Cmd = 'CHECKINST') then LibCheckInstalled(Field(Line, 1))
    else if (Cmd = 'FPINFO') then LibFootprintInfo(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'DRAWCHECK') then DrawCheck(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'REVERT') then CloseDocByPath(Field(Line, 1))
    else if (Cmd = 'REOPEN') then ReopenDoc(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'DRAWBEGIN') then DrawBegin(Field(Line, 1), Field(Line, 2), Field(Line, 3))
    else if (Cmd = 'PLACE') then
        PlacePart(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4), StrToInt(Field(Line, 5)),
                  StrToInt(Field(Line, 6)), StrToInt(Field(Line, 7)), Field(Line, 8), Field(Line, 9), Field(Line, 10), Field(Line, 11))
    else if (Cmd = 'WIRE') then
        DrawWire(Field(Line, 1), StrToInt(Field(Line, 2)), StrToInt(Field(Line, 3)), StrToInt(Field(Line, 4)), StrToInt(Field(Line, 5)))
    else if (Cmd = 'NETLABEL') then
        DrawNetLabel(Field(Line, 1), StrToInt(Field(Line, 2)), StrToInt(Field(Line, 3)), StrToInt(Field(Line, 4)), Field(Line, 5))
    else if (Cmd = 'POWER') then
        DrawPower(Field(Line, 1), StrToInt(Field(Line, 2)), StrToInt(Field(Line, 3)), StrToInt(Field(Line, 4)),
                  StrToInt(Field(Line, 5)), Field(Line, 6))
    else if (Cmd = 'NOERC') then DrawNoErc(Field(Line, 1), StrToInt(Field(Line, 2)), StrToInt(Field(Line, 3)))
    else if (Cmd = 'PCBCHECK') then PcbCheck(Field(Line, 1), Field(Line, 2), Field(Line, 3))
    else if (Cmd = 'ROUTEBEGIN') then PcbRouteBegin(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'TRACK') then
        PcbTrack(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4), Field(Line, 5), Field(Line, 6), Field(Line, 7), Field(Line, 8))
    else if (Cmd = 'VIA') then PcbVia(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4), Field(Line, 5), Field(Line, 6))
    else if (Cmd = 'POLY') then PcbPoly(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4), Field(Line, 5), Field(Line, 6), Field(Line, 7))
    else if (Cmd = 'CUTOUT') then PcbCutout(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4), Field(Line, 5), Field(Line, 6))
    else if (Cmd = 'POLYDEL') then PcbPolyDelete(Field(Line, 1))
    else if (Cmd = 'REPOUR') then PcbRepour(Field(Line, 1))
    else if (Cmd = 'SITUS') then PcbSitus(Field(Line, 1), Field(Line, 2), Field(Line, 3))
    else if (Cmd = 'TRACKDEL') then PcbTrackDelete(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4), Field(Line, 5), Field(Line, 6), Field(Line, 7))
    else if (Cmd = 'VIADEL') then PcbViaDelete(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4))
    else if (Cmd = 'PCBBEGIN') then PcbBegin(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'OUTLINE') then PcbOutline(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4), Field(Line, 5))
    else if (Cmd = 'OUTLINERESIZE') then PcbOutlineResize(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4), Field(Line, 5), Field(Line, 6))
    else if (Cmd = 'OUTLINEDRAW') then PcbOutlineDraw(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4), Field(Line, 5), Field(Line, 6))
    else if (Cmd = 'PLACEFP') then
        PcbPlace(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4), Field(Line, 5), Field(Line, 6), Field(Line, 7), Field(Line, 8),
                 Field(Line, 9), Field(Line, 10), Field(Line, 11), Field(Line, 12), Field(Line, 13), Field(Line, 14), Field(Line, 15), Field(Line, 16))
    else if (Cmd = 'PCBEXTENT') then PcbExtent(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'PADNET') then PcbPadNet(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4))
    else if (Cmd = 'PCBSAVE') then
    begin
        AnalyzeTouched;
        SaveByPath(Field(Line, 1));
    end
    else if (Cmd = 'DRC') then PcbDrc(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'DOCSTATE') then DocState(Field(Line, 1))
    else if (Cmd = 'FOCUSDOC') then FocusDoc(Field(Line, 1))
    else if (Cmd = 'STACK') then PcbStack(Field(Line, 1), Field(Line, 2))
    else if (Cmd = 'STACKINFO') then PcbStackInfo(Field(Line, 1))
    else if (Cmd = 'STACKDIEL') then PcbStackDiel(Field(Line, 1))
    else if (Cmd = 'PING') then Log('ping')
    else Say('ERR unknown command ' + Cmd);
end;

procedure Dispatch(Line: String);
var
    Cmd : String;
    Was : Integer;
    D   : IDispatch;
begin
    Cmd := Field(Line, 0);
    Was := 0;
    { a read-only step must leave the document as it found it: the batch DRC and the read-backs can mark an unchanged document modified }
    if (Cmd = 'DRC') or (Cmd = 'STACKINFO') or (Cmd = 'STACKDIEL') or (Cmd = 'PCBEXTENT') or (Cmd = 'PCBCHECK') or (Cmd = 'FPINFO') or (Cmd = 'DRAWCHECK') or (Cmd = 'RULESIN') then Was := DocDirty(Field(Line, 1)) + 1;
    DispatchStep(Line);
    if (Was = 1) and (not Failed) then
    begin
        D := OpenDocOf(Field(Line, 1));
        if (D <> nil) then
            if (IntToStr(D.Modified) <> '0') then
            begin
                D.SetModified(False);
                Log('cleared the modified mark a read-only ' + Cmd + ' left');
            end;
    end;
end;

{ A script that stopped in the debugger can leave its own script project focused, and project-level calls then act on it. The last
  design project is remembered, and brought back to the front only when a script project is the focused one.
  Ported from altium-mcp (MIT), server/AltiumScript/Altium_API.pas EnsureDesignProjectFocused, commit c0f86da. }
function IsDesignProject(P: IProject): Boolean;
begin
    Result := False;
    if (P <> nil) then Result := (UpperCase(ExtractFileExt(P.DM_ProjectFullPath)) = '.PRJPCB');
end;

procedure EnsureDesignProjectFocused;
var
    Project, Candidate : IProject;
    Doc                : IDocument;
    ServerDoc          : IServerDocument;
    LastPath           : String;
    Store              : TStringList;
    P, i               : Integer;
    Shown              : Boolean;
begin
    if (GetWorkspace = nil) then Exit;
    Project := GetWorkspace.DM_FocusedProject;
    if (Project = nil) then Exit;
    Store := TStringList.Create;
    try
        if IsDesignProject(Project) then
        begin
            Store.Add(Project.DM_ProjectFullPath);
            SaveRetry(Store, Dir + 'last_project.txt');
        end
        else if (UpperCase(ExtractFileExt(Project.DM_ProjectFullPath)) = '.PRJSCR') then
        begin
            LastPath := '';
            if FileExists(Dir + 'last_project.txt') then
            begin
                Store.LoadFromFile(Dir + 'last_project.txt');
                if (Store.Count > 0) then LastPath := UpperCase(Trim(Store[0]));
            end;
            { the remembered project if it is still open, else the first design project }
            Candidate := nil;
            for P := 0 to GetWorkspace.DM_ProjectCount - 1 do
            begin
                Project := GetWorkspace.DM_Projects(P);
                if IsDesignProject(Project) then
                    if (Candidate = nil) or (UpperCase(Project.DM_ProjectFullPath) = LastPath) then Candidate := Project;
            end;
            { showing one of its already open documents makes it the focused project; nothing is opened for this }
            Shown := False;
            if (Candidate <> nil) then
                for i := 0 to Candidate.DM_LogicalDocumentCount - 1 do
                    if (not Shown) then
                    begin
                        Doc := Candidate.DM_LogicalDocuments(i);
                        ServerDoc := OpenDocOf(Doc.DM_FullPath);
                        if (ServerDoc <> nil) then
                        begin
                            Client.ShowDocument(ServerDoc);
                            Shown := True;
                            Log('refocused ' + Candidate.DM_ProjectFullPath);
                        end;
                    end;
        end;
    finally
        Store.Free;
    end;
end;

procedure Run;
var
    Req : TStringList;
    i   : Integer;
begin
    Dir := 'C:\Users\Public\pcb-advisor-bridge\';
    { a request that is not there (consumed by the run that started first) is nothing to do: no error, so no debugger pause }
    if (not FileExists(Dir + 'request.txt')) then Exit;
    LogLines := TStringList.Create;
    Resp := TStringList.Create;
    Touched := TStringList.Create;      { the nets given copper; made per run: an unassigned global is not nil here }
    Req := TStringList.Create;
    try
        Req.LoadFromFile(Dir + 'request.txt');
        DeleteFile(Dir + 'request.txt');
        Token := '';
        if (Req.Count > 0) then
            if (Field(Req[0], 0) = 'TOKEN') then
            begin
                Token := Trim(Field(Req[0], 1));
                Req.Delete(0);
            end;
        Say('START');
        Flag(FlagName('start'));
        Failed := False;
        i := 0;
        try
            EnsureDesignProjectFocused;
            while (i < Req.Count) and (not Failed) do      { a refused step ends the run: later steps would work on its mess }
            begin
                if (Trim(Req[i]) <> '') then
                begin
                    Dispatch(Req[i]);
                    if (not Failed) then Say('OK ' + IntToStr(i));
                end;
                i := i + 1;
            end;
            if (not Failed) then AnalyzeTouched;
        except
            { the debugger still stops first on most errors; what reaches here is reported with Altium's own text instead of silence }
            Say('ERR script exception at step ' + IntToStr(i) + ': ' + ExceptionMessage);
        end;
        if (not Failed) then Say('DONE');
        Flag(FlagName('end'));
    finally
        Req.Free;
    end;
end;
