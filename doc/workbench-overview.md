# How IAIEP will work with the CAD/Simulation Workbench design – a plain-language overview

**Status: adopted by [ADR-0028](adr/0028-workbench-design-and-acceptance.md); slices 1 and 2 are built ([ADR-0029](adr/0029-revisions-and-change-requests.md)), with connected changes ([ADR-0030](adr/0030-connected-changes-and-impact.md), [ADR-0031](adr/0031-robust-connected-changes.md)).** This page explains how the platform works with the ideas of [mechanical_ai_engineering_platform_spec.md](mechanical_ai_engineering_platform_spec.md) adopted for the CAD and simulation part of IAIEP. That document is a design input; the governing document stays [IAIEP_System_Description_v4.0.md](IAIEP_System_Description_v4.0.md) (ADR-0008). In the code and the ADR, rule packs are called **acceptance rule sets**. The general overview is [system-overview.md](system-overview.md).

Colours: **green** exists today (on test data), **blue** is the next slice, **grey** comes later.

## 1. What changes, in one picture

The platform does not start again. The parts that already work (records, design rules, general building blocks, the FreeCAD worker, automatic checks) stay. The workbench design adds three things around them: **change control with revisions**, **rule packs that check a design against versioned rules**, and **simulation**.

```mermaid
flowchart TB
    engineer(("👷 Engineer<br/>decides and approves"))
    ai["🤖 AI assistant<br/>reads, asks, proposes"]:::done

    subgraph keep["What we keep"]
        direction TB
        record[("🧠 Knowledge record (EKM)<br/>parameters with units and sources")]:::done
        basis["📘 Design basis<br/>values we design WITH<br/>e.g. bend factor, material"]:::done
        rules["📐 Design rules as data<br/>work out the remaining sizes"]:::done
        blocks["🧩 General building blocks<br/>plates, bent plates, holes, beams"]:::done
        worker["🖥️ FreeCAD worker<br/>3D model, STEP, flat patterns, drawings"]:::done
    end

    subgraph add["What the workbench design adds"]
        direction TB
        change["📝 Change requests<br/>'set thickness to 10 mm'<br/>checked before anything changes"]:::done
        revisions[("🗄️ Revision store<br/>every approved version kept,<br/>never overwritten")]:::done
        packs["📏 Rule packs<br/>rules we check AGAINST<br/>versioned, with test cases"]:::done
        verdicts["⚖️ Rule checker<br/>pass · fail · inconclusive ·<br/>not applicable · not run"]:::done
        fea["🔬 Simulation worker<br/>CalculiX (strength), later OpenFOAM (flow)"]:::new
    end

    engineer -- "asks for a part or a change" --> ai
    ai -- "proposes" --> change
    change --> record
    basis --> rules
    record --> rules --> blocks --> worker
    worker -- "measured geometry" --> verdicts
    fea -- "stresses, deflection" --> verdicts
    packs --> verdicts
    verdicts -- "report" --> engineer
    engineer -- "approves" --> revisions
    record --> revisions

    classDef done fill:#d4edda,stroke:#2e7d32,color:#000
    classDef new fill:#d6e9f8,stroke:#1565c0,color:#000
    classDef later fill:#eeeeee,stroke:#9e9e9e,color:#555,stroke-dasharray: 4 3
```

The rule of the house does not change: **AI suggests, software calculates and checks, people decide.**

## 2. Two kinds of rules – do not mix them up

| | Design basis (exists) | Rule pack (new) |
|:---|:---|:---|
| Question it answers | "What value do we design with?" | "Is this design acceptable?" |
| Example | Bend factor K = 0.33 | Hole centre to edge ≥ 2.1 × hole diameter |
| Result | A number used to build the part | A verdict: pass, fail, inconclusive, … |
| Changes | A company file replaces the default | A new version of the pack; the project pins which version applies |

## 3. The first test: a simple bracket from request to approved revision

