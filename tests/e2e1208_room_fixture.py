"""Frozen hand-made arrangement of the A54 MCU corner (tests/live_a54_fixture.py: a fine-pitch MCU, two crystals on one side, seven +3V3
caps, one of them with a BOM role): every part where the placer put it (placer of 2026-12, clearance 0.2 mm) except the caps C22 and C1,
which a hand move put on spots within DECAP_NEAR_MM of the supply pin the placer left them 3.3 / 3.5 mm from. Used by
tests/test_e2e1208_room.py to prove that the room exists."""

HAND_OUTLINE = [0, 0, 50, 50]
HAND_PLACES = [
    {"ref": "U1", "x": 25.0, "y": 25.0, "rot": 0, "label": [25.0, 30.2]},
    {"ref": "Y1", "x": 26.5, "y": 18.0, "rot": 0, "label": [26.395, 15.09]},
    {"ref": "Y2", "x": 21.0, "y": 18.0, "rot": 0, "label": [21.0, 15.9]},
    {"ref": "C24", "x": 19.25, "y": 29.0, "rot": 90, "label": [19.25, 30.95]},
    {"ref": "C7", "x": 30.75, "y": 28.25, "rot": 90, "label": [30.75, 30.2]},
    {"ref": "C8", "x": 19.25, "y": 21.25, "rot": 270, "label": [17.55, 21.25]},
    {"ref": "C9", "x": 19.25, "y": 24.5, "rot": 90, "label": [19.25, 26.45]},
    {"ref": "C14", "x": 22.25, "y": 31.75, "rot": 90, "label": [22.25, 34.1]},
    {"ref": "C22", "x": 27.075, "y": 30.75, "rot": 90, "label": [27.075, 32.7]},
    {"ref": "C1", "x": 30.325, "y": 25.0, "rot": 270, "label": [32.025, 25.0]},
]
