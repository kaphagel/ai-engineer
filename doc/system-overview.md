# How IAIEP works – a plain-language overview

This page explains the Industrial AI Engineering Platform (IAIEP) in plain language. The few technical names that cannot be avoided are explained in "Words used on this page" at the end. The full description is in [IAIEP_System_Description_v4.0.md](IAIEP_System_Description_v4.0.md); it is the only governing document. How the CAD and simulation part works with the workbench design (change requests, revisions, rule packs) is shown in [workbench-overview.md](workbench-overview.md); that design was adopted under the same governing document ([ADR-0028](adr/0028-workbench-design-and-acceptance.md)), not as a second plan.

Colours in the diagrams: **green** exists today (on test data), **yellow** is in progress, **grey** is the target design and not built yet.

## 1. The big idea: a virtual engineering company (target design)

A company that builds large industrial equipment (for example electrostatic precipitators, which remove dust from flue gas) has departments: process, mechanical, electrical, drafting, quality. IAIEP is meant to copy that organisation in software. AI "specialists" would do much of the routine work in each department, exact engineering software does the calculations and the drawing, and **human engineers stay in charge**: they decide, check and sign.

Today the organisation exists as data (departments, roles, who may approve what, project tasks), and the design, CAD and checking steps work on test data. The AI specialists working inside departments and the single shared knowledge store are still to be built.

```mermaid
flowchart LR
    customer["📄 Customer documents<br/>specifications, process data,<br/>old drawings"]
    subgraph company["IAIEP – the virtual engineering company"]
        direction TB
        intake["🔎 Intake<br/>AI reads the documents and lists<br/>what is known, missing or contradictory"]:::done
        departments["👥 Departments with AI specialists<br/>process · mechanical · electrical ·<br/>CAD · documentation"]:::planned
        knowledge[("🧠 Shared engineering knowledge<br/>one connected 'truth'<br/>about the equipment")]:::planned
        tools["🧮 Exact engineering software<br/>calculations · 3D CAD<br/>(simulation later)"]:::done
        check["✅ Independent checking<br/>by a different team than the designers"]:::planned
        intake --> departments
        departments <--> knowledge
        departments --> tools
        tools --> knowledge
        knowledge --> check
    end
    human(("👷 Human engineers<br/>decide and approve"))
    result["📦 Deliverables<br/>3D model, drawings,<br/>parts lists, reports"]:::done
    customer --> intake
    check --> human
    human -- "approved" --> result
    human -. "questions and decisions" .-> departments
    classDef done fill:#d4edda,stroke:#2e7d32,color:#000
    classDef planned fill:#eeeeee,stroke:#9e9e9e,color:#555,stroke-dasharray: 4 3
```

In this picture, green means the step works on test data today; the grey boxes are the target design.

Three rules hold everywhere:

| Rule | What it means in practice |
|:---|:---|
| **AI suggests, software calculates, people decide** | The AI reads, sorts and proposes. Numbers come from tested calculation software, never from the AI's "judgement". A person approves anything that matters. |
| **Nothing without a source** | Every value records where it came from: a page in a customer document, a design rule, a calculation, or a person's decision. |
| **Unknown is said out loud** | Missing or contradictory information is flagged as a question. It is never quietly guessed. |

## 2. How one piece of equipment gets designed

The first worked example is a **hopper**: the large steel funnel under the precipitator that collects the dust. This is the route a design takes, and most of it already works on test data.

