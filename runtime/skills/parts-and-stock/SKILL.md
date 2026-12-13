---
name: parts-and-stock
description: Checks BOM lines against JLC: stock, price at quantity, Basic/Extended, cost per board, risk flags, in-stock alternatives. Use when the student adds or changes a part or asks "is it in stock", "how much does the BOM cost", "price quote", "Basic or Extended", "find an in-stock replacement", "is this part obsolete" (Hebrew - "יש במלאי?", "כמה עולה הלוח", "תמצא חלופה").
---

# Parts and stock

## When to use
- A BOM line is added, or its MPN or value is edited: the tool checks it in the background. Read `stock_check` of the line in
  CURRENT STATE: `missing` or `stale` (over 24 h) run the script; `checking` wait; `fresh` use the stored numbers with their time.
- The student asks for stock, price, cost per board, Basic/Extended, or a cheaper or in-stock alternative.
- Before the schematic is called done and before the BOM is exported.
- The student asks if a part is obsolete: answer only from JLC signals and say lifecycle is unknown.
- Not for: symbol, footprint or 3D files (`part-models`), or the pre-upload BOM/CPL check (`manufacturer-and-dfm`).

## Steps
1. List the BOM lines to check: only the lines the student changed, or all lines for a full check. Read the line as entered (MPN,
   value, package, quantity per board). Ask the board count if unknown; default to the student's planned quantity.
2. Run the stock check (Scripts) only for lines whose `stock_check` is `missing` or `stale`; a `fresh` one already has a script
   result with its `checked_at`. Never give stock or price from memory, and never delay the answer for a check that is `checking`.
3. For each line, confirm the JLC hit is the SAME part: model name equals the MPN as entered (`exact`), and the package matches.
   A search hit that is a sibling (other suffix, other package, other maker) is not a match: mark the line "no exact match".
4. Read the type: Basic (no fee), Preferred Extended (no fee), Extended (fixed fee per part type). Count Extended types.
5. Compute cost per board = unit price at the quantity bought x quantity per board. Basic parts are bought exactly; others may have a
   minimum purchase. Add the feeder fee only for Extended types. Show the total and the Extended count.
6. Set the risk flag (see Pitfalls): out of stock, low stock (stock below need plus a margin), no exact match, Extended with a Basic
   option in the same package, high cost share, possible Standard-only assembly.
7. For each flagged line search alternatives: same package and electrical specs, in stock, preferably Basic. Compare the key
   specs against the datasheet of both parts before proposing. Give at most 2 alternatives per line with the reason.
8. Propose changes with `bom.propose` (reason + sources). Never change the BOM yourself; the student approves. Every line has `value` ("5.1k") and `role`
   ("CC1 pull-down"): the student sees those, not the MPN.
   Before proposing a part with a non-generated package (IC, connector, module), run `python <repo>/scripts/partlib.py model <LCSC code>`
   (EasyEDA symbol, footprint, 3D); prefer a part that has a model. Not checked: say so in the proposal note.
8a. Needed parts, proposed in the first parts turn as cards (`role` starting "needed:", one line of why). The idea not naming them is
    no reason to skip a card or to ask first: the student rejects what they do not want. What the idea needs, and one card per part:
    - an MCU: a programming header (SWD, UPDI or UART, from its datasheet), not when the MCU or module loads firmware over a USB port
      on this board (RP2040, ESP32-S3, STM32 DFU, a dev module);
    - a rechargeable cell (LiPo, Li-ion): a charger IC with its charge input connector, and cell protection (over-discharge, short);
      the why says a bare cell needs both and the student rejects them if the pack has its own; never ask INSTEAD of proposing;
    - a cell or a low-voltage battery rail: reverse-polarity protection as a P-FET (body diode toward the load), never a series diode
      ahead of an LDO or a charger (it blocks charging and eats the headroom); a polarized holder (coin cell, keyed AA holder) needs none;
      a power switch only when the idea says the board must be turned off;
    - every regulator on this board (not one inside a module): its input AND output cap, one card each: C1 "needed: U3 input cap",
      C2 "needed: U3 output cap"; values from the regulator's datasheet, else marked "(assumed)" (an AMS1117-type LDO needs more on the output);
    - a protection IC and its MOSFET are two cards, each with its own ref.
    - the passives each IC's datasheet makes mandatory, as value lines with refs for the full count: the two load caps of every crystal
      (from its load capacitance and the datasheet formula, "(assumed)" if not read), and the boot / reset strap resistors the datasheet or
      reference design requires (a BOOT0 pull-down, the NRST cap, and the like).
    This list adds to the usual per-IC decoupling, never replaces it. A USB-powered board with no cell gets only the header and the
    regulator caps from it. The "needed:" lines are value-only: the next parts turn searches JLC for them and the reply's Next says so.
