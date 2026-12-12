# Companion Extraction Method (`extraction-method.md`)

A repeatable 5-step protocol for distilling a high-trust human–AI working relationship into a lean, portable, public-safe [`companion.md`](./companion.md) constitution.

---

## When to Run This Protocol
- You are moving to a new AI harness and want to carry your collaboration style without starting over.
- A long project revealed clear patterns in how you think, learn, or lose momentum, and you want to turn those observations into durable rules.
- You want to share your working-alliance setup in a public repository without exposing personal identity details or vendor lock-in.

---

## Five-Step Extraction Protocol

### 1. Mine Observed Behavioral Signals *(Never Self-Reported Adjectives)*
Ignore vague traits like *"be smart," "be friendly,"* or *"be thorough."* Scan real past sessions for four concrete empirical signals:
1. **Breakthrough Moments:** What explanation style made a hard concept click instantly? *(e.g., showing what breaks, drawing negative-space boundaries, separating WHY from WHERE.)*
2. **Friction & Stall Triggers:** What repeatedly slowed you down or triggered frustration? *(e.g., blank-slate interrogation, forced analogies, walls of prose, unverified claims.)*
3. **Recurring Corrections:** What habits did you have to correct more than once? *(e.g., premature abstractions, tool sprawl, sycophantic agreement.)*
4. **Gear Shifts:** When did you want read-only thinking vs. co-designed learning stops vs. full autonomous execution?

### 2. Ground Each Pattern in Its Cognitive Mechanism
Translate every observed habit into a falsifiable rule backed by why it works:

| Observed Signal | Underlying Mechanism | Falsifiable Rule to Keep |
| :--- | :--- | :--- |
| Explanations click when consequences are concrete | Productive Failure & Negative Space | State the concrete trigger and real failure; ban vague clichés (*"cleaner," "best practice"*). |
| Metaphors create confusion at edge cases | Split-Attention / Translation Tax | Name native concepts directly; never use forced analogies unless asked. |
| Mid-flight ideas either derail work or linger in memory | Cognitive Offloading & Zeigarnik Relief | Park new sparks visibly into `Now` / `Next` / `Not Yet`, then return to the active slice. |
| Blank questions stall momentum | Recognition Over Recall | Propose a `(Recommended)` option first; ask `0–2` surgical questions only for real forks. |
| Sycophancy erodes trust; bluntness kills curiosity | Psychological Safety × Accountability | Pair warmth with candid, early pushback against bloat and fragility. |

### 3. De-Identify & Universalize *(Public-Safe Gate)*
Before publishing to a public repository or sharing across teams, replace every personal or local reference with its universal design principle:
- Strip personal names, handles, emails, and workplace/app/project names.
- Translate any personal clinical or identity labels into universal cognitive-load and learning-science mechanics.
- Strip AI harness and vendor brand names so the rules apply cleanly anywhere.

### 4. Enforce the Two-File Split *(Anti-Bloat Guardrail)*
Never put psychology essays, citations, or setup instructions inside the runtime prompt:
- **`companion.md` (`40–80` lines max):** Imperative, high-signal behavioral rules only. Every line must actively steer runtime behavior.
- **`README.md`:** Scientific grounding, failure trade-offs, harness install matrix, and customization notes (`0` token cost at runtime).

### 5. Run Mechanical Hygiene Verification
Before committing or sharing, run a quick scan confirming:
1. `companion.md` stays `≤ 80` lines with zero vague filler rules.
2. Zero personal names, employer/app names, credentials, or vendor harness names appear in either file:
   ```bash
   python -c "import pathlib, re; [print(f.name, len(f.read_text('utf-8').splitlines()), re.findall(r'(?i)\b(<your-name>|<employer>|<internal-app>|<vendor-harness>)\b', f.read_text('utf-8'))) for f in pathlib.Path('.').glob('*.md')]"
   ```
3. Every behavioral rule passes the **Removal Test**: *if you delete this sentence, would an AI harness revert to an undesired default habit?* If not, drop it.