```mermaid
flowchart LR
    subgraph s1["① Understand the request"]
        direction TB
        docs["📄 Customer documents"]:::done
        read["🤖 AI reads the documents<br/>and quotes every value it reports"]:::done
        verify["🔍 Software checks each quote:<br/>is the number really on that page?"]:::done
        meaning["👷 Engineer confirms what each<br/>critical value means: right gas stream,<br/>right load case, right equipment"]:::planned
        gaps["👷 Engineer answers the<br/>open questions"]:::done
        docs --> read --> verify --> meaning --> gaps
    end
    subgraph s2["② Design"]
        direction TB
        record[("🧠 Knowledge record<br/>every value with its source")]:::done
        rules["📐 Design rules (written as data)<br/>work out the remaining sizes"]:::done
        plan["🧩 General building blocks make a<br/>construction plan: plates, beams,<br/>stiffeners, doors"]:::done
        record --> rules --> plan
    end
    subgraph s3["③ Build and check"]
        direction TB
        cad["🖥️ CAD software (FreeCAD) builds<br/>3D model, drawing, cutting files"]:::done
        checks["✅ Automatic checks<br/>model vs. plan, parts list, rules"]:::done
        approve["👷 Engineer reviews<br/>and approves"]:::planned
        cad --> checks --> approve
    end
    gaps --> record
    plan --> cad
    classDef done fill:#d4edda,stroke:#2e7d32,color:#000
    classDef planned fill:#eeeeee,stroke:#9e9e9e,color:#555,stroke-dasharray: 4 3
```

Why it is built this way:

- **Invented values are checked for and flagged.** In tests the AI sometimes cited the wrong page or added a unit that was not in the document. The checking software caught every such case in our tests. That is evidence, not proof: whether it holds on real projects is one of the go/no-go measurements (section 5).
- **A correct quote can still mean the wrong thing.** The software confirms that a number is on the page, not that it is the number the design needs. A real temperature from the wrong gas stream, or a load meant for platforms applied to the roof, would pass the quote check; the second actually happened in a test, where the AI flagged it as a conflict. That is why an engineer confirms the meaning of every critical input before it is used (the grey step in ①).
- **The design rules are data, not program code.** "The wall must be at least this steep so dust slides down" is written in a rule file that an engineer can read and approve. Changing a rule does not need a programmer.
- **The building blocks are general.** The same blocks that build a hopper also built a casing wall with doors, without a single line of casing-specific code. New equipment should mostly need new rules and data, not new software.

## 3. Every part has an ID card

A finished hopper has about 200 steel parts. Each one gets three kinds of identification, like a person who has a passport number, a home address and a name. A fourth, the company's own plant code (KKS), will be kept next to them:

```mermaid
flowchart LR
    part["🔩 One steel plate of the hopper"]
    uuid["🛂 Permanent ID (like a passport number)<br/>d73d5259-c40c-…<br/>never changes, even if the part is renamed"]:::done
    desig["🏠 Reference designation (like an address)<br/>-HP1-SH1<br/>'hopper 1, shell 1'; draft codes in the style of<br/>an industry standard, not yet approved"]:::done
    name["🏷️ Name (for people)<br/>SideLeft-T1<br/>'left side wall, tier 1'"]:::done
    kks["🏭 Company plant code (KKS)<br/>the code the company and its customers<br/>already use for plant equipment"]:::planned
    part --- uuid
    part --- desig
    part --- name
    part -.- kks
    classDef done fill:#d4edda,stroke:#2e7d32,color:#000
    classDef planned fill:#eeeeee,stroke:#9e9e9e,color:#555,stroke-dasharray: 4 3
```

The permanent ID lets the platform answer questions such as "which drawings and calculations are affected if this plate changes?", even years later.

## 4. One model, several standard "languages" (partly built)

Different parts of the engineering world speak different standard languages. IAIEP uses three, each for what it is good at, and links them through the shared knowledge and the permanent IDs. The names are explained at the end of the page.

```mermaid
flowchart TB
    knowledge[("🧠 Shared engineering knowledge<br/>links everything by permanent ID<br/>(today: one record file per design)")]:::active
    sysml["📋 Requirements model<br/>What must the equipment do?<br/>requirements, functions, interfaces"]:::planned
    iec["🏷️ Designation standard<br/>What is it called and where is it?<br/>names and structures (draft codes)"]:::done
    ap242["📦 3D exchange format<br/>What does it look like?<br/>shape sent to other CAD systems"]:::done
    org["🏢 Organisation model<br/>Who does the work and who may approve?"]:::done
    sysml <--> knowledge
    iec <--> knowledge
    ap242 <--> knowledge
    org -. "assigns work and authority" .-> knowledge
    classDef done fill:#d4edda,stroke:#2e7d32,color:#000
    classDef active fill:#fff3cd,stroke:#b8860b,color:#000
    classDef planned fill:#eeeeee,stroke:#9e9e9e,color:#555,stroke-dasharray: 4 3
```