9. For "Standard only" or any assembly-service question say what is known: the scripts do not return that field. Tell the student where
   to look on the JLC parts or BOM-upload page, and mark it "unknown until checked".
    A substitute always gets its reason in the card and the reply: what the original lacks (stock, price, type) and what is the same.
    Decoupling is per IC: when the student asked for caps "as the datasheets say", every IC on the BOM
    (the LDO's input and output caps too) has its caps from its own datasheet before you say the BOM
    is complete; list the ICs not yet checked.
10. If the JLC query fails, say so and store nothing. A line that was not checked must never look like "no stock".
11. Design vs ordering, by footprint. While designing, a line is fixed by value + package + pins. At ordering (action
    `order.check`) a line out of stock or short may take another MPN / LCSC code FREELY when the alternative has the
    same footprint and function (identical land pattern, and same pin names, or for a plain passive the same value, kind and ratings;
    its `match` is "same"): propose `bom.propose` with `changes`
    `{mpn, lcsc, manufacturer, footprint_lock}` and the reason "order-only swap: same footprint"; the library and the board
    stay as they are. Match "different" or "unknown" is a design change (library rebuild + PCB update): propose it without a
    `footprint_lock`, and say it changes the board. Never claim "same package" means the same footprint, and never call a
    part you found yourself (a search, a cache) "identical" or a drop-in: only a `match` "same" from order.check is.
    order.check says per line ok, swap_free, design_change or no_alternative. The server re-proves the footprint and the pin
    functions (or value and kind of a passive) and drops the lock otherwise; the student still approves.

## Scripts
- `python <repo>/scripts/skills/check_availability.py <project> [LINE ...]` - Searches JLC by MPN, returns stock, unit price at 10 pcs,
  LCSC code, model name, library type, package, datasheet URL, `exact`, and `checked_at`; writes the supply log.
- `python <repo>/scripts/jlc.py [search <kw> | part <mpn> | alternatives <kw> [pkg]]` - JLC client with disk cache. Searches parts, best MPN match,
  or in-stock alternatives with the same package.
- `python <repo>/scripts/skills/compare_prices.py <project>` - Cost per board from the stored checks (JLC row only); per line `line_cost` and `share_pct`.

## References
- `<repo>/docs/feasibility/README.md` - what the JLC endpoint returns (stock, library type, prices, datasheet link) and what it lacks.
- `<repo>/shared/reference/course/altium-education/unit2-schematics-libraries.en.md` - [15]-[19] and [22] choosing parts, MOQ, supply chain.
- `<repo>/shared/reference/jlc/assembly-capabilities.en.md` - Basic/Preferred/Extended fees (Economic vs Standard), Standard-only limits, sourcing channels.

## Pitfalls
- Stock changes daily. A number without its query time is worthless; stale numbers (earlier session) must be re-run before BOM export.
- A name search returns lookalikes: other suffix (tape vs tube, "A" version), other package, other maker. Check model, package and
  the datasheet ordering code. A different suffix can change behaviour; read what the suffix means before accepting it.
- Basic vs Extended is a cost decision. Each Extended type adds a fixed fee, so 10 Extended types are expensive on a 2-board run.
  If the same value exists as Basic in the same package, say so. A wanted value or color may exist only as Extended (for example some LED colors).
- Do not buy more capacity than the requirement needs. A large memory or a big module can cost many times a small one with the
  same pads. Re-read the requirement before accepting an expensive line.
- Modules (LGA, castellated), fine-pitch and odd parts may be assembled only in the Standard service, which is dearer and rules out
  the Economic one. The tool cannot see it: warn early, let the student confirm on the JLC page.
- Through-hole connectors and terminals often are not stocked for assembly; flag every THT line.
- "Obsolete": JLC has no lifecycle field. Stock 0, low stock or "cannot buy" are signals only; a dead part with stock is not caught.
  Say that lifecycle is unknown, never "active".
- Low stock: flag when stock is below the need for all boards plus a margin (use need + 10 as the minimum margin), not only at 0.
- A suffix chosen for a corner case (for example a variant with a different reset or watchdog behaviour): check whether the circuit
  can reach that case before paying for or avoiding the variant.
- Put the LCSC code in the part description/BOM; a line without it fails the JLC BOM matching later.

## Output
- The BOM page shows stock, price and type for every line: do not repeat that table in the chat. Lead with one line: the
  cost per board, how many boards, and how many lines need a decision.
- Then only the lines that need the student (no stock, low stock, Extended fee, Standard-only unknown, an alternative
  worth taking), one line each or a table `Line | Problem | Alternative (LCSC, reason)` for four or more. A first BOM
  proposal may list every line once, as `Part | Value / MPN | Price`, since the student has not seen it yet.
- Cite the data once: `{{src:JLC query "<keyword>" <ISO time>}}`, or the supply-log entry with its `checked_at`.
- Lines that are fine: one line with the count. Student's language; part names stay in English.