The first worked example is a small steel **L-bracket**: one bent plate with two groups of holes. It needs no new geometry code; the existing building blocks already make bent plates with holes.

```mermaid
flowchart LR
    subgraph s1["① Describe"]
        direction TB
        ask["👷 'A steel bracket,<br/>8 mm plate, 4 holes'"]:::done
        rec[("🧠 Bracket record<br/>every value with<br/>unit and source")]:::done
        ask --> rec
    end
    subgraph s2["② Build"]
        direction TB
        build["🖥️ FreeCAD builds the<br/>3D model, STEP, flat pattern"]:::done
        facts["📏 Geometry facts of the built plate<br/>thickness, edge distances,<br/>hole spacing, bend radius"]:::done
        build --> facts
    end
    subgraph s3["③ Check"]
        direction TB
        geo["⚖️ Geometry rules<br/>TEST-GEO@2.0"]:::done
        str["⚖️ Strength rules<br/>TEST-STR@1.0<br/>(inconclusive until simulation)"]:::later
        geo --> str
    end
    subgraph s4["④ Decide"]
        direction TB
        review["👷 Engineer reviews<br/>verdicts and model"]:::done
        rev[("🗄️ Revision 1<br/>approved")]:::done
        review --> rev
    end
    rec --> build
    facts --> geo
    str --> review

    classDef done fill:#d4edda,stroke:#2e7d32,color:#000
    classDef new fill:#d6e9f8,stroke:#1565c0,color:#000
    classDef later fill:#eeeeee,stroke:#9e9e9e,color:#555,stroke-dasharray: 4 3
```

Until the simulation worker exists, the strength rules come out **inconclusive**, not passed: there is no converged result to check.

## 4. Changing a design: the change request

Nobody edits the approved model directly, not the AI and not the engineer. A change is a written request that is tried on a copy first.

```mermaid
sequenceDiagram
    actor E as 👷 Engineer
    participant A as 🤖 AI assistant
    participant C as 📝 Change requests
    participant W as 🖥️ FreeCAD worker
    participant R as ⚖️ Rule checker
    participant S as 🗄️ Revision store

    E->>A: "Make the bracket 10 mm thick"
    A->>C: set plate_thickness = 10 mm<br/>(based on revision 1)
    C->>S: Is revision 1 still the latest?
    alt someone changed it in the meantime
        S-->>C: No, revision 2 exists
        C-->>A: Rejected: refresh and propose again
    else revision 1 is current
        S-->>C: Yes
        C->>W: Build a working copy with 10 mm
        W-->>R: Measured geometry of the copy
        R-->>E: Report: what changed + verdicts
        alt engineer approves
            E->>S: Approve
            S-->>E: Revision 2 saved, revision 1 kept
        else engineer rejects or a check failed
            E->>C: Reject
            C-->>E: Working copy discarded, revision 1 unchanged
        end
    end
```

In practice (the person approving must be an engineer with approval rights in the organisation file; an AI agent may propose but never approve):

```bash
uv run iaiep-change baseline domains/esp/examples/bracket_synthetic.toml --store out/revisions --by engineering_owner
uv run iaiep-change propose my-change.toml --store out/revisions      # report: what changed, verdicts
uv run iaiep-change approve CHANGE_ID --store out/revisions --by engineering_owner
```

Three promises follow from this:

- **A failed change never damages the approved design.** It only ever touched a copy.
- **Old versions stay.** Revision 1 can always be rebuilt and compared.
- **No stale changes.** A proposal made against an old revision is refused, not merged blindly.

## 4b. Connected parts: one change leads to another

Parts are connected through interfaces: the bracket's holes must fit the screws, the screws must fit the nuts, the
washers and the support plate's holes, and the screws must be long enough for everything they clamp. When one part
changes, the platform shows which connected parts must change too, and which may be affected further along the chain
([ADR-0030](adr/0030-connected-changes-and-impact.md)). The engineer adds the follow-on changes to the same request
until everything fits; only then can it be approved, as one new revision of all parts.

