# PIVOT talk script (COMP 590H, Fri Dec 4, 12–3 PM slot)

Mason Mines and Yewon Song. The slot is 12 minutes **including 2 for questions**, so we talk for 10 at most.
This script runs about **9.6 minutes** of speech, which leaves room for pauses and clicks.

The deck is `docs/slides/index.html` on branch `pivot/audience-pass`. The same text is in the speaker notes:
open the deck and press **N** for presenter view (notes, next slide, timer).

**Keys:** → / Space / click = next step · ← = back · N = presenter view · M = motion on/off.
Slide 6 has **4 clicks** before it moves on. To see every reveal at once (printing, checking), add `?clicks=all` to the URL.

## Who says what

| Part | Slides | Speaker | Time |
|---|---|---|---|
| 01 Introduction | 1–6 | Mason | ~2:10 |
| 02 Experiments | 7–12 | Yewon | ~2:50 |
| 03 Results | 13–19 | Mason (17 is Yewon) | ~3:00 |
| 04 Conclusion | 20–23 | Mason | ~1:40 |

Handoffs: Mason → Yewon at slide 7, Yewon → Mason at slide 13, Mason → Yewon at slide 17, Yewon → Mason at slide 18.

---
### 1 · Title (~12 s)
> Hi, we're Mason and Yewon. Our project asks whether a coding agent gets nuclear exam questions right more often when it can call a steam-property tool, and what that costs.

### 2 · How this talk runs (~4 s)
> Four parts, about ten minutes.


## 01 Introduction

### 3 · 01 Introduction (~3 s)
> Let's start with a trainee.

### 4 · Yewon wants to run a reactor (~35 s)
> Meet trainee Yewon. To become a licensed reactor operator she has to pass the NRC's Generic Fundamentals Exam. Its thermodynamics section is mostly looking up steam properties in printed tables. She asks a chatbot to write practice quizzes and learns the keys. But to write a key, the model has to solve the problem, and without tools the models we tested got these wrong about a third of the time. So she learns wrong numbers and fails. That's the chatbot's fault, not hers.

### 5 · Ask the same question, get a different key each time (~35 s)
> Here is a real held-out question: steam at 390 psia and 577 degrees, how much heat can it lose before droplets form? psia is absolute pressure. The key is 89.5. Asked from memory, the two models answered anywhere from 60 to 90, right half the time. A model with Python got none of six right. Those are the keys Yewon would be studying. Across all twenty questions, memory alone got 68 and 73 percent.

### 6 · An agent with a physics tool, inside a physics-graded benchmark (~40 s, **4 clicks**)
> Here's what we built, from the inside out. At the center is the language model.
> **[click]** the agent harness around it gives it a shell and Python.
> **[click]** our physics tool, which computes steam properties instead of recalling them.
> **[click]** around everything is our benchmark, PIE, for Physics-Informed Evals. It writes fresh exam questions and grades answers with physics code.
> **[click]** our question is whether the tool raises accuracy and at what cost. We expected the smaller model to gain more, and set a 95 percent target.


## 02 Experiments

### 7 · 02 Experiments (Yewon, ~3 s)
> Now how we tested it.

### 8 · Same question, new numbers (Yewon, ~30 s)
> The exam's question bank is public, so a model may have memorized the printed answers. That's test-set contamination. Our generator keeps the wording, draws new numbers, and computes the key with physics code. A model that only remembers 506 now gets it wrong. We built 27 templates and kept 20 questions aside as a held-out set.

### 9 · Four setups, from memory to a steam tool (Yewon, ~30 s)
> Every setup is the same agent with different tools. Memory only can just submit an answer. Plus Python adds a shell; that's our baseline. Plus steam tables adds the printed tables a human candidate gets. Plus steam tool is the baseline with our tool and a one-page instruction file. Comparing the last one to Python isolates the tool.

### 10 · The printed steam tables, and why they take work (Yewon, ~25 s)
> This is what the steam-tables setup gets: the same kind of printed tables a candidate uses, three files and about thirteen hundred lines. 230 psia isn't a row, so you find the rows around it, interpolate, and subtract. It works, which is why tables help, but the model has to search and do the arithmetic itself. Our tool does the lookup and interpolation exactly in one call.

### 11 · One run of the steam tool (Yewon, ~42 s)
> Here's one real run with the tool. The question asks for the superheat of steam at 490 psia and 860 degrees. The agent reads the tool's instruction file, asks the tool for the boiling point at 490 psia, gets 465, subtracts, and submits 395. The grader checks it against the physics key and marks it correct. Every run works like this one: it's a Harbor task, a fresh Docker container with the agent installed, graded by code against the physics key, with a five-minute limit. Harbor saves the whole trajectory, which is where this trace comes from.

### 12 · The fine print (Yewon, ~40 s)
> The fine print is on this slide so we don't spend time on it. We merged our two harnesses, so every setup runs the same loop. The grader uses a different steam formulation and library than the tool, so the tool never grades itself. Only the tool setup can reach a steam library, and we checked every run. Every setup gets the same budget. And the held-out set ran once, on frozen code. The point is that the tool is the only difference.


## 03 Results

### 13 · 03 Results (~3 s)
> Here's what happened.

