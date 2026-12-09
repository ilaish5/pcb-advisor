## Video highlights
- S8-03-detected-4L-50x50 | JLC reads the system's Gerber zip: 4 layers, 50x50 mm, no errors.
- S8-05-price-8usd-5pcs | 5 bare boards quoted at $8.00, 3-4 day build.
- S8-07-assembly-on | Assembly switches on, but BOM/CPL upload waits behind "Save to cart".
- S8-08-jlc-top-render-zoom | JLC top render: every designator and part outline in place.

# Producer S8: JLCPCB upload, 9/12/2026

Tab: new tab in my group, Chrome "Browser 1", https://cart.jlcpcb.com/quote, signed out.
Uploaded: `producer-upload/Final-E2E-4L-R3_gerbers.zip` (45 KB).

## What JLC accepted
- Upload and parse went through with no error or warning message (S8-02, S8-03).
- JLC's message: "Detected 4 layer board of 50x50mm (1.969x1.969 inches)". Layers = 4 was set by JLC on its own; I changed nothing (S8-04).
  The 4-layer count can only come from the two inner Gerbers (G1/G2) in the zip, so JLC recognised them as copper layers.
- Size 50 x 50 mm matches the board outline (keep-out/mechanical outline taken as the board edge).
- Top and bottom renders (S8-03, S8-08, S8-09): outline, 4 corner holes H1/H2/..., silkscreen designators (U1, U2, U3, J1, J2, J3,
  Y1, Y2, SW1, SW2, D1, D2, C/R parts) and bottom traces and vias all show. The bottom has only a few traces and vias, as expected
  when the GND/PWR inner layers carry the planes. At JLC's small render size (about 220 px) I could not judge single mask dams.
- Defaults JLC kept: FR-4, qty 5, Industrial/Consumer, the rest at JLC defaults. I did not change any spec.

## DFM warnings and where they come from in the system
- **JLC showed no DFM warning on the quote page.** The signed-out quote page has no DFM check. JLC's DFM and layer-by-layer view
  sit in the "Gerber Viewer", and clicking it led to the JLC sign-in page (passport.jlcpcb.com). Per the rules I stopped there.
- So no warning can be mapped to an Altium rule, footprint, mask preset or placement in this run.
- **F-034 (J1 USB-C mask dams, 0.098 mm) is still unverified.** It must stay open: this run did not give the JLC DFM answer that
  F-034 was waiting for. It needs a signed-in JLC viewer (owner or student), or an offline DFM tool.
- The inner layers G1/G2 were not seen one by one either (the viewer is behind sign-in). Indirect evidence only: the 4-layer detection.

## Price (PCB only, 5 pcs, signed out, web price)
- **$8.00** (Special Offer $8.00, via covering $0, surface finish $0), build 3-4 days $0 (S8-05).
- Other build times: 3 days (PCBA only) $0, 2-3 days +$66.20. Desktop-app price $2.00. Shipping estimate UPS Express Saver (DDP) $25.08, 0.17 kg.
- My mistake, put right: one click hit the "2-3 days" option under JLC's overlapping price panel and the price showed $74.20 (S8-10).
  I set it back to 3-4 days at once. Nothing was saved or added to the cart.

## Assembly (PCBA)
- The "PCB Assembly" switch works signed out (S8-07). It shows PCBA type Economic/Standard, side, PCBA qty 5, tooling holes,
  parts placement confirmation, and parts selection (By Customer / By JLCPCB). The PCBA price lines show "-" until parts are given.
- **The quote page has no BOM/CPL upload.** JLC asks for BOM and CPL only after "SAVE TO CART" (it also needs the assembly terms box
  ticked). That is past the hard rule (no cart), so I did not upload `..._BOM_jlc.csv` / `..._cpl.csv`.
- So the parts match and the placement rotation of U1, J1, J2, Y1, D1, C2 were **not checked**. The J1 CPL offset (1.35 mm, C224 from S7)
  is also still open.

## What I could not see
1. JLC DFM results (the Gerber Viewer needs sign-in), so F-034 (J1 mask dams) is not closed.
2. The inner layers G1/G2 one by one (only the 4-layer count).
3. BOM parts match and the CPL placement preview/rotations (only after Save to cart).
4. Detail in JLC's small renders (mask dams, fine pitch).

Privacy: the sign-in page appeared with the browser's saved account filled in. I did not click it or save a screenshot of it, and went back.
Not done (hard rules): no sign-in, no cart, no order, no account change, terms box not ticked.

## Summary
1. JLC took the system's Gerber zip without errors: 4 layers, 50x50 mm detected, Layers = 4 set on its own.
2. Top and bottom renders look complete (outline, holes, silkscreen, bottom traces/vias). The inner layers count shows G1/G2 were read.
3. Price for 5 PCBs: $8.00 (3-4 days), shipping estimate $25.08.
4. DFM and the layer viewer are behind JLC sign-in, so this run saw no DFM warning and F-034 (J1 dams) stays open.
5. BOM/CPL upload comes only after "Save to cart", so the parts match and rotations (U1, J1, J2, Y1, D1, C2) were not checked.
6. To close F-034 and the CPL check, a signed-in person (owner or student) must open JLC's viewer and the PCBA step.