```mermaid
flowchart LR
    s1["① Bracket holes<br/>11 → 13 mm"]:::step
    s2["② Screws<br/>M10 → M12"]:::step
    s3["③ Nuts, washers,<br/>plate holes for M12"]:::step
    s4["④ Screws longer<br/>(nut and washer thicker)"]:::step
    s5["⑤ Bracket holes move<br/>(too near the edge)"]:::step
    s6["⑥ Plate holes move<br/>with them"]:::step
    ok(["✅ Everything fits:<br/>approved as revision 2<br/>of all five parts"]):::done
    s1 -- "breaks: bracket ↔ screws" --> s2
    s2 -- "breaks: screws ↔ nuts, washers, plate" --> s3
    s3 -- "breaks: screw length" --> s4
    s4 -- "bracket's own rule:<br/>edge distance" --> s5
    s5 -- "breaks: holes line up" --> s6
    s6 --> ok
    classDef step fill:#fff3cd,stroke:#b8860b,color:#000
    classDef done fill:#d4edda,stroke:#2e7d32,color:#000
```

At every arrow the platform says, in the report: *this interface broke; change at least one of these values; these
parts may be affected next.* When a part's own rule fails (step ⑤: holes too near the edge), it also says which of
that part's values could fix it, and follows the chain from there (the plate's holes must then move too).

It also **suggests** the follow-on changes ([ADR-0031](adr/0031-robust-connected-changes.md)): from the engineer's
two decisions (13 mm holes at new positions) it proposes M12 × 40 screws, M12 nuts and washers from the catalogue,
and the plate's holes, as a ready change request. The engineer reviews it like any other: a smaller screw, a different
joint rule or a thinner plate may also be right, and nothing is applied without approval.

A part that belongs to an assembly can only be changed through the assembly, so these checks can never be skipped.

## 5. How one rule is checked

A rule pack is a data file, for example "hole centre to edge distance ≥ 2.1 × hole diameter, version 2.0". The checker walks through the same steps for every rule and stops at the first step that decides the verdict.

```mermaid
flowchart TB
    start(["Rule GEO-02<br/>edge distance ≥ 2.1 × hole diameter"])
    q1{"Does the rule apply?<br/>component type = bracket"}
    q0{"Is the component<br/>type known?"}
    q2{"Are all inputs there,<br/>from the right source,<br/>and up to date?"}
    q3{"Are the preconditions met?<br/>e.g. simulation converged"}
    q4{"Is the check true?<br/>within a tiny measuring tolerance"}

    na["⚪ not applicable"]:::na
    inc["🟡 inconclusive<br/>something is missing, typed in<br/>instead of measured, or out of date"]:::inc
    pass["🟢 pass"]:::pass
    fail["🔴 fail"]:::fail

    start --> q0
    q0 -- no --> inc
    q0 -- yes --> q1
    q1 -- no --> na
    q1 -- yes --> q2
    q2 -- no --> inc
    q2 -- yes --> q3
    q3 -- no --> inc
    q3 -- yes --> q4
    q4 -- yes --> pass
    q4 -- no --> fail

    classDef na fill:#f5f5f5,stroke:#9e9e9e,color:#000
    classDef inc fill:#fff3cd,stroke:#b8860b,color:#000
    classDef pass fill:#d4edda,stroke:#2e7d32,color:#000
    classDef fail fill:#f8d7da,stroke:#c62828,color:#000
```

What each part means in plain words:

- **"From the right source"**: each input is bound to where it must come from. The edge distance is *measured* on the 3D model and the safety factor comes from the *simulation*. A value someone typed in does not count, so a safety rule cannot be passed by typing a good number.
- **"Up to date"**: the measurement must belong to the design version being checked. A result from yesterday's model is not evidence for today's.
- **"Tiny measuring tolerance"**: CAD may measure 17.9999999 mm for an 18 mm edge. Each quantity has a small numerical tolerance for that. It is far too small to loosen a rule; loosening a rule is a waiver.
- **The result always names the rule and its version**, for example `TEST-GEO@2.0/GEO-02`, because the same rule ID can have different limits in different versions.
- **Not run** is used when a check was not performed at all, for example the drawing checks of a build without drawings.