The requirements model was tested in step 0 but is not connected yet. The shared knowledge is today one record file per design; the single connected store comes in step 2.

## 5. Where the project stands

```mermaid
flowchart LR
    p0["0 · Check the<br/>standards and tools"]:::done
    p1["1 · Build the<br/>virtual organisation"]:::done
    cadnow["CAD drawing sets,<br/>brought forward from step 4"]:::active
    p2["2 · Build the shared<br/>engineering knowledge"]:::planned
    p3["3 · First complete<br/>precipitator pilot"]:::planned
    p4["4 · CAD and simulation<br/>strength and flow"]:::planned
    gate{"Go / no-go:<br/>is it good enough<br/>and worth it?"}:::planned
    p5["5 · Checking, approval<br/>and release"]:::planned
    p6["6 · More equipment<br/>types"]:::planned
    early["🧪 Early proof (done):<br/>hopper from documents to drawing<br/>on test data"]:::done
    p0 --> p1 --> p2 --> p3 --> p4 --> gate --> p5 --> p6
    p1 -.-> cadnow -. "feeds" .-> p4
    early -. "reused in" .-> p3
    early -. "reused in" .-> p4
    classDef done fill:#d4edda,stroke:#2e7d32,color:#000
    classDef active fill:#fff3cd,stroke:#b8860b,color:#000
    classDef planned fill:#eeeeee,stroke:#9e9e9e,color:#555,stroke-dasharray: 4 3
```

- **Done:** an early proof that a hopper can go from customer documents to a 3D model and drawing, on invented test data, with every value traceable.
- **Done (step 0):** the standards and tools were tested before building on them. The 3D exchange files can carry each part's permanent ID; requirements can be written, checked and read back in the requirements model; the shared knowledge will live in a database (PostgreSQL); the company's KKS plant codes will be kept next to the internal structure (decision records [ADR-0009](adr/0009-ap242-toolchain.md) to [ADR-0013](adr/0013-designation-policy-concept-prototype.md)).
- **Done (step 1):** the virtual organisation as data: departments, roles, who may do and approve what, project tasks and an audit trail ([ADR-0014](adr/0014-phase-1-organisational-foundation.md)). Only humans may hold approval rights.
- **In progress:** CAD work brought forward from step 4 at the product owner's request: drawing sets for the hopper and further precipitator parts (casing, nozzles, roof, structure, collecting plates), on test data.
- **Strength, not only flow:** for a hopper, strength under dust load and pressure matters at least as much as gas flow. A first strength check exists (wall stiffeners against the design pressure, [ADR-0021](adr/0021-calculation-services.md)); dust load, plates and buckling are still open.
- **Decision point:** after step 4, measured results on real past projects decide whether to continue. The questions include whether the drawings are good enough for the workshop, whether it saves at least half the engineering effort, and whether invented values stay at zero (Appendix B of the system description).

Nothing produced by the platform is used for fabrication until qualified engineers have approved the design rules and the release process; until then every drawing is stamped "DRAFT – NOT FOR FABRICATION".

## Words used on this page

| Word | Plain meaning |
|:---|:---|
| EKM (Engineering Knowledge Model) | The shared engineering knowledge: every part, value, source and link, held under permanent IDs. |
| EOM (Engineering Organisation Model) | The organisation as data: departments, roles, people and AI agents, and who may approve what. |
| SysML v2 | A standard language for writing down requirements, functions and interfaces so software can check them. The "requirements model" above. |
| IEC 81346 | An international standard for naming and structuring plant equipment. The "designation standard" above. |
| KKS | A plant coding system widely used in power plants; the company and its customers already use it. |
| AP242 (STEP) | A standard file format for exchanging 3D models between different CAD programs. The "3D exchange format" above. |
| ADR (decision record) | A short document recording one technical decision, why it was made and what follows from it. |
| PostgreSQL | A widely used database program. |
| FreeCAD | An open-source 3D CAD program that the platform drives automatically. |
