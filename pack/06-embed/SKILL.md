# Mobile iframe input and restart checks

For a trusted build, load the archive's index from a nested web directory inside the target iframe. Record embed only after the first interactive frame renders. Mark first_input after an action changes game state inside the frame. A canvas that paints but never accepts a drag fails that check. Exercise replay or reset and then reload for restart. Confirm the loop can be played again. If storage is optional, repeat with persistence denied.

For phone, test a narrow portrait viewport with touch, then rotate. Try one drag that crosses a control. Check that the page does not intercept the gesture or cover the next button. Clearly label touch emulation versus device testing in a separate note. Record an untested feature as unknown. If any of these checks fail on this same archive, return FIX_RUNTIME, even with a clean static report.