## 6. Summing up a report

```mermaid
flowchart LR
    v["All verdicts<br/>of one design"]
    z{"Any rule<br/>applicable?"}
    e{"Any failed<br/>error rule?"}
    i{"Any error rule<br/>inconclusive or not run?"}
    w["⚠️ Failed warnings<br/>always listed in the summary"]

    nope["🟡 Overall inconclusive<br/>'no applicable rules' –<br/>never a clean pass"]:::inc
    f["🔴 Overall fail"]:::fail
    inc["🟡 Overall inconclusive"]:::inc
    p["🟢 Overall pass"]:::pass

    v --> z
    z -- no --> nope
    z -- yes --> e
    e -- yes --> f
    e -- no --> i
    i -- yes --> inc
    i -- no --> p
    v -.-> w

    classDef inc fill:#fff3cd,stroke:#b8860b,color:#000
    classDef pass fill:#d4edda,stroke:#2e7d32,color:#000
    classDef fail fill:#f8d7da,stroke:#c62828,color:#000
```

- A **failed warning** (for example "plate thickness is not a preferred size") does not fail the design, but it is always shown.
- **Approval of a criterion is separate from the verdict.** A rule with a placeholder limit can pass, and the report says the limit itself is not yet approved.
- **A waiver never turns fail into pass.** It is a separate, signed record next to the failed verdict: who approved it, why, for which rule version and design revision, and until when.

## 7. Where the rules come from, and who may see them

```mermaid
flowchart TB
    subgraph repo["In the repository (visible to the AI assistant)"]
        direction TB
        register["📚 Standards register<br/>which editions, licensed or not"]:::done
        test["📏 Fictional test rule packs<br/>clearly marked: invented, never<br/>for design or compliance"]:::done
        basis["📘 Design basis defaults<br/>all marked ASSUMED"]:::done
    end
    subgraph outside["Outside the AI's workspace"]
        direction TB
        licensed["🔒 Rule packs from licensed standards<br/>only after the licence is confirmed;<br/>never sent to a cloud model"]:::later
        company["🔒 Company design basis and<br/>company rule packs"]:::later
    end
    checker["⚖️ Rule checker"]:::done
    ai["🤖 AI assistant<br/>sees verdicts and clause<br/>references, not the rule text"]:::done

    test --> checker
    licensed --> checker
    company --> checker
    checker --> ai

    classDef done fill:#d4edda,stroke:#2e7d32,color:#000
    classDef new fill:#d6e9f8,stroke:#1565c0,color:#000
    classDef later fill:#eeeeee,stroke:#9e9e9e,color:#555,stroke-dasharray: 4 3
```

Each rule carries a **clause reference** (for example "clause 7.3.2") so a verdict can be traced to the standard without copying its text.

## 8. The order of work

```mermaid
flowchart LR
    s0["0 · ADR-0028: adopt the<br/>workbench design under v4"]:::done
    s1["1 · Bracket record,<br/>build and check by hand"]:::done
    s2["2 · Rule packs and checker<br/>with the test cases"]:::done
    s3["3 · Revisions and<br/>change requests"]:::done
    s4["4 · CalculiX: cantilever<br/>against the hand formula"]:::new
    s5["5 · Same approach on<br/>the ESP parts"]:::later
    s0 --> s1 --> s2 --> s3 --> s4 --> s5

    classDef done fill:#d4edda,stroke:#2e7d32,color:#000
    classDef new fill:#d6e9f8,stroke:#1565c0,color:#000
    classDef later fill:#eeeeee,stroke:#9e9e9e,color:#555,stroke-dasharray: 4 3
```

Each step ends with something that can be run and checked, not with documents only.
