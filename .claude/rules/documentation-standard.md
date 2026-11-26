# Documentation standard

## The one test

**Documentation exists to build understanding, not to record facts.** A document that is complete, accurate, and teaches nothing has failed.

The operational version of that is the **prediction test**:

> Take a situation the document never mentions. Can the reader now work out what the system would do?

If yes, the document handed over a model. If the reader can only repeat sentences back, it handed over an inventory.

Example. A section that lists the four jobs in a processing pipeline by name leaves the reader unable to answer "what happens to a file that fails at step three". A section that explains that each job records its outcome on one log row and hands the file to the next one, and that a file nobody can identify lands in the customer's error folder, lets the reader answer it immediately. Same facts. Only one of them is documentation.

Four questions apply to every section:

1. **Purpose.** Can I say in one sentence what this is for?
2. **New information.** Do I know something I could not have guessed from the heading alone?
3. **Prediction.** Can I work out a case the section never mentions?
4. **Deletion.** If this section vanished, what could the reader no longer do? If the answer is "nothing", it is decoration.

---

## The two readers

The document serves two people. Both have to be able to judge it, meaning point at a sentence and say "yes that is right" or "no that is wrong". A document neither of them can check is dead paper.

**The product owner.** Knows the product deeply: the customers, the domain vocabulary, why features exist, what ruins a customer's day. Does not read code and will not open the repository. Can confirm or deny anything phrased as behavior, workflow, or business consequence. Cannot confirm anything phrased as class names, framework mechanics, or file paths.

**The developer.** A competent engineer, new to this codebase. Reads code fluently, has no history here. Can confirm a statement once it points at something real and explains how the pieces connect. Has to leave the document able to change the system without breaking it.

Neither is stupid, and neither is a specialist in the other's field. Writing down to either one is its own failure.

---

## The required structure

The document carries a distinct **product owner section** and a distinct **developer section**. Blending both audiences into one undivided narrative is a structural failure, not a style choice.

Each section stands on its own. Someone must be able to read only their own section and leave with a correct mental model at their level.

**The product owner section delivers:** what the thing does, why it exists, what a person actually experiences, what happens when it goes wrong stated in business terms, and which decisions this supports. Code identifiers may appear in brackets for traceability, but never as the load bearing nouns of a sentence.

**The developer section delivers:** where the behavior lives, how the pieces connect into a flow, the rules and guarantees that must hold, the failure paths, and what breaks if you change it.

The two sections cover the same ground at different depths. **That overlap is correct and expected.** Repeating an idea for a different reader is not duplication and is never a defect.

---

## The failure catalogue

Twelve ways a document fails.

1. **Inventory prose.** A list of components, fields, or steps with nothing connecting them. The reader learns names, not behavior. This is the most common failure and usually the most damaging. *Fix: state the flow, and say why each part exists in it.*
2. **Mechanism without meaning.** Says what the code does, never what that means for a customer or the business. Fails the product owner. *Fix: add the consequence, for example "…so that a report nobody can identify still reaches someone who can fix it".*
3. **Meaning without anchor.** A behavior claim with nothing pointing at where it lives. Fails the developer, who can neither verify nor act on it. *Fix: name the component or file.*
4. **Undefined term on first use.** A term used before it is explained, or explained using another unexplained term. *Fix: define it in plain words, right where it first appears.*
5. **Jargon stacking.** Several specialist terms in one sentence. Reads like shorthand between engineers rather than communication. *Fix: one specialist term per sentence, the rest in plain words.*
6. **Buried lede.** The fact that matters most sits below three paragraphs of setup. *Fix: lead with it.*
7. **Rule without reason.** States that something must be done a certain way and never says why. The reader cannot judge whether their change is safe, so they either obey blindly or ignore it. *Fix: give the reason, ideally the incident behind it.*
8. **Happy path only.** No failure behavior, no edge case, no "and if it does not work". Leaves both readers unable to reason about the case they will actually meet. *Fix: document the failure path next to the success path.*
9. **Orphan detail.** A precise fact (a number, a timeout, a flag name) with no model to attach it to. The reader can neither use it nor remember it. *Fix: attach it to the behavior it governs, or cut it.*
10. **Wrong organising principle.** Structured around how the code is laid out instead of around what a reader arrives wanting to know. *Fix: organise by the reader's question.*
11. **Hidden actor.** Passive or abstract phrasing that erases who does the thing. "The file is processed" instead of "the queue worker reads the file". *Fix: name the actor.*
12. **Audience blending.** Product owner material and developer material interleaved, so neither reader gets a clean run at their own part. *Fix: apply the required structure above.*

---

## Wording

Prose has to be easy to read and hard to misread.

- **Prefer the common word.** "Use", not "utilise". "Start", not "initiate". "Send", not "transmit".
- **One idea per sentence.** When a sentence carries two pieces of new information, split it.
- **Define a term on first use**, in plain words, right where it appears.
- **Keep the product's own vocabulary.** Domain terms (e.g. "admin user", "authority", "role", "refresh token" in this project) are the shared language of the people reading this. Define each once, then use it. Never translate it away, and never treat it as jargon to be removed.
- **Name the actor and the thing.** Concrete beats abstract every time.
- **Numbers and names beat adjectives.** "Within 30 days" tells the reader something. "Promptly" does not.
- **No em dashes.** Use commas, colons, brackets, or a full stop.

---

## Hand-off check

Run this on the finished draft.

1. Does the document have a product owner section and a developer section, each standing on its own?
2. Pick a case the document never mentions. Can a reader predict the answer from what is written?
3. Read the headings only. Does each section promise something the body actually delivers?
4. Find the longest list. Is there prose around it explaining how the items relate, or is it an inventory?
5. Find every rule or constraint stated. Is the reason given for it?
6. Find the failure paths. Are they written down, or only the happy path?
7. Read the product owner section and strike every sentence whose subject is a class, file, or framework term.
8. Read the developer section and mark every behavior claim that does not say where it lives.
9. Check the first use of each specialist term. Is it defined there?
10. Cut every sentence that, if deleted, would cost the reader nothing.