### 14 · Adding the tool raised accuracy by about 20 points (~30 s)
> This is the main result, on the 20 held-out questions. With Python only, luna got 70 percent and terra 73. Add the steam tool and they reach 90 and almost 92. That's a gain of about 20 points for luna and 18 for terra. Printed tables landed in between, and Python alone barely beat memory. [If asked: six memory-only and Python-only runs hit our 30-second API timeout and count as wrong; without them, luna's gain is about 16 points.]

### 15 · With the tool, every answer landed on the key (~12 s)
> Remember this question? Same chart, with the steam tool added at the bottom. All six runs land on the key.

### 16 · The tool costs less than tables, more than Python (~30 s)
> Cost, as tokens per correct answer. The tool costs more than Python alone, so we missed our token target. But the fair comparison is the printed tables, which is what a human gets: tables cost more than twice as much per correct answer. Time per run was about the same everywhere.

### 17 · Follow-ups and inverse questions: the same gain (Yewon, ~35 s)
> I tested harder kinds of questions. A follow-up asks a second question about the same steam after a condition changes, and an inverse question gives the answer and asks for the input, so the agent has to work backwards. Keys are still computed by physics code. On held-out questions the tool raised accuracy by 15 to 22 points, about the same gain as the main result, and it reached 100 percent on inverse questions for both models. One caveat: I built these from four simpler lookup templates, so the totals aren't directly comparable to the main set.

### 18 · We traced every miss, then closed the gap (~35 s)
> The main study missed 95, so we read all eleven wrong runs. Six were one vaguely worded question, which is a bug in our benchmark, so we reworded it. Two were answers never submitted, fixed with a reminder. Three were rounding and converting units by hand, so we gave the tool unit-conversion helpers. With those fixes both models scored 100 percent on the practice questions, every one of 162 runs. That's on the questions we designed the fixes from, so a held-out check on 54 fresh questions is running now.

### 19 · The tool helped 15 of 17 other models (~35 s)
> We then ran the same setups on seventeen more models from different labs, open and closed, small and large. Orange is Python only, purple adds our tool. It helped fifteen of them, often by thirty to sixty points. A nine-billion-parameter Qwen model went from 55 to 100 percent. The two that didn't move mostly never managed to call the tool at all. This is a quick check, twenty practice questions and one try each, so treat it as a ranking, not a result.


## 04 Conclusion

### 20 · 04 Conclusion (~3 s)
> To wrap up.

### 21 · With the tool, Yewon's quizzes are right 9 times in 10 (~55 s)
> Back to Yewon. With the tool, the quizzes she studies from are right about nine times in ten instead of two in three, and the grader can flag a bad key before she ever sees it. Did we hit our target? No. We aimed for 95 and got 90 and 92, and the smaller model didn't gain more than the larger one, so our hypothesis isn't supported. What we learned: the misses weren't physics, and once we fixed the test and the agent's habits, both models hit 100 percent on practice questions, and the tool helped fifteen of seventeen other models. Next, a held-out check of those fixes, then full runs on the best models for my NURETH paper in January. After that, the tool and grader go into CORA, a tutor for NC State's reactor course. Yewon, optional aside: "For the record, I would have passed."

### 22 · PIE next to how frontier labs build benchmarks (~35 s)
> How does this compare to how frontier labs build benchmarks? On method we already match the good practice: questions a model can't have memorized, keys computed and graded by code, a frozen held-out set, and a sandbox per question with every trace saved. What labs add is scale, hundreds to thousands of questions where we have twenty. They have experts review each item, which would have caught our badly worded question. They compare against people, and they run many model families. Our advantage is that physics lets PIE generate unlimited fresh, correct questions, so scale is just compute.

### 23 · Questions (~6 s)
> Thanks. Happy to take questions. The writeup has every number and how to rerun it.

---

## Likely questions (short answers)

| Question | Answer |
|---|---|
| Wasn't the Python setup just timing out? | Six memory-only and Python runs hit our 30-second API timeout and count as wrong. Without them luna's gain is about 16 points instead of 20. We later reran with a patient client (no timeouts) and the gap was about 23 and 15 points. |
| Did you look at results before choosing the scoring rule? | No. Scoring (1% tolerance, physics key, no LLM judge) and the held-out set were fixed before the held-out run, on frozen, tagged code. |
| Is the tool really better than the printed tables? | Not clearly on accuracy: the difference is within the noise. It is clearly cheaper, less than half the tokens per correct answer. |
| Why only one model family? | The pre-registered study used one family for budget. A follow-up quick test on 17 other models (Claude, Qwen, DeepSeek, Llama, Grok and others; 20 practice questions, 1 try) found the tool helped 15 of them. |
| Could the tool and the grader agree by accident? | They use different formulations (IF97 in the tool, IAPWS-95 via CoolProp in the grader). Their largest disagreement on these questions is under 0.1%, far inside the 1% tolerance. |
| What about the 2 percent question? | Its wording is ambiguous (percentage points vs relative). We scored it as written in the main study, then reworded it: the tool setup went from 0 of 6 to 6 of 6 on it. |

| Is 100% real? | It's on the practice questions the fixes were designed from (162 of 162 runs per model). A pre-registered check on 54 fresh held-out questions is running; say its result if it has finished. |

## Before Friday

- [ ] Each of us reads our slides aloud once and marks anything that doesn't sound like us.
- [ ] One timed run-through together (target ≤ 10:00).
- [ ] Yewon OKs the trainee joke and the optional line on slide 19.

