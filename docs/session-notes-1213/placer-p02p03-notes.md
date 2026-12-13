# Placer P02/P03 - findings (fix-placer-p02p03 branch)
Offline repro (planner only, real WinChk-1211 inputs, 4 holes + J1 left edge, 50x50): same findings as live, so the defect is in the planner (28.8 s before, 38.8 s after).
Before: C11 8.4, C19 10.1 mm from U1 pin 9; U6 7.6 mm from J1 pins; C3-C6 beyond the crystal; C17 6.1, C20 29.8 mm from J2.
After: C17/C20 and U6 clean. C11/C19 still far, C7 4.6 mm (was hidden: C8 and the C7-C9 range were dropped from the hints), load caps still beyond the crystal.
Why C11/C19 stay: pins 1-12 of that QFN are on one side with both crystals' oscillator pins; Y1 (3.6 mm), Y2, VBAT cap and two VDDA caps need ~40 mm2 within 3-5 mm of a 6 mm side. Even with both crystals removed the second VDDA cap (C19) finds no place within 3 mm. Not fixed.
J2 microSD VDD pad lies 4.3 mm inside its courtyard box: 5 mm pad-to-pad is geometrically impossible, so the limit now counts the pin depth (box edge), in plan and read-back alike.
Not reproduced: bridge place_on passes previous/poses/rules as intended; the previous-offset retry simply did not exist for connector caps and used the wrong pin for role caps.
