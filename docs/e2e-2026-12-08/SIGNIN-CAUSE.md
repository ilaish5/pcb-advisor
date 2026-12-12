# Does anything of ours open Altium's Sign In window? (batch K, K5)

Question from the live run 12/12 (batch J): Sign In opened about 40-60 s into almost every run, also without an Altium restart.
Method: read every call our bridge and script make into Altium. No live trial was possible in this session (no Altium); the part below
"What I could not settle" says what a live test must decide.

## Finding

**No call of ours reaches an Altium 365 / workspace / vault / part-search / manufacturer-part-search / server-connection API.** Searched
`scripts/altium/bridge/AdvisorBridge.pas`, `scripts/altium/*.py` and `scripts/*.py` for Altium 365, workspace URL, vault, part catalog,
manufacturer part search, server connection, Components panel, library server. The only hits are the words in comments and our own BOM
columns (`bom_import.py:38`, `library.py:287`, `check_availability.py:187` read supplier data from LCSC, never from Altium), and the empty
`VaultGUID=` / `VaultHRID=` / `IncludeVaultData=False` lines of the OutJob we write (`scripts/outjob.py:38,43,100,224,229`): a file
template, no call.

What our scripts DO use of Altium's shared services (none of these is documented to need an Altium account, none was removed):

| Where | What | Why it is not the suspect |
|---|---|---|
| `AdvisorBridge.pas:198` `RunProcess('WorkspaceManager:OpenObject')` (open our `.PrjPcb`) | opens a local project file | local file; the project has no workspace link (our `.PrjPcb` is `[Design] Version=1.0`, `bridge.py:87`, `5448`) |
| `AdvisorBridge.pas:223` `DM_CreateNewDocument`, `:1823` `DM_OpenProject` | a local document / project | local |
| `AdvisorBridge.pas:1853`, `:1867` `IntegratedLibraryManager.InstallLibrary` | installs our compiled IntLib in the local library list | local library list; only on a library build, not on Check board / Place |
| `AdvisorBridge.pas:249, 391, 704, 848, 868` `Client.OpenDocument` | opens a SchDoc / PcbDoc / library file | local files |

The one thing every run does that is not a script call is **starting a new `X2.EXE` process per step**:
`bridge.py:1543` (`X2.EXE -RScriptingSystem:RunScript(...)`) for each `_run_commands`, and `bridge.py:736` (`-REditScript:...`) for each
release / stop. A warm launch hands its request to the running Altium and exits, but the new process is a full start of the application
until it does, and Altium's own start-up (licence / account check) is the likeliest place for a sign-in prompt to come from. A Place run
launches 5-8 scripts (check, place, save, verify), a Check board run 2-3, which fits "Sign In opened during nearly every run". This is an
inference from the code and the live timings, not something shown by a trial.

## Guard / removal

Nothing was removed: no call of ours is both suspect and unneeded. Changing the launch (one long-lived script that polls the request
file instead of one `X2.EXE` launch per step) is a design change with its own risk, not a guard, and is not done here.

## What I could not settle (a live check for the owner)

1. With Altium signed out, run `X2.EXE -RScriptingSystem:RunScript(...)` for a PING alone, ten times a minute apart: does Sign In open
   after a launch although no document is touched? If yes, the launch is the trigger and the fix is the single-launch design above.
2. With Altium left idle (no launch of ours) for 5 minutes: if Sign In opens by itself, it is Altium's own token refresh and nothing of
   ours is involved; the app's wait (J1, K1) and the one-time "work offline" advice are then the whole answer.
3. Altium's own setting (Preferences > Data Management > Servers / Altium account, "Work offline") stops the prompt for good; the app
   already tells the student that after two Sign In episodes.


## Conclusion from the live check (batch K, 12 Dec 2026)

Both live checks were run; the answer is: **Sign In is Altium's own, nothing of ours triggers it.**
1. Altium started alone (server stopped, plain `X2.EXE`, no script, no app action): the main window came at +25 s (08:28:22) and Sign In opened by itself at +30 s (08:28:27). So a launch of ours is not the trigger.
2. After each close, Sign In reopened about 2 minutes later (1:59 to 2:03, five times: closed 08:33:55 -> 08:35:55, 08:38:40 -> 08:40:39, 08:41:29 -> 08:43:32, 08:44:13 -> 08:46:16, 08:46:26 -> 08:48:27), also with the app idle and during a run. It is a retry timer of Altium's own sign-in prompt.

The guess in this file ("a new X2.EXE per step is the likeliest trigger") is wrong: the single-launch design is not needed for this. What stays: the app's wait on Sign In (K1) and the one-time "work offline" advice (Altium: Preferences > Data Management > Servers / Altium account). Because the cycle is 2 minutes, a run longer than about 2 minutes always meets Sign In once; a short run often misses it.
