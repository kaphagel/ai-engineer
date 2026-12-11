# Joint markup: the reference hopper's joints (ADR-0034)

The ground truth the declared joints are scored against. Fill in a **local copy** under
`data/evaluation/` (git-ignored): it holds reference data and must never be committed or sent to a cloud model.
This template holds no reference data.

**Who:** the engineering owner (product owner, 10 Dec 2026). **Time:** a few hours.
**From:** the reference hopper's GA and its panel, bracing and support drawings (weld symbols, site-weld flags,
bolt lists, notes).

## How to fill it in

One row per kind of joint shown on the drawings, not per weld. Name the parts as the drawings do; the assistant
maps them to the model's elements and roles.

| # | Part (first side) | Joined to | Kind: weld / bolt / rests on / contact only | Shop or site | Every part, or only where they meet? | Shown where (drawing, view or detail, note) | Remarks |
|---|---|---|---|---|---|---|---|
| 1 | | | | | | | |

## Questions the model raised (answer them in the rows above or under Remarks)

1. **Strut end plates against tier beams and stiffeners** (the strut levels are at the tier joints): are the end
   plates welded to the tier beam, to the stiffeners beside them, to the panels only, or do they only touch?
2. **Corner support stubs:** they do not meet a top beam in the model. How are they joined: through the bracket
   plates, to the corner column, or is the model's stub position wrong?
3. **Stiffener ends at tier joints:** one stiffener touches the stiffener of the tier below. Is that a weld?
4. **Stiffeners over the tier and top beams:** welded to the beam, or only to the panel?
5. **Truss connection plates:** the drawings show site welds at the truss ends. Which welds are site welds (tubes to
   plate, web to plate), and is the plate shop-welded to the top panel?
6. **Doors and level indicators:** door frames welded or bolted into the opening? Level indicator nozzle pipe
   welded through the wall, instrument bolted to the flange?
7. **Corner column plates at the top edge** (ADR-0036): flush with the top beam, the corner cap plates reach a few
   millimetres below the wall plates' top edge and over the hopper's inside. Are they notched, packed, or a clash?
8. **The corner bracket's small bottom plate** (top end panel parts list, the one 10 mm plate the sections do not
   show): where is it, and what is it welded to? The same for the two smallest corner plates (one end has an extra
   one in the parts list).
9. **Truss plate through the side wall** (ADR-0036): is the slot in the wall plate shown on a drawing, and how is the
   wall stiffener on the column line joined where the truss plate passes it outside the wall (stopped, notched)?

## What the assistant does with it

Scores the declarations: how many marked-up joints are declared (recall), how many declared joints are marked up
(precision), and the contacts the drawings do not show as joints. Each difference becomes a declaration fix, a model
fix or a question back, and the pattern's joints get `approved` once the engineering owner agrees.
